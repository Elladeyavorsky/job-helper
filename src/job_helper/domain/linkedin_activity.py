"""Actividad en LinkedIn: los eventos del registro."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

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
    # Una por señal de riesgo, con el mismo valor que `RiskSignal`.
    CAPTCHA = "captcha"
    CHECKPOINT = "checkpoint"
    CHALLENGE_FRAME = "challenge_frame"
    UNUSUAL_ACTIVITY = "unusual_activity"
    RESTRICTED = "restricted"
    SESSION_CLOSED = "session_closed"
    # Solo en registros anteriores: hoy una verificación es `checkpoint`.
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
