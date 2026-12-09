"""Eventos del registro de actividad y topes de la lectura de LinkedIn."""

from dataclasses import FrozenInstanceError
from datetime import date, datetime

import pytest

from job_helper.domain import (
    ActivityEntry,
    ActivityEvent,
    DomainError,
    Limits,
    ReadingBudget,
    StopReason,
    opened_offers_on,
)

NOW = datetime(2026, 3, 10, 12, 30, 5)
TODAY = date(2026, 3, 10)
URL = "https://example.com/jobs/1"
PLAIN_EVENTS = [ActivityEvent.START, ActivityEvent.SEARCH, ActivityEvent.END]


def _opened(at: datetime) -> ActivityEntry:
    return ActivityEntry(at=at, event=ActivityEvent.OFFER_OPENED, url=URL)


def _budget(**changes: int) -> ReadingBudget:
    values = {
        "max_searches": 2,
        "max_offers_opened": 3,
        "max_offers_opened_per_day": 10,
        "opened_before": 0,
    }
    return ReadingBudget(**(values | changes))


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


def test_budget_from_limits_has_no_attempts() -> None:
    limits = Limits(
        max_searches=4,
        max_offers_opened=5,
        max_offers_opened_per_day=6,
        fit_threshold=70,
    )

    budget = ReadingBudget.from_limits(limits, opened_before=2)

    assert budget == ReadingBudget(
        max_searches=4,
        max_offers_opened=5,
        max_offers_opened_per_day=6,
        opened_before=2,
        searches=0,
        offers_opened=0,
    )


def test_budget_counts_attempts_without_changing_the_original() -> None:
    budget = _budget()

    searched = budget.with_search()
    opened = searched.with_offer_opened()

    assert (budget.searches, budget.offers_opened) == (0, 0)
    assert (searched.searches, searched.offers_opened) == (1, 0)
    assert (opened.searches, opened.offers_opened) == (1, 1)


def test_budget_stops_before_search_over_limit() -> None:
    # Escenario 2
    budget = _budget(max_searches=2)

    assert budget.stop_before_search() is None
    budget = budget.with_search()
    assert budget.stop_before_search() is None
    budget = budget.with_search()
    assert budget.stop_before_search() is StopReason.MAX_SEARCHES
    # El tope de búsquedas no impide abrir ofertas.
    assert budget.stop_before_opening() is None


def test_budget_stops_before_opening_over_run_limit() -> None:
    budget = _budget(max_offers_opened=1)

    assert budget.stop_before_opening() is None
    budget = budget.with_offer_opened()
    assert budget.stop_before_opening() is StopReason.MAX_OFFERS_OPENED
    # El tope de ofertas de la ejecución no impide buscar.
    assert budget.stop_before_search() is None


@pytest.mark.parametrize("opened_before", [3, 4])
def test_budget_with_exhausted_day_stops_search_and_opening(
    opened_before: int,
) -> None:
    budget = _budget(max_offers_opened_per_day=3, opened_before=opened_before)

    assert budget.stop_before_search() is StopReason.MAX_OFFERS_OPENED_PER_DAY
    assert budget.stop_before_opening() is StopReason.MAX_OFFERS_OPENED_PER_DAY


def test_budget_adds_run_attempts_to_the_day() -> None:
    budget = _budget(max_offers_opened_per_day=3, opened_before=1)

    budget = budget.with_offer_opened()
    assert budget.stop_before_opening() is None
    budget = budget.with_offer_opened()
    assert budget.stop_before_opening() is StopReason.MAX_OFFERS_OPENED_PER_DAY


def test_daily_limit_wins_when_both_stop_the_same_attempt() -> None:
    # RF-05
    budget = _budget(
        max_searches=0, max_offers_opened=1, max_offers_opened_per_day=1
    ).with_offer_opened()

    assert budget.stop_before_search() is StopReason.MAX_OFFERS_OPENED_PER_DAY
    assert budget.stop_before_opening() is StopReason.MAX_OFFERS_OPENED_PER_DAY


def test_skipped_offers_do_not_count_as_opened() -> None:
    # Escenario 11 y RF-07
    entries = (
        _opened(NOW),
        ActivityEntry(at=NOW, event=ActivityEvent.OFFER_SKIPPED, url=URL),
        ActivityEntry(at=NOW, event=ActivityEvent.OFFER_SKIPPED, url=URL),
    )

    assert opened_offers_on(entries, TODAY) == 1
    assert opened_offers_on(entries[1:], TODAY) == 0
