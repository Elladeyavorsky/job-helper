"""Dominio: conceptos y reglas de negocio, sin entrada/salida ni frameworks."""

from job_helper.domain.criteria import (
    Criteria,
    Exclusions,
    Limits,
    ModelGuidance,
    Preferences,
    Rubric,
    SalaryPreference,
    ScoringRules,
    Search,
)
from job_helper.domain.errors import DomainError, Kind, domain_error, fail
from job_helper.domain.modality import Modality
from job_helper.domain.offer import Offer
from job_helper.domain.offer_selection import (
    OfferSelection,
    RejectedOffer,
    Rejection,
    RejectionReason,
    select_offers,
)
from job_helper.domain.profile import Profile

__all__ = [
    "Criteria",
    "DomainError",
    "Exclusions",
    "Kind",
    "Limits",
    "Modality",
    "ModelGuidance",
    "Offer",
    "OfferSelection",
    "Preferences",
    "Profile",
    "RejectedOffer",
    "Rejection",
    "RejectionReason",
    "Rubric",
    "SalaryPreference",
    "ScoringRules",
    "Search",
    "domain_error",
    "fail",
    "select_offers",
]
