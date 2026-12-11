"""Eventos del registro de actividad de LinkedIn."""

from dataclasses import FrozenInstanceError
from datetime import date, datetime

import pytest

from job_helper.domain import (
    ActivityEntry,
    ActivityEvent,
    DomainError,
    StopReason,
    opened_offers_on,
)

NOW = datetime(2026, 3, 10, 12, 30, 5)
TODAY = date(2026, 3, 10)
URL = "https://example.com/jobs/1"
PLAIN_EVENTS = [ActivityEvent.START, ActivityEvent.SEARCH, ActivityEvent.END]


def _opened(at: datetime) -> ActivityEntry:
    return ActivityEntry(at=at, event=ActivityEvent.OFFER_OPENED, url=URL)


def _assert_invalid(field: str, **entry: object) -> DomainError:
    with pytest.raises(DomainError) as raised:
        ActivityEntry(at=NOW, **entry)

    assert (raised.value.code, raised.value.field) == ("activity.invalid", field)
    return raised.value


def test_event_and_reason_keys_are_stable() -> None:
    assert [event.value for event in ActivityEvent] == [
        "start",
        "search",
        "offer_opened",
        "offer_skipped",
        "stop",
        "end",
    ]
    assert {reason.value for reason in StopReason} == {
        "max_searches",
        "max_offers_opened",
        "max_offers_opened_per_day",
        "captcha",
        "checkpoint",
        "challenge_frame",
        "unusual_activity",
        "restricted",
        "session_closed",
        "verification",
        "interrupted",
        "error",
    }


@pytest.mark.parametrize("event", PLAIN_EVENTS)
def test_plain_event_has_no_url_or_reason(event: ActivityEvent) -> None:
    entry = ActivityEntry(at=NOW, event=event)

    assert (entry.url, entry.reason) == (None, None)
    _assert_invalid("url", event=event, url=URL)
    _assert_invalid("reason", event=event, reason=StopReason.ERROR)


def test_offer_opened_carries_only_a_url() -> None:
    assert _opened(NOW).url == URL
    _assert_invalid("url", event=ActivityEvent.OFFER_OPENED)
    _assert_invalid(
        "reason",
        event=ActivityEvent.OFFER_OPENED,
        url=URL,
        reason=StopReason.ERROR,
    )


def test_offer_skipped_carries_only_a_url() -> None:
    # Escenario 10
    assert ActivityEntry(at=NOW, event=ActivityEvent.OFFER_SKIPPED, url=URL).url == URL
    _assert_invalid("url", event=ActivityEvent.OFFER_SKIPPED)
    _assert_invalid(
        "reason",
        event=ActivityEvent.OFFER_SKIPPED,
        url=URL,
        reason=StopReason.ERROR,
    )


@pytest.mark.parametrize("url", ["", f"{URL} otra", f"{URL}\n"])
def test_offer_skipped_url_must_fit_in_one_log_line(url: str) -> None:
    # Escenario 10
    _assert_invalid("url", event=ActivityEvent.OFFER_SKIPPED, url=url)


def test_stop_carries_only_a_reason() -> None:
    entry = ActivityEntry(at=NOW, event=ActivityEvent.STOP, reason=StopReason.CAPTCHA)

    assert entry.reason is StopReason.CAPTCHA
    _assert_invalid("reason", event=ActivityEvent.STOP)
    _assert_invalid("url", event=ActivityEvent.STOP, reason=StopReason.CAPTCHA, url=URL)


@pytest.mark.parametrize(
    "url",
    [
        "",
        " ",
        f" {URL}",
        f"{URL} ",
        f"{URL} otra",
        f"{URL}\n",
        f"{URL}\r\n2026-03-10 12:30:05 end",
        f"{URL}\totra",
        f"{URL} otra",
    ],
)
def test_url_must_fit_in_one_log_line(url: str) -> None:
    # CB-06
    _assert_invalid("url", event=ActivityEvent.OFFER_OPENED, url=url)


def test_invalid_url_error_does_not_copy_it() -> None:
    # RNF-05
    error = _assert_invalid(
        "url", event=ActivityEvent.OFFER_OPENED, url="CENTINELA 7f3a"
    )

    assert "CENTINELA" not in str(error)
    assert "CENTINELA" not in repr(error)


def test_entries_are_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        _opened(NOW).url = "otra"


def test_opened_offers_on_counts_only_that_day() -> None:
    # Escenario 5 y CB-08
    entries = (
        _opened(datetime(2026, 3, 9, 23, 59, 59)),
        _opened(datetime(2026, 3, 10, 0, 0, 0)),
        ActivityEntry(at=NOW, event=ActivityEvent.START),
        ActivityEntry(at=NOW, event=ActivityEvent.SEARCH),
        # La misma URL otra vez: cada línea es un intento.
        _opened(datetime(2026, 3, 10, 23, 59, 59)),
        _opened(datetime(2026, 3, 11, 0, 0, 0)),
        _opened(datetime(2025, 3, 10, 12, 0, 0)),
    )

    assert opened_offers_on(entries, TODAY) == 2
    assert opened_offers_on((), TODAY) == 0


def test_skipped_offers_do_not_count_as_opened() -> None:
    # Escenario 11 y RF-07
    entries = (
        _opened(NOW),
        ActivityEntry(at=NOW, event=ActivityEvent.OFFER_SKIPPED, url=URL),
        ActivityEntry(at=NOW, event=ActivityEvent.OFFER_SKIPPED, url=URL),
    )

    assert opened_offers_on(entries, TODAY) == 1
    assert opened_offers_on(entries[1:], TODAY) == 0


def test_every_risk_signal_is_a_stop_reason() -> None:
    from job_helper.domain import RiskSignal

    assert {signal.value for signal in RiskSignal} <= {r.value for r in StopReason}
