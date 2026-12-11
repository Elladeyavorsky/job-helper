"""Topes, descartes de tarjetas y guardado parcial antes de volver a lanzar un error."""

from dataclasses import replace

import pytest
from fakes import NOW, FakeBlocker, FakeBoard, FakeLog, FakeSources, FakeStore
from support import SEARCH, make_card, make_criteria, make_tracked

from job_helper.application import ReadLinkedInOffers
from job_helper.domain import (
    ActivityEntry,
    ActivityEvent,
    Criteria,
    DomainError,
    Modality,
    OfferOrigin,
    OfferStatus,
    RiskSignal,
    domain_error,
)


class Reading:
    def __init__(self, criteria: Criteria | None = None) -> None:
        self.events: list[str] = []
        self.sources = FakeSources(self.events, criteria or make_criteria())
        self.board = FakeBoard(self.events)
        self.store = FakeStore(self.events)
        self.log = FakeLog(self.events)
        self.blocker = FakeBlocker(self.events)
        self.read = ReadLinkedInOffers(
            criteria=self.sources,
            board=self.board,
            offers=self.store,
            activity_log=self.log,
            blocker=self.blocker,
            now=lambda: NOW,
        )


def test_known_ids_and_duplicates_do_not_consume_openings() -> None:
    run = Reading(make_criteria(**{"limits.max_offers_opened": 1}))
    run.store.offers += [make_tracked("known", origin=OfferOrigin.LEGACY)]
    run.board.results = [(make_card("known"), make_card("new"), make_card("new"))]

    reading = run.read.execute()

    assert reading.offers_opened == 1
    assert [offer.offer_id for offer in reading.opened] == ["new"]
    assert reading.discovered == ()
    assert "open known" not in run.events
    assert run.events.count("open new") == 1


def test_at_most_three_searches_and_thirty_openings() -> None:
    criteria = make_criteria(searches=(replace(SEARCH, locations=("A", "B", "C")),))
    run = Reading(criteria)
    run.board.results = [(), (), tuple(make_card(str(number)) for number in range(34))]

    reading = run.read.execute()

    assert (reading.searches, reading.offers_opened, reading.stop) == (
        3,
        30,
        "max_offers_opened",
    )
    assert len(reading.discovered) == 4
    assert run.events.count("board") == 1


def test_first_search_can_leave_an_opening_for_the_next() -> None:
    remote = replace(SEARCH, locations=("Europe",), max_offers_opened=2)
    hybrid = replace(SEARCH, locations=("Barcelona",), modality=Modality.HYBRID)
    criteria = make_criteria(
        searches=(remote, hybrid), **{"limits.max_offers_opened": 3}
    )
    run = Reading(criteria)
    run.board.results = [
        (make_card("r1"), make_card("r2"), make_card("r3")),
        (make_card("h1"), make_card("h2")),
    ]

    reading = run.read.execute()

    assert reading.searches == 2
    assert [offer.offer_id for offer in reading.opened] == ["r1", "r2", "h1"]
    assert [card.offer_id for card in reading.discovered] == ["r3", "h2"]
    assert reading.stop == "max_offers_opened"


@pytest.mark.parametrize("opened_before", [59, 60])
def test_daily_limit_includes_previous_attempts(opened_before: int) -> None:
    run = Reading()
    run.log.entries = [
        ActivityEntry(
            at=NOW, event=ActivityEvent.OFFER_OPENED, url="https://example.com/"
        )
        for _ in range(opened_before)
    ]
    run.board.results = [(make_card("1"), make_card("2"))]

    reading = run.read.execute()

    assert reading.offers_opened == 60 - opened_before
    assert reading.stop == "max_offers_opened_per_day"
    assert ("board" in run.events) == (opened_before == 59)


@pytest.mark.parametrize("signal", list(RiskSignal))
@pytest.mark.parametrize("stage", ["search", "detail"])
def test_risk_stops_calls_blocks_logs_then_saves(
    signal: RiskSignal, stage: str
) -> None:
    search = replace(SEARCH, locations=("A", "B"))
    run = Reading(
        make_criteria(searches=(search,), **{"exclusions.title_words": ("Java",)})
    )
    error = domain_error(
        "linkedin",
        "risk",
        field=signal.value,
        source="https://www.linkedin.com/checkpoint",
    )
    cards = (make_card("1"), make_card("2", title="Java"))
    expected = {"1": OfferStatus.PENDING_AFTER_RISK, "2": OfferStatus.EXCLUDED}
    if stage == "search":
        run.board.results = [cards, error]
    else:
        run.board.results = [cards + (make_card("3"), make_card("4"))]
        run.board.details["3"] = error
        expected |= dict.fromkeys(("3", "4"), OfferStatus.DISCOVERED)

    with pytest.raises(DomainError) as raised:
        run.read.execute()

    assert raised.value is error
    assert run.events[-4:] == ["block", signal.value, "end", "save"]
    assert run.blocker.details == (signal, NOW, error.source)
    assert len(run.store.writes) == 1
    assert {
        row.identity.offer_id: row.status for row in run.store.writes[0]
    } == expected
    assert run.store.writes[0][0].offer is not None
    assert "open 2" not in run.events
    assert "open 4" not in run.events
    assert run.events.count("search") == (4 if stage == "search" else 2)


def test_risk_keeps_block_when_save_fails() -> None:
    run = Reading()
    run.board.results = [(make_card("1"), make_card("2"))]
    run.board.details["2"] = domain_error("linkedin", "risk", field="captcha")
    run.store.error = OSError("guardar")

    with pytest.raises(DomainError) as raised:
        run.read.execute()

    assert raised.value.code == "linkedin.risk"
    assert raised.value.__cause__ is run.store.error
    assert run.blocker.blocked


def test_non_risk_error_saves_opened_and_propagates() -> None:
    run = Reading()
    run.board.results = [(make_card("1"), make_card("2"))]
    run.board.details["2"] = domain_error("linkedin", "malformed")

    with pytest.raises(DomainError, match="linkedin.malformed"):
        run.read.execute()

    assert run.events[-3:] == ["error", "end", "save"]
    assert [row.status for row in run.store.writes[0]] == [
        OfferStatus.OPENED,
        OfferStatus.DISCOVERED,
    ]
    assert not run.blocker.blocked
