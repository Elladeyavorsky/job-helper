"""Aplicación: orquesta los casos de uso y define los puertos de salida."""

from job_helper.application.check_profile_and_criteria import (
    CheckProfileAndCriteria,
    ProfileAndCriteriaCheck,
)
from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_scorer import OfferScorer
from job_helper.application.offer_source import OfferSource
from job_helper.application.profile_source import ProfileSource
from job_helper.application.score_offers import (
    AspectScoreSummary,
    ScoredOffers,
    ScoredOfferSummary,
    ScoreOffers,
    UnscoredOfferSummary,
)
from job_helper.application.select_offers import (
    OfferSummary,
    RejectionSummary,
    SelectedOffers,
    SelectOffers,
)
from job_helper.domain import DomainError

__all__ = [
    "AspectScoreSummary",
    "CheckProfileAndCriteria",
    "CriteriaSource",
    "DomainError",
    "OfferScorer",
    "OfferSource",
    "OfferSummary",
    "ProfileAndCriteriaCheck",
    "ProfileSource",
    "RejectionSummary",
    "ScoreOffers",
    "ScoredOfferSummary",
    "ScoredOffers",
    "SelectOffers",
    "SelectedOffers",
    "UnscoredOfferSummary",
]
