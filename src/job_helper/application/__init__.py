"""Aplicación: orquesta los casos de uso y define los puertos de salida."""

from job_helper.application.activity_log import ActivityLog
from job_helper.application.check_profile_and_criteria import (
    CheckProfileAndCriteria,
    ProfileAndCriteriaCheck,
)
from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.linkedin_session import LinkedInSession
from job_helper.application.log_in_to_linkedin import LogInToLinkedIn
from job_helper.application.mark_offer import MarkOffer
from job_helper.application.offer_board import OfferBoard, OfferReader
from job_helper.application.offer_memory import OfferMemory
from job_helper.application.offer_source import OfferSource
from job_helper.application.offer_store import OfferStore
from job_helper.application.offer_summaries import (
    AspectScoreSummary,
    LeftOutOfferSummary,
    OfferMarkSummary,
    OfferSummary,
    RejectionSummary,
    ScoredOfferSummary,
    SimilarOfferSummary,
)
from job_helper.application.prepare_application_documents import (
    PrepareApplicationDocuments,
)
from job_helper.application.profile_source import ProfileSource
from job_helper.application.read_and_select_linkedin_offers import (
    LinkedInSelection,
    ReadAndSelectLinkedInOffers,
)
from job_helper.application.read_linkedin_offers import (
    ExcludedCard,
    LinkedInReading,
    ReadLinkedInOffers,
)
from job_helper.application.run_blocker import RunBlocker
from job_helper.application.score_offers import ScoredOffers, ScoreOffers
from job_helper.application.select_and_score_offers import SelectAndScoreOffers
from job_helper.application.select_linkedin_offers import SelectLinkedInOffers
from job_helper.application.select_offers import SelectedOffers, SelectOffers
from job_helper.application.shortlist_result import SelectedAndScoredOffers
from job_helper.application.unmark_offer import UnmarkOffer
from job_helper.domain import DomainError

__all__ = [
    "ActivityLog",
    "AspectScoreSummary",
    "CheckProfileAndCriteria",
    "CriteriaSource",
    "DomainError",
    "ExcludedCard",
    "LeftOutOfferSummary",
    "LinkedInReading",
    "LinkedInSelection",
    "LinkedInSession",
    "LogInToLinkedIn",
    "MarkOffer",
    "OfferBoard",
    "OfferMarkSummary",
    "OfferMemory",
    "OfferReader",
    "OfferSource",
    "OfferStore",
    "OfferSummary",
    "PrepareApplicationDocuments",
    "ProfileAndCriteriaCheck",
    "ProfileSource",
    "ReadAndSelectLinkedInOffers",
    "ReadLinkedInOffers",
    "RejectionSummary",
    "RunBlocker",
    "ScoreOffers",
    "ScoredOfferSummary",
    "ScoredOffers",
    "SelectAndScoreOffers",
    "SelectLinkedInOffers",
    "SelectOffers",
    "SelectedAndScoredOffers",
    "SelectedOffers",
    "SimilarOfferSummary",
    "UnmarkOffer",
]
