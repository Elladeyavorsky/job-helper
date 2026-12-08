"""Dominio: conceptos y reglas de negocio, sin entrada/salida ni frameworks."""

from job_helper.domain.criteria import (
    Criteria,
    Exclusions,
    Limits,
    ModelGuidance,
    Preferences,
    Rubric,
    RubricAspect,
    SalaryPreference,
    ScoringRules,
    Search,
)
from job_helper.domain.errors import DomainError, Kind, domain_error, fail
from job_helper.domain.modality import Modality
from job_helper.domain.offer import Offer
from job_helper.domain.offer_scoring import (
    BEST_OFFERS_LIMIT,
    AspectScore,
    LeftOutOffer,
    LeftOutReason,
    OfferRanking,
    ScoredOffer,
    best_offers,
    rank_offers,
    score_offer,
)
from job_helper.domain.offer_selection import (
    OfferSelection,
    RejectedOffer,
    Rejection,
    RejectionReason,
    select_offers,
)
from job_helper.domain.profile import Profile

__all__ = [
    "BEST_OFFERS_LIMIT",
    "AspectScore",
    "Criteria",
    "DomainError",
    "Exclusions",
    "Kind",
    "LeftOutOffer",
    "LeftOutReason",
    "Limits",
    "Modality",
    "ModelGuidance",
    "Offer",
    "OfferRanking",
    "OfferSelection",
    "Preferences",
    "Profile",
    "RejectedOffer",
    "Rejection",
    "RejectionReason",
    "Rubric",
    "RubricAspect",
    "SalaryPreference",
    "ScoredOffer",
    "ScoringRules",
    "Search",
    "best_offers",
    "domain_error",
    "fail",
    "rank_offers",
    "score_offer",
    "select_offers",
]
