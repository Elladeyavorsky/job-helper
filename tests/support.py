"""Constructores de datos ficticios que comparten los tests."""

from dataclasses import replace
from datetime import date
from typing import Any

from job_helper.domain import (
    CompanySizeRange,
    CompanyTrustSignal,
    Criteria,
    Exclusions,
    Limits,
    Modality,
    Offer,
    OfferCard,
    OfferOrigin,
    OfferStatus,
    Preferences,
    Profile,
    Rubric,
    SalaryPreference,
    ScoringRules,
    Search,
    Seniority,
    TrackedOffer,
)

SEARCH = Search(
    roles=("rol a", "rol b"),
    locations=("lugar a",),
    modality=Modality.REMOTE,
    posted_within="r86400",
)
LIMITS = Limits(
    max_searches=3, max_offers_opened=30, max_offers_opened_per_day=60, fit_threshold=70
)
SALARY = SalaryPreference(minimum=30000, desired=40000)
RUBRIC = Rubric(
    stack_fit=30,
    seniority=15,
    modality_and_location=15,
    salary=15,
    company_trust=15,
    company_size=10,
)
ALL_SIGNALS = tuple(CompanyTrustSignal)
PREFERENCES = Preferences(
    locations=("Villaejemplo",),
    desired_seniority=Seniority.MID,
    salary=SALARY,
    company_size=(
        CompanySizeRange(minimum=11, maximum=50),
        CompanySizeRange(minimum=51, maximum=200),
    ),
    company_trust_signals=ALL_SIGNALS,
)
# Todas las listas vacías y las reglas activas: nada se excluye por defecto.
EXCLUSIONS = Exclusions(
    seniority=(),
    modalities=(),
    outside_preferred_locations=True,
    salary_below_minimum=True,
    title_words=(),
    description_words=(),
    technologies=(),
    companies=(),
    sectors=(),
    contract_types=(),
)
CRITERIA = Criteria(
    searches=(SEARCH,),
    limits=LIMITS,
    preferences=PREFERENCES,
    exclusions=EXCLUSIONS,
    accepted_languages=("español", "inglés"),
    rubric=RUBRIC,
    rules=ScoringRules(missing_salary_does_not_penalize=True),
)

PROFILE = Profile(
    summary="Resumen.",
    experience="Experiencia.",
    education="Formación.",
    stack_mastered="- Python\n- SQL",
    stack_learning="- Go",
    languages="Español e inglés.",
    looking_for="Producto.",
    not_wanted="Consultoría.",
    ideal_offer_examples="Ejemplo ideal.",
    rejected_offer_examples="Ejemplo descartado.",
)

TODAY = date(2026, 12, 11)


def make_criteria(**changes: Any) -> Criteria:
    """Criterios de ejemplo con estas partes cambiadas.

    Las claves con punto cambian un campo de una parte: `exclusions.title_words`.
    """
    parts: dict[str, Any] = {}
    nested: dict[str, dict[str, Any]] = {}
    for key, value in changes.items():
        if "." in key:
            part, name = key.split(".", 1)
            nested.setdefault(part, {})[name] = value
        else:
            parts[key] = value
    for part, values in nested.items():
        parts[part] = replace(parts.get(part, getattr(CRITERIA, part)), **values)
    return replace(CRITERIA, **parts)


def make_offer(offer_id: str = "o1", **changes: Any) -> Offer:
    """Oferta remota en Villaejemplo que no se excluye con los criterios de ejemplo."""
    values: dict[str, Any] = {
        "offer_id": offer_id,
        "url": f"https://www.linkedin.com/jobs/view/{offer_id}/",
        "title": f"Puesto {offer_id}",
        "company": f"Empresa {offer_id}",
        "description": "Trabajo con Python.",
        "location": "Villaejemplo",
        "modality": Modality.REMOTE,
    }
    values.update(changes)
    return Offer(**values)


def make_card(offer_id: str = "o1", **changes: Any) -> OfferCard:
    values: dict[str, Any] = {
        "offer_id": offer_id,
        "url": f"https://www.linkedin.com/jobs/view/{offer_id}/",
        "title": f"Puesto {offer_id}",
        "company": f"Empresa {offer_id}",
        "location": "Villaejemplo",
    }
    values.update(changes)
    return OfferCard(**values)


def make_tracked(
    offer_id: str = "o1",
    *,
    key: int | None = 1,
    origin: OfferOrigin = OfferOrigin.LINKEDIN,
    status: OfferStatus = OfferStatus.SCORED,
    with_offer: bool = False,
    **changes: Any,
) -> TrackedOffer:
    offer = make_offer(offer_id)
    values: dict[str, Any] = {
        "key": key,
        "identity": offer.identity,
        "origin": origin,
        "status": status,
        "mark": None,
        "first_seen": TODAY,
        "last_seen": TODAY,
        "score": None,
        "description": offer.description,
        "offer": offer if with_offer else None,
    }
    values.update(changes)
    return TrackedOffer(**values)
