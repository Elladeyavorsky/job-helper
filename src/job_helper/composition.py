"""Raíz de composición: crea y conecta las dependencias concretas."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from job_helper.application import (
    CheckProfileAndCriteria,
    ScoreOffers,
    SelectAndScoreOffers,
    SelectOffers,
)
from job_helper.infrastructure.ai import OllamaOfferScorer
from job_helper.infrastructure.storage import (
    MarkdownProfileSource,
    YamlCriteriaSource,
    YamlOfferSource,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = REPOSITORY_ROOT / "profile.md"
CRITERIA_PATH = REPOSITORY_ROOT / "criteria.yaml"
OFFERS_PATH = REPOSITORY_ROOT / "offers.yaml"
ENV_PATH = REPOSITORY_ROOT / ".env"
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
    environ: Mapping[str, str] = os.environ,
) -> SelectAndScoreOffers:
    """Crea el caso de uso que descarta, puntúa con Ollama y reparte las ofertas."""
    settings = read_ollama_settings(environ)
    return SelectAndScoreOffers(
        profiles=MarkdownProfileSource(profile_path),
        criteria=YamlCriteriaSource(criteria_path),
        offers=YamlOfferSource(offers_path),
        scorer=OllamaOfferScorer(model=settings.model, base_url=settings.base_url),
    )
