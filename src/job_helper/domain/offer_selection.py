"""Selección de ofertas: las aceptadas y las descartadas con sus motivos."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from job_helper.domain.criteria import Criteria
from job_helper.domain.languages import unaccepted_language
from job_helper.domain.modality import Modality
from job_helper.domain.offer import Offer, same_identity
from job_helper.domain.remote_location import matches_remote_location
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
    TITLE_WORD = "title_word"
    DESCRIPTION_WORD = "description_word"
    TECHNOLOGY = "technology"
    SENIORITY = "seniority"
    COMPANY = "company"
    SECTOR = "sector"
    CONTRACT_TYPE = "contract_type"
    LANGUAGE = "language"
    MODALITY = "modality"
    OUTSIDE_LOCATION = "outside_location"
    SALARY = "salary"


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
        *exclusion_rejections(offer, criteria),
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


def exclusion_rejections(offer: Offer, criteria: Criteria) -> tuple[Rejection, ...]:
    """Motivos de descarte por los criterios, en el orden de venturars/job-helper.

    Los filtros de ubicación y modalidad pueden exigir que la oferta publique
    los datos necesarios para comprobar una preferencia.
    """
    exclusions = criteria.exclusions
    return (
        *_term_rejections(
            RejectionReason.TITLE_WORD, offer.title, exclusions.title_words
        ),
        *_term_rejections(
            RejectionReason.DESCRIPTION_WORD,
            offer.description,
            exclusions.description_words,
        ),
        *_technology_rejections(offer, exclusions.technologies),
        *_term_rejections(
            RejectionReason.SENIORITY,
            offer.seniority or offer.title,
            exclusions.seniority,
        ),
        *_term_rejections(RejectionReason.COMPANY, offer.company, exclusions.companies),
        *_term_rejections(RejectionReason.SECTOR, offer.sector, exclusions.sectors),
        *_term_rejections(
            RejectionReason.CONTRACT_TYPE,
            offer.contract_type,
            exclusions.contract_types,
        ),
        *_language_rejections(offer, criteria),
        *_modality_rejections(offer, criteria),
        *_outside_location_rejections(offer, criteria),
        *_salary_rejections(offer, criteria),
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


def _technology_rejections(
    offer: Offer, technologies: tuple[str, ...]
) -> tuple[Rejection, ...]:
    return tuple(
        Rejection(reason=RejectionReason.TECHNOLOGY, detail=term)
        for term in technologies
        if contains_term(offer.title, term) or contains_term(offer.description, term)
    )


def _modality_rejections(offer: Offer, criteria: Criteria) -> tuple[Rejection, ...]:
    exclusions = criteria.exclusions
    if offer.modality is None:
        if exclusions.require_known_modality:
            return (Rejection(reason=RejectionReason.MODALITY, detail="no publicada"),)
        return ()
    if offer.modality not in exclusions.modalities:
        return ()
    return (Rejection(reason=RejectionReason.MODALITY, detail=offer.modality.value),)


def _outside_location_rejections(
    offer: Offer, criteria: Criteria
) -> tuple[Rejection, ...]:
    if not criteria.exclusions.outside_preferred_locations or offer.modality is None:
        return ()
    preferences = criteria.preferences
    if offer.modality is Modality.REMOTE and not preferences.remote_locations:
        return ()
    location = offer.location or ""
    if any(contains_term(location, place) for place in preferences.locations):
        return ()
    if offer.modality is Modality.REMOTE and any(
        matches_remote_location(location, place)
        for place in preferences.remote_locations
    ):
        return ()
    return (Rejection(reason=RejectionReason.OUTSIDE_LOCATION),)


def _salary_rejections(offer: Offer, criteria: Criteria) -> tuple[Rejection, ...]:
    if (
        not criteria.exclusions.salary_below_minimum
        or offer.salary_max is None
        or offer.salary_max >= criteria.preferences.salary.minimum
    ):
        return ()
    return (Rejection(reason=RejectionReason.SALARY),)


def _language_rejections(offer: Offer, criteria: Criteria) -> tuple[Rejection, ...]:
    """Un idioma nombrado en el texto que no se acepta, y los requeridos del fichero."""
    accepted = criteria.accepted_languages
    rejections: list[Rejection] = []
    for text in (offer.title, offer.description):
        language = unaccepted_language(text, accepted)
        if language is not None:
            rejections.append(
                Rejection(reason=RejectionReason.LANGUAGE, detail=language)
            )
            break
    rejections.extend(
        Rejection(reason=RejectionReason.LANGUAGE, detail=language)
        for language in offer.required_languages
        if not any(same_text(language, wanted) for wanted in accepted)
    )
    return tuple(rejections)
