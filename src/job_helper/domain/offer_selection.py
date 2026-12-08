"""Selección de ofertas: las aceptadas y las descartadas con sus motivos."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from job_helper.domain.criteria import Criteria
from job_helper.domain.modality import Modality
from job_helper.domain.offer import Offer, same_identity
from job_helper.domain.text_match import contains_term, same_text


class OfferMark(StrEnum):
    """Marca que la persona pone a una oferta; sus valores se guardan."""

    APPLIED = "applied"
    NOT_INTERESTED = "not_interested"


class RejectionReason(StrEnum):
    """Motivos estables por los que se descarta una oferta."""

    DUPLICATE = "duplicate"
    APPLIED = "applied"
    NOT_INTERESTED = "not_interested"
    SENIORITY = "seniority"
    MODALITY = "modality"
    HYBRID_LOCATION = "hybrid_location"
    SALARY = "salary"
    TITLE_WORD = "title_word"
    DESCRIPTION_WORD = "description_word"
    SECTOR = "sector"
    CONTRACT_TYPE = "contract_type"
    LANGUAGE = "language"


@dataclass(frozen=True, kw_only=True)
class Rejection:
    """Un motivo de descarte y, si lo tiene, el dato que lo causa."""

    reason: RejectionReason
    detail: str | None = None


@dataclass(frozen=True, kw_only=True)
class RejectedOffer:
    """Oferta descartada con todos los motivos que le aplican."""

    offer: Offer
    rejections: tuple[Rejection, ...]


@dataclass(frozen=True, kw_only=True)
class OfferSelection:
    """Resultado de seleccionar ofertas, cada grupo en el orden de entrada."""

    accepted: tuple[Offer, ...]
    rejected: tuple[RejectedOffer, ...]


def select_offers(offers: Sequence[Offer], criteria: Criteria) -> OfferSelection:
    """Separa las ofertas aceptadas de las duplicadas o excluidas por los criterios."""
    accepted: list[Offer] = []
    rejected: list[RejectedOffer] = []
    for position, offer in enumerate(offers):
        rejections = offer_rejections(
            offer, previous=offers[:position], criteria=criteria
        )
        if rejections:
            rejected.append(RejectedOffer(offer=offer, rejections=rejections))
        else:
            accepted.append(offer)
    return OfferSelection(accepted=tuple(accepted), rejected=tuple(rejected))


def offer_rejections(
    offer: Offer,
    *,
    previous: Sequence[Offer],
    criteria: Criteria,
    mark: OfferMark | None = None,
) -> tuple[Rejection, ...]:
    """Motivos de descarte en orden: duplicada, marca y exclusiones."""
    return (
        *_duplicate_rejections(offer, previous),
        *_mark_rejections(mark),
        *_exclusion_rejections(offer, criteria),
    )


def _duplicate_rejections(
    offer: Offer, previous: Sequence[Offer]
) -> tuple[Rejection, ...]:
    for earlier in previous:
        if same_identity(offer.identity, earlier.identity):
            return (
                Rejection(reason=RejectionReason.DUPLICATE, detail=earlier.offer_id),
            )
    return ()


def _mark_rejections(mark: OfferMark | None) -> tuple[Rejection, ...]:
    if mark is None:
        return ()
    # El código del motivo es el de la marca.
    return (Rejection(reason=RejectionReason(mark.value)),)


def _exclusion_rejections(offer: Offer, criteria: Criteria) -> tuple[Rejection, ...]:
    """Un dato que la oferta no publica no la excluye."""
    exclusions = criteria.exclusions
    return (
        *_term_rejections(
            RejectionReason.SENIORITY, offer.seniority, exclusions.seniority
        ),
        *_modality_rejections(offer, criteria),
        *_hybrid_location_rejections(offer, criteria),
        *_salary_rejections(offer, criteria),
        *_term_rejections(
            RejectionReason.TITLE_WORD, offer.title, exclusions.title_words
        ),
        *_term_rejections(
            RejectionReason.DESCRIPTION_WORD,
            offer.description,
            exclusions.description_words,
        ),
        *_term_rejections(RejectionReason.SECTOR, offer.sector, exclusions.sectors),
        *_term_rejections(
            RejectionReason.CONTRACT_TYPE,
            offer.contract_type,
            exclusions.contract_types,
        ),
        *_language_rejections(offer, criteria),
    )


def _term_rejections(
    reason: RejectionReason, text: str | None, terms: tuple[str, ...]
) -> tuple[Rejection, ...]:
    if text is None:
        return ()
    return tuple(
        Rejection(reason=reason, detail=term)
        for term in terms
        if contains_term(text, term)
    )


def _modality_rejections(offer: Offer, criteria: Criteria) -> tuple[Rejection, ...]:
    if offer.modality is None or offer.modality not in criteria.exclusions.modalities:
        return ()
    return (Rejection(reason=RejectionReason.MODALITY, detail=offer.modality.value),)


def _hybrid_location_rejections(
    offer: Offer, criteria: Criteria
) -> tuple[Rejection, ...]:
    if (
        not criteria.exclusions.hybrid_outside_preferred_locations
        or offer.modality is not Modality.HYBRID
        or offer.location is None
        or any(
            contains_term(offer.location, city)
            for city in criteria.preferences.hybrid_locations
        )
    ):
        return ()
    return (Rejection(reason=RejectionReason.HYBRID_LOCATION),)


def _salary_rejections(offer: Offer, criteria: Criteria) -> tuple[Rejection, ...]:
    if (
        not criteria.exclusions.salary_below_minimum
        or offer.salary_max is None
        or offer.salary_max >= criteria.preferences.salary.minimum
    ):
        return ()
    return (Rejection(reason=RejectionReason.SALARY),)


def _language_rejections(offer: Offer, criteria: Criteria) -> tuple[Rejection, ...]:
    return tuple(
        Rejection(reason=RejectionReason.LANGUAGE, detail=language)
        for language in offer.required_languages
        if not any(
            same_text(language, accepted) for accepted in criteria.accepted_languages
        )
    )
