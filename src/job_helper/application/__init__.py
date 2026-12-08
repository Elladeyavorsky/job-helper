"""Aplicación: orquesta los casos de uso y define los puertos de salida."""

from job_helper.application.check_profile_and_criteria import (
    CheckProfileAndCriteria,
    ProfileAndCriteriaCheck,
)
from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.mark_offer import MarkOffer
from job_helper.application.offer_scorer import OfferScorer
from job_helper.application.offer_source import OfferSource
from job_helper.application.offer_store import OfferStore
from job_helper.application.offer_summaries import (
    AspectScoreSummary,
    LeftOutOfferSummary,
    OfferMarkSummary,
    OfferSummary,
    RejectionSummary,
    ScoredOfferSummary,
    UnscoredOfferSummary,
)
from job_helper.application.profile_source import ProfileSource
from job_helper.application.score_offers import ScoredOffers, ScoreOffers
from job_helper.application.select_and_score_offers import (
    SelectAndScoreOffers,
    SelectedAndScoredOffers,
)
from job_helper.application.select_offers import SelectedOffers, SelectOffers
from job_helper.application.unmark_offer import UnmarkOffer
from job_helper.domain import DomainError

__all__ = [
    "AspectScoreSummary",
    "CheckProfileAndCriteria",
    "CriteriaSource",
    "DomainError",
    "LeftOutOfferSummary",
    "MarkOffer",
    "OfferMarkSummary",
    "OfferScorer",
    "OfferSource",
    "OfferStore",
    "OfferSummary",
    "ProfileAndCriteriaCheck",
    "ProfileSource",
    "RejectionSummary",
    "ScoreOffers",
    "ScoredOfferSummary",
    "ScoredOffers",
    "SelectAndScoreOffers",
    "SelectOffers",
    "SelectedAndScoredOffers",
    "SelectedOffers",
    "UnmarkOffer",
    "UnscoredOfferSummary",
]
