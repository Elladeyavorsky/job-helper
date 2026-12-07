"""Raíz de composición: crea y conecta las dependencias concretas."""

from pathlib import Path

from job_helper.application import CheckProfileAndCriteria, SelectOffers
from job_helper.infrastructure.storage import (
    MarkdownProfileSource,
    YamlCriteriaSource,
    YamlOfferSource,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = REPOSITORY_ROOT / "profile.md"
CRITERIA_PATH = REPOSITORY_ROOT / "criteria.yaml"
OFFERS_PATH = REPOSITORY_ROOT / "offers.yaml"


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
