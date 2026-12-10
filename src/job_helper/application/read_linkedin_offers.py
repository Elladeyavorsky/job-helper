"""Caso de uso: leer ofertas de LinkedIn sin pasar de los topes."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from job_helper.application.activity_log import ActivityLog
from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_board import OfferBoard
from job_helper.application.offer_store import OfferStore
from job_helper.domain import (
    ActivityEntry,
    ActivityEvent,
    Criteria,
    DomainError,
    Offer,
    ReadingBudget,
    StopReason,
    TrackedOffer,
    discard_reason,
    opened_offers_on,
)

# Avisos del portal que detienen la lectura sin que el error suba.
_BOARD_WARNINGS = {
    "linkedin.captcha": StopReason.CAPTCHA,
    "linkedin.verification": StopReason.VERIFICATION,
}


# Oferta que no se puede leer: se salta y la lectura sigue.
_INVALID_OFFER = "offer.invalid"


@dataclass(frozen=True, kw_only=True)
class LinkedInReading:
    """Ofertas leídas, en orden, e intentos de la ejecución.

    `stop` es la clave del motivo de la parada, o `None` si no la hubo.
    """

    offers: tuple[Offer, ...]
    searches: int
    offers_opened: int
    stop: str | None


class ReadLinkedInOffers:
    """Hace las búsquedas planificadas y abre sus resultados, anotando cada paso.

    Cada intento se anota antes de la llamada, así que cuenta aunque falle. Un
    tope, un captcha o una verificación terminan la lectura con lo leído. Una
    oferta que falla con `offer.invalid` al abrirla se salta y se anota como
    `offer_skipped`; una interrupción o cualquier otro error se anotan y suben.
    """

    def __init__(
        self,
        *,
        criteria: CriteriaSource,
        board: OfferBoard,
        offers: OfferStore,
        activity_log: ActivityLog,
        now: Callable[[], datetime],
    ) -> None:
        self._criteria = criteria
        self._board = board
        self._offers = offers
        self._activity_log = activity_log
        self._now = now

    def execute(self) -> LinkedInReading:
        criteria = self._criteria.load_criteria()
        # Antes de anotar `start`: un registro o un almacén ilegibles se quedan
        # como están.
        opened_before = opened_offers_on(
            self._activity_log.load_entries(), self._now().date()
        )
        tracked = self._offers.load_tracked_offers()
        budget = ReadingBudget.from_limits(criteria.limits, opened_before=opened_before)
        self._record(ActivityEvent.START)
        try:
            reading = self._read(criteria, tracked, budget)
        except KeyboardInterrupt:
            self._record_end(StopReason.INTERRUPTED)
            raise
        except Exception:
            self._record_end(StopReason.ERROR)
            raise
        self._record_end(StopReason(reading.stop) if reading.stop else None)
        return reading

    def _read(
        self,
        criteria: Criteria,
        tracked: Sequence[TrackedOffer],
        budget: ReadingBudget,
    ) -> LinkedInReading:
        offers: list[Offer] = []
        opened_urls: set[str] = set()
        stop: StopReason | None = None
        try:
            for query in criteria.search_queries():
                stop = budget.stop_before_search()
                if stop:
                    break
                self._record(ActivityEvent.SEARCH)
                budget = budget.with_search()
                for card in self._board.search(query):
                    url = card.url
                    if url in opened_urls:
                        continue
                    # Una descartada no gasta tope ni deja anotación.
                    if discard_reason(card, criteria.exclusions, tracked):
                        continue
                    stop = budget.stop_before_opening()
                    if stop:
                        break
                    self._record(ActivityEvent.OFFER_OPENED, url=url)
                    budget = budget.with_offer_opened()
                    opened_urls.add(url)
                    try:
                        offers.append(self._board.open_offer(url))
                    except DomainError as error:
                        if error.code != _INVALID_OFFER:
                            raise
                        self._record(ActivityEvent.OFFER_SKIPPED, url=url)
                if stop:
                    break
        except DomainError as error:
            stop = _BOARD_WARNINGS.get(error.code)
            if stop is None:
                raise
        return LinkedInReading(
            offers=tuple(offers),
            searches=budget.searches,
            offers_opened=budget.offers_opened,
            stop=stop.value if stop else None,
        )

    def _record_end(self, reason: StopReason | None) -> None:
        if reason:
            self._record(ActivityEvent.STOP, reason=reason)
        self._record(ActivityEvent.END)

    def _record(
        self,
        event: ActivityEvent,
        *,
        url: str | None = None,
        reason: StopReason | None = None,
    ) -> None:
        self._activity_log.append_entry(
            ActivityEntry(at=self._now(), event=event, url=url, reason=reason)
        )
