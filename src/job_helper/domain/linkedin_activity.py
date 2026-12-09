"""Actividad en LinkedIn: los eventos del registro y los topes de la lectura."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import StrEnum
from typing import Self

from job_helper.domain.criteria import Limits
from job_helper.domain.errors import fail


class ActivityEvent(StrEnum):
    """Lo que se anota en el registro; sus claves son estables."""

    START = "start"
    SEARCH = "search"
    OFFER_OPENED = "offer_opened"
    OFFER_SKIPPED = "offer_skipped"
    STOP = "stop"
    END = "end"


class StopReason(StrEnum):
    """Motivo por el que para una lectura; sus claves son estables."""

    MAX_SEARCHES = "max_searches"
    MAX_OFFERS_OPENED = "max_offers_opened"
    MAX_OFFERS_OPENED_PER_DAY = "max_offers_opened_per_day"
    CAPTCHA = "captcha"
    VERIFICATION = "verification"
    INTERRUPTED = "interrupted"
    ERROR = "error"


_EVENTS_WITH_URL = (ActivityEvent.OFFER_OPENED, ActivityEvent.OFFER_SKIPPED)


@dataclass(frozen=True, kw_only=True)
class ActivityEntry:
    """Un evento del registro; solo `offer_opened` y `offer_skipped` llevan URL y solo `stop`, motivo."""

    at: datetime
    event: ActivityEvent
    url: str | None = None
    reason: StopReason | None = None

    def __post_init__(self) -> None:
        if (self.url is not None) != (self.event in _EVENTS_WITH_URL):
            fail("activity", "invalid", field="url")
        # Vacía o con espacios o saltos de línea no cabe en una línea del registro.
        if self.url is not None and self.url.split() != [self.url]:
            fail("activity", "invalid", field="url")
        if (self.reason is not None) != (self.event is ActivityEvent.STOP):
            fail("activity", "invalid", field="reason")


def opened_offers_on(entries: Sequence[ActivityEntry], day: date) -> int:
    """Ofertas que se abrieron ese día."""
    return sum(
        entry.event is ActivityEvent.OFFER_OPENED and entry.at.date() == day
        for entry in entries
    )


@dataclass(frozen=True, kw_only=True)
class ReadingBudget:
    """Topes de una lectura y los intentos que ya ha gastado."""

    max_searches: int
    max_offers_opened: int
    max_offers_opened_per_day: int
    # Ofertas abiertas hoy antes de esta ejecución.
    opened_before: int
    searches: int = 0
    offers_opened: int = 0

    @classmethod
    def from_limits(cls, limits: Limits, *, opened_before: int) -> Self:
        """Presupuesto de una ejecución que aún no ha hecho ningún intento."""
        return cls(
            max_searches=limits.max_searches,
            max_offers_opened=limits.max_offers_opened,
            max_offers_opened_per_day=limits.max_offers_opened_per_day,
            opened_before=opened_before,
        )

    def stop_before_search(self) -> StopReason | None:
        """Tope que impide la siguiente búsqueda; el diario va primero."""
        if self._daily_limit_reached():
            return StopReason.MAX_OFFERS_OPENED_PER_DAY
        if self.searches >= self.max_searches:
            return StopReason.MAX_SEARCHES
        return None

    def stop_before_opening(self) -> StopReason | None:
        """Tope que impide abrir la siguiente oferta; el diario va primero."""
        if self._daily_limit_reached():
            return StopReason.MAX_OFFERS_OPENED_PER_DAY
        if self.offers_opened >= self.max_offers_opened:
            return StopReason.MAX_OFFERS_OPENED
        return None

    def with_search(self) -> Self:
        """El presupuesto con un intento de búsqueda más."""
        return replace(self, searches=self.searches + 1)

    def with_offer_opened(self) -> Self:
        """El presupuesto con un intento de abrir una oferta más."""
        return replace(self, offers_opened=self.offers_opened + 1)

    def _daily_limit_reached(self) -> bool:
        return self.opened_before + self.offers_opened >= self.max_offers_opened_per_day
