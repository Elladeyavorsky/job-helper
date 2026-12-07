"""Caso de uso: seleccionar las ofertas que cumplen los criterios."""

from dataclasses import dataclass

from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_source import OfferSource
from job_helper.domain import Offer, Rejection, select_offers


@dataclass(frozen=True, kw_only=True)
class RejectionSummary:
    """Código estable de un motivo de descarte y su detalle."""

    reason: str
    detail: str | None


@dataclass(frozen=True, kw_only=True)
class OfferSummary:
    """Identificación de una oferta; sin motivos si está aceptada."""

    offer_id: str
    url: str
    title: str
    company: str
    rejections: tuple[RejectionSummary, ...]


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
            accepted=tuple(_summarize(offer) for offer in selection.accepted),
            rejected=tuple(
                _summarize(rejected.offer, rejected.rejections)
                for rejected in selection.rejected
            ),
        )


def _summarize(offer: Offer, rejections: tuple[Rejection, ...] = ()) -> OfferSummary:
    return OfferSummary(
        offer_id=offer.offer_id,
        url=offer.url,
        title=offer.title,
        company=offer.company,
        rejections=tuple(
            RejectionSummary(reason=rejection.reason.value, detail=rejection.detail)
            for rejection in rejections
        ),
    )
