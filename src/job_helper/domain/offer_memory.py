"""Memoria de ofertas marcadas: qué se recuerda y qué llega como parecida."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from job_helper.domain.offer import Offer
from job_helper.domain.offer_selection import OfferMark
from job_helper.domain.offer_tracking import TrackedOffer
from job_helper.domain.similar_offer import SimilarOffer
from job_helper.domain.text_match import same_text

SIMILAR_OFFERS_LIMIT = 3


@dataclass(frozen=True, kw_only=True)
class MarkedOffer:
    """Lo que la memoria guarda de una oferta marcada."""

    offer_id: str
    title: str
    company: str
    location: str | None
    description: str | None
    mark: OfferMark


@dataclass(frozen=True, kw_only=True)
class MemoryChanges:
    """Lo que hay que guardar y sacar para que la memoria siga a las guardadas."""

    remember: tuple[MarkedOffer, ...]
    forget: tuple[str, ...]


def marked_offer(tracked: TrackedOffer) -> MarkedOffer | None:
    """La oferta como la guarda la memoria; `None` si no tiene marca."""
    if tracked.mark is None:
        return None
    return MarkedOffer(
        offer_id=tracked.identity.offer_id,
        title=tracked.identity.title,
        company=tracked.identity.company,
        location=tracked.identity.location,
        description=tracked.description,
        mark=tracked.mark,
    )


def memory_changes(
    tracked: Sequence[TrackedOffer], remembered: Mapping[str, OfferMark]
) -> MemoryChanges:
    """Marcadas que faltan o cambiaron de marca, y recordadas sin oferta marcada."""
    marked: list[MarkedOffer] = []
    for item in tracked:
        offer = marked_offer(item)
        # Una oferta repetida cuenta una vez, como en `find_by_offer_id`.
        if offer is not None and not any(
            same_text(offer.offer_id, earlier.offer_id) for earlier in marked
        ):
            marked.append(offer)
    remember = tuple(
        offer for offer in marked if _remembered_mark(remembered, offer) != offer.mark
    )
    forget = tuple(
        offer_id
        for offer_id in remembered
        if not any(same_text(offer_id, offer.offer_id) for offer in marked)
    )
    return MemoryChanges(remember=remember, forget=forget)


def similar_offers(
    offer: Offer, found: Sequence[SimilarOffer]
) -> tuple[SimilarOffer, ...]:
    """Las parecidas que llegan al modelo: sin la propia oferta y como mucho tres."""
    others = tuple(
        item for item in found if not same_text(item.offer_id, offer.offer_id)
    )
    return others[:SIMILAR_OFFERS_LIMIT]


def _remembered_mark(
    remembered: Mapping[str, OfferMark], offer: MarkedOffer
) -> OfferMark | None:
    return next(
        (
            mark
            for offer_id, mark in remembered.items()
            if same_text(offer_id, offer.offer_id)
        ),
        None,
    )
