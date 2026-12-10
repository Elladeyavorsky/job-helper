"""Raíz de composición: crea y conecta las dependencias concretas."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from job_helper.application import (
    CheckProfileAndCriteria,
    LogInToLinkedIn,
    MarkOffer,
    OfferSource,
    ReadAndSelectLinkedInOffers,
    ReadLinkedInOffers,
    ScoreOffers,
    SelectAndScoreOffers,
    SelectOffers,
    UnmarkOffer,
)
from job_helper.infrastructure.ai import OllamaOfferScorer
from job_helper.infrastructure.browser import ChromeLinkedInSession, ChromeOfferBoard
from job_helper.infrastructure.memory import Mem0OfferMemory
from job_helper.infrastructure.storage import (
    MarkdownProfileSource,
    SqliteOfferStore,
    TextActivityLog,
    YamlCriteriaSource,
    YamlOfferSource,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = REPOSITORY_ROOT / "profile.md"
CRITERIA_PATH = REPOSITORY_ROOT / "criteria.yaml"
OFFERS_PATH = REPOSITORY_ROOT / "offers.yaml"
ENV_PATH = REPOSITORY_ROOT / ".env"
DATABASE_PATH = REPOSITORY_ROOT / "data" / "offers.sqlite3"
ACTIVITY_LOG_PATH = REPOSITORY_ROOT / "data" / "linkedin_activity.log"
CHROME_PROFILE_PATH = REPOSITORY_ROOT / "data" / "chrome-profile"
MEMORY_DATA_PATH = REPOSITORY_ROOT / "data" / "mem0"
# Qdrant del `docker-compose.yml`, publicado solo en esta dirección.
QDRANT_URL = "http://127.0.0.1:6334"
DEFAULT_OLLAMA_MODEL = "llama3.2"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"


@dataclass(frozen=True, kw_only=True)
class OllamaSettings:
    """Modelo y dirección del servidor de Ollama."""

    model: str
    base_url: str


def read_ollama_settings(environ: Mapping[str, str]) -> OllamaSettings:
    """Lee `OLLAMA_MODEL` y `OLLAMA_BASE_URL`; sin valor, usa el de por defecto."""
    return OllamaSettings(
        model=environ.get("OLLAMA_MODEL", "").strip() or DEFAULT_OLLAMA_MODEL,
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
    environ: Mapping[str, str] = os.environ,
) -> ScoreOffers:
    """Crea el caso de uso que puntúa las ofertas con Ollama."""
    settings = read_ollama_settings(environ)
    return ScoreOffers(
        profiles=MarkdownProfileSource(profile_path),
        criteria=YamlCriteriaSource(criteria_path),
        offers=YamlOfferSource(offers_path),
        scorer=OllamaOfferScorer(model=settings.model, base_url=settings.base_url),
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
    """Crea el caso de uso que descarta, puntúa con Ollama y reparte las ofertas."""
    settings = read_ollama_settings(environ)
    return SelectAndScoreOffers(
        profiles=MarkdownProfileSource(profile_path),
        criteria=YamlCriteriaSource(criteria_path),
        offers=YamlOfferSource(offers_path),
        scorer=OllamaOfferScorer(model=settings.model, base_url=settings.base_url),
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


def build_read_and_select_linkedin_offers(
    *,
    profile_path: Path = PROFILE_PATH,
    criteria_path: Path = CRITERIA_PATH,
    database_path: Path = DATABASE_PATH,
    activity_log_path: Path = ACTIVITY_LOG_PATH,
    chrome_profile_path: Path = CHROME_PROFILE_PATH,
    memory_data_path: Path = MEMORY_DATA_PATH,
    environ: Mapping[str, str] = os.environ,
) -> ReadAndSelectLinkedInOffers:
    """Crea el caso de uso que lee ofertas de LinkedIn y las selecciona y puntúa.

    El caso de uso y la selección comparten el origen del perfil; la lectura y
    la selección comparten los criterios y el almacén de ofertas.
    """
    profiles = MarkdownProfileSource(profile_path)
    criteria = YamlCriteriaSource(criteria_path)
    store = SqliteOfferStore(database_path)
    settings = read_ollama_settings(environ)
    memory = _offer_memory(
        base_url=settings.base_url, memory_data_path=memory_data_path
    )

    def select_offers(offers: OfferSource) -> SelectAndScoreOffers:
        return SelectAndScoreOffers(
            profiles=profiles,
            criteria=criteria,
            offers=offers,
            scorer=OllamaOfferScorer(model=settings.model, base_url=settings.base_url),
            store=store,
            memory=memory,
            today=date.today,
        )

    return ReadAndSelectLinkedInOffers(
        profiles=profiles,
        session=ChromeLinkedInSession(chrome_profile_path),
        read_offers=ReadLinkedInOffers(
            criteria=criteria,
            board=ChromeOfferBoard(chrome_profile_path),
            offers=store,
            activity_log=TextActivityLog(activity_log_path),
            now=datetime.now,
        ),
        select_offers=select_offers,
    )
