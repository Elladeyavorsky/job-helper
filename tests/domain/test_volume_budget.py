"""Presupuesto de una lectura: topes de la ejecución, tope diario y topes duros."""

import pytest

from job_helper.domain import (
    HARD_MAX_OFFERS_OPENED,
    HARD_MAX_OFFERS_OPENED_PER_DAY,
    HARD_MAX_SEARCHES,
    Limits,
    ReadingBudget,
    StopReason,
)


def _budget(**changes: int) -> ReadingBudget:
    values = {
        "max_searches": 2,
        "max_offers_opened": 3,
        "max_offers_opened_per_day": 10,
        "opened_before": 0,
    }
    return ReadingBudget(**(values | changes))


def test_budget_from_limits_has_no_attempts() -> None:
    limits = Limits(
        max_searches=3,
        max_offers_opened=5,
        max_offers_opened_per_day=6,
        fit_threshold=70,
    )

    budget = ReadingBudget.from_limits(limits, opened_before=2)

    assert budget == ReadingBudget(
        max_searches=3,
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


def test_budget_built_by_hand_is_clamped_to_the_hard_caps() -> None:
    budget = ReadingBudget(
        max_searches=50,
        max_offers_opened=500,
        max_offers_opened_per_day=5000,
        opened_before=0,
    )

    assert budget.max_searches == HARD_MAX_SEARCHES
    assert budget.max_offers_opened == HARD_MAX_OFFERS_OPENED
    assert budget.max_offers_opened_per_day == HARD_MAX_OFFERS_OPENED_PER_DAY


@pytest.mark.parametrize("value", [0, -3])
def test_zero_or_negative_budget_allows_nothing(value: int) -> None:
    budget = _budget(max_searches=value, max_offers_opened=value)

    assert budget.max_searches == 0
    assert budget.stop_before_search() is StopReason.MAX_SEARCHES
    assert budget.stop_before_opening() is StopReason.MAX_OFFERS_OPENED


def test_never_more_than_the_caps_whatever_the_order() -> None:
    budget = ReadingBudget.from_limits(
        Limits(
            max_searches=3,
            max_offers_opened=30,
            max_offers_opened_per_day=60,
            fit_threshold=70,
        ),
        opened_before=0,
    )
    while budget.stop_before_search() is None:
        budget = budget.with_search()
        while budget.stop_before_opening() is None:
            budget = budget.with_offer_opened()

    assert (budget.searches, budget.offers_opened) == (3, 30)
