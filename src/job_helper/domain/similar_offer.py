"""Oferta marcada parecida a otra que se puntúa."""

from dataclasses import dataclass

from job_helper.domain.offer_selection import OfferMark


@dataclass(frozen=True, kw_only=True)
class SimilarOffer:
    """Oferta marcada parecida a otra, con lo que se le dice al modelo."""

    offer_id: str
    mark: OfferMark
    title: str
    company: str
