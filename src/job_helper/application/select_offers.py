"""Caso de uso: seleccionar las ofertas que cumplen los criterios."""

from dataclasses import dataclass

from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_source import OfferSource
from job_helper.application.offer_summaries import OfferSummary, summarize_offer
from job_helper.domain import select_offers


@dataclass(frozen=True, kw_only=True)
class SelectedOffers:
    """Aceptadas y descartadas, cada grupo en el orden de la fuente."""

    accepted: tuple[OfferSummary, ...]
    rejected: tuple[OfferSummary, ...]


class SelectOffers:
    """Carga los criterios y después las ofertas; los errores de dominio suben."""

    def __init__(self, *, offers: OfferSource, criteria: CriteriaSource) -> None:
        self._offers = offers
        self._criteria = criteria

    def execute(self) -> SelectedOffers:
        criteria = self._criteria.load_criteria()
        selection = select_offers(self._offers.load_offers(), criteria)
        return SelectedOffers(
            accepted=tuple(summarize_offer(offer) for offer in selection.accepted),
            rejected=tuple(
                summarize_offer(rejected.offer, rejected.rejections)
                for rejected in selection.rejected
            ),
        )
