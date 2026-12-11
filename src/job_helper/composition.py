"""Raíz de composición: crea y conecta las dependencias concretas."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

from job_helper.application import (
    CheckProfileAndCriteria,
    LinkedInSelection,
    LogInToLinkedIn,
    MarkOffer,
    PrepareApplicationDocuments,
    ReadAndSelectLinkedInOffers,
    ReadLinkedInOffers,
    ScoreOffers,
    SelectAndScoreOffers,
    SelectLinkedInOffers,
    SelectOffers,
    UnmarkOffer,
)
from job_helper.domain import fail
from job_helper.infrastructure.browser import ChromeLinkedInSession, ChromeOfferBoard
from job_helper.infrastructure.browser.chrome_profile import run_outside_event_loop
from job_helper.infrastructure.documents.application_bundle_writer import (
    ApplicationBundleWriter,
)
from job_helper.infrastructure.documents.ollama_application_composer import (
    OllamaApplicationComposer,
)
from job_helper.infrastructure.memory import Mem0OfferMemory
from job_helper.infrastructure.storage import (
    FileRunBlocker,
    MarkdownProfileSource,
    SqliteOfferStore,
    TextActivityLog,
    YamlCriteriaSource,
    YamlOfferSource,
)
from job_helper.infrastructure.storage.markdown_curriculum_source import (
    MarkdownCurriculumSource,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = REPOSITORY_ROOT / "profile.md"
CRITERIA_PATH = REPOSITORY_ROOT / "criteria.yaml"
OFFERS_PATH = REPOSITORY_ROOT / "offers.yaml"
ENV_PATH = REPOSITORY_ROOT / ".env"
CURRICULUM_PATH = REPOSITORY_ROOT / "data" / "cv-base.md"
CURRICULUM_PORTRAIT_PATH = REPOSITORY_ROOT / "data" / "cv-portrait.png"
APPLICATIONS_PATH = REPOSITORY_ROOT / "output" / "candidaturas"
DATABASE_PATH = REPOSITORY_ROOT / "data" / "offers.sqlite3"
RUN_BLOCK_PATH = REPOSITORY_ROOT / "data" / "run-block"
ACTIVITY_LOG_PATH = REPOSITORY_ROOT / "data" / "linkedin_activity.log"
CHROME_PROFILE_PATH = REPOSITORY_ROOT / "data" / "chrome-profile"
MEMORY_DATA_PATH = REPOSITORY_ROOT / "data" / "mem0"
# Qdrant del `docker-compose.yml`, publicado solo en esta dirección.
QDRANT_URL = "http://127.0.0.1:6334"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"


@dataclass(frozen=True, kw_only=True)
class OllamaSettings:
    """Dirección de Ollama para los embeddings de la memoria."""

    base_url: str


def read_ollama_settings(environ: Mapping[str, str]) -> OllamaSettings:
    """Lee OLLAMA_BASE_URL o usa el valor de la configuración local."""
    return OllamaSettings(
        base_url=(
            environ.get("OLLAMA_BASE_URL", "").strip() or DEFAULT_OLLAMA_BASE_URL
        ),
    )


def _offer_memory(*, base_url: str, memory_data_path: Path) -> Mem0OfferMemory:
    """Crea la memoria de ofertas marcadas; no conecta hasta la primera llamada."""
    return Mem0OfferMemory(
        qdrant_url=QDRANT_URL, ollama_base_url=base_url, data_dir=memory_data_path
    )


def build_check_profile_and_criteria(
    *,
    profile_path: Path = PROFILE_PATH,
    criteria_path: Path = CRITERIA_PATH,
) -> CheckProfileAndCriteria:
    """Crea el caso de uso que comprueba el perfil y los criterios."""
    return CheckProfileAndCriteria(
        profiles=MarkdownProfileSource(profile_path),
        criteria=YamlCriteriaSource(criteria_path),
    )


def build_select_offers(
    *,
    offers_path: Path = OFFERS_PATH,
    criteria_path: Path = CRITERIA_PATH,
) -> SelectOffers:
    """Crea el caso de uso que selecciona las ofertas."""
    return SelectOffers(
        offers=YamlOfferSource(offers_path),
        criteria=YamlCriteriaSource(criteria_path),
    )


def build_score_offers(
    *,
    profile_path: Path = PROFILE_PATH,
    criteria_path: Path = CRITERIA_PATH,
    offers_path: Path = OFFERS_PATH,
) -> ScoreOffers:
    """Crea el caso de uso que puntúa las ofertas del fichero."""
    return ScoreOffers(
        profiles=MarkdownProfileSource(profile_path),
        criteria=YamlCriteriaSource(criteria_path),
        offers=YamlOfferSource(offers_path),
    )


def build_select_and_score_offers(
    *,
    profile_path: Path = PROFILE_PATH,
    criteria_path: Path = CRITERIA_PATH,
    offers_path: Path = OFFERS_PATH,
    database_path: Path = DATABASE_PATH,
    memory_data_path: Path = MEMORY_DATA_PATH,
    environ: Mapping[str, str] = os.environ,
) -> SelectAndScoreOffers:
    """Crea el caso de uso que descarta, puntúa y reparte las ofertas."""
    settings = read_ollama_settings(environ)
    return SelectAndScoreOffers(
        profiles=MarkdownProfileSource(profile_path),
        criteria=YamlCriteriaSource(criteria_path),
        offers=YamlOfferSource(offers_path),
        store=SqliteOfferStore(database_path),
        memory=_offer_memory(
            base_url=settings.base_url, memory_data_path=memory_data_path
        ),
        today=date.today,
    )


def build_mark_offer(
    *,
    database_path: Path = DATABASE_PATH,
    memory_data_path: Path = MEMORY_DATA_PATH,
    environ: Mapping[str, str] = os.environ,
) -> MarkOffer:
    """Crea el caso de uso que marca una oferta guardada."""
    settings = read_ollama_settings(environ)
    return MarkOffer(
        store=SqliteOfferStore(database_path),
        memory=_offer_memory(
            base_url=settings.base_url, memory_data_path=memory_data_path
        ),
    )


def build_unmark_offer(
    *,
    database_path: Path = DATABASE_PATH,
    memory_data_path: Path = MEMORY_DATA_PATH,
    environ: Mapping[str, str] = os.environ,
) -> UnmarkOffer:
    """Crea el caso de uso que quita la marca a una oferta guardada."""
    settings = read_ollama_settings(environ)
    return UnmarkOffer(
        store=SqliteOfferStore(database_path),
        memory=_offer_memory(
            base_url=settings.base_url, memory_data_path=memory_data_path
        ),
    )


def build_log_in_to_linkedin(
    *, profile_path: Path = CHROME_PROFILE_PATH
) -> LogInToLinkedIn:
    """Crea el caso de uso que abre Chrome para iniciar sesión en LinkedIn."""
    return LogInToLinkedIn(session=ChromeLinkedInSession(profile_path))


class _NotebookLinkedInOffers(ReadAndSelectLinkedInOffers):
    """Mantiene Playwright y su contexto en un solo hilo, también en Jupyter."""

    def execute(self) -> LinkedInSelection:
        return run_outside_event_loop(super().execute)


def build_read_and_select_linkedin_offers(
    *,
    profile_path: Path = PROFILE_PATH,
    criteria_path: Path = CRITERIA_PATH,
    database_path: Path = DATABASE_PATH,
    activity_log_path: Path = ACTIVITY_LOG_PATH,
    run_block_path: Path = RUN_BLOCK_PATH,
    chrome_profile_path: Path = CHROME_PROFILE_PATH,
    memory_data_path: Path = MEMORY_DATA_PATH,
    environ: Mapping[str, str] = os.environ,
) -> ReadAndSelectLinkedInOffers:
    """Conecta la lectura, el bloqueo y la selección de LinkedIn."""
    criteria = YamlCriteriaSource(criteria_path)
    store = SqliteOfferStore(database_path)
    session = ChromeLinkedInSession(chrome_profile_path)
    settings = read_ollama_settings(environ)
    memory = _offer_memory(
        base_url=settings.base_url, memory_data_path=memory_data_path
    )
    return _NotebookLinkedInOffers(
        profiles=MarkdownProfileSource(profile_path),
        criteria=criteria,
        session=session,
        read_offers=ReadLinkedInOffers(
            criteria=criteria,
            board=ChromeOfferBoard(chrome_profile_path, session=session),
            offers=store,
            activity_log=TextActivityLog(activity_log_path),
            blocker=FileRunBlocker(run_block_path),
            now=datetime.now,
        ),
        select_offers=SelectLinkedInOffers(
            store=store, memory=memory, today=date.today
        ),
    )


def build_prepare_application_documents(
    *,
    curriculum_path: Path = CURRICULUM_PATH,
    portrait_path: Path | None = CURRICULUM_PORTRAIT_PATH,
    database_path: Path = DATABASE_PATH,
    output_path: Path = APPLICATIONS_PATH,
    environ: Mapping[str, str] = os.environ,
) -> PrepareApplicationDocuments:
    """Conecta el CV base, la selección guardada y la exportación editable."""
    model = environ.get("OLLAMA_APPLICATION_MODEL", "").strip() or "llama3.2"
    return PrepareApplicationDocuments(
        curriculum=MarkdownCurriculumSource(curriculum_path),
        offers=SqliteOfferStore(database_path),
        composer=OllamaApplicationComposer(model=model),
        writer=ApplicationBundleWriter(output_path, portrait=portrait_path),
    )


@dataclass(frozen=True, kw_only=True)
class NotebookDownloads:
    """Directorio de candidaturas servido por la sesión de Jupyter."""

    root: Path
    base_url: str
    output_path: Path

    def href(self, path: Path) -> str:
        relative = path.resolve().relative_to(self.root).as_posix()
        return f"{self.base_url.rstrip('/')}/files/{quote(relative)}?download=1"


def read_notebook_downloads() -> NotebookDownloads:
    """Localiza el servidor que lanzó este kernel y su directorio raíz."""
    from jupyter_server.serverapp import list_running_servers

    parent_pid = os.getppid()
    server = next(
        (item for item in list_running_servers() if item.get("pid") == parent_pid),
        None,
    )
    root = Path(server["root_dir"]).resolve() if server else REPOSITORY_ROOT
    base_url = server["base_url"] if server else "/"
    output = APPLICATIONS_PATH.resolve()
    if not output.is_relative_to(root):
        output = (root / "output" / "candidaturas").resolve()
    if not output.is_relative_to(REPOSITORY_ROOT) or not output.is_relative_to(root):
        fail("document", "invalid", field="directorio de descargas de Jupyter")
    return NotebookDownloads(root=root, base_url=base_url, output_path=output)
