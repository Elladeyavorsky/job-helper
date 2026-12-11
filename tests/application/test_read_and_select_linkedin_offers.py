"""El recorrido de LinkedIn con ofertas guardadas, nuevas y descartadas."""

from datetime import timedelta

import pytest
from fakes import FakeMemory, FakeSession
from support import TODAY, make_card, make_criteria, make_offer, make_tracked
from test_read_linkedin_offers import Reading

from job_helper.application import ReadAndSelectLinkedInOffers, SelectLinkedInOffers
from job_helper.domain import DomainError, OfferMark, OfferOrigin, OfferStatus


def use_case(run: Reading) -> ReadAndSelectLinkedInOffers:
    return ReadAndSelectLinkedInOffers(
        profiles=run.sources,
        criteria=run.sources,
        session=FakeSession(run.events),
        read_offers=run.read,
        select_offers=SelectLinkedInOffers(
            store=run.store, memory=FakeMemory(), today=lambda: TODAY
        ),
    )


def test_blocked_before_session_or_board() -> None:
    run = Reading()
    run.blocker.blocked = True

    with pytest.raises(DomainError, match="run.blocked"):
        use_case(run).execute()

    assert run.events == ["profile", "criteria", "is_blocked"]


def test_pending_and_excluded_with_detail_are_evaluated_without_reopening() -> None:
    yesterday = TODAY - timedelta(days=1)
    run = Reading(make_criteria(**{"limits.fit_threshold": 0}))
    run.store.offers = [
        make_tracked(
            "pending",
            status=OfferStatus.PENDING_AFTER_RISK,
            with_offer=True,
            last_seen=yesterday,
        ),
        make_tracked("opened", key=2, status=OfferStatus.OPENED, with_offer=True),
        make_tracked(
            "excluded",
            key=3,
            status=OfferStatus.EXCLUDED,
            with_offer=True,
            last_seen=yesterday,
        ),
        make_tracked("card", key=4, status=OfferStatus.EXCLUDED),
        make_tracked(
            "elsewhere",
            key=5,
            origin=OfferOrigin.LOCAL,
            status=OfferStatus.OPENED,
            with_offer=True,
        ),
    ]
    run.board.results = [
        (make_card("pending"), make_card("opened"), make_card("excluded"))
    ]

    result = use_case(run).execute()

    assert run.events[:3] == ["profile", "criteria", "is_blocked"]
    assert run.events.index("session") < run.events.index("search")
    assert not any(event.startswith("open ") for event in run.events)
    assert result.pending_reviewed == 2
    assert result.offers_read == 0
    assert [item.offer_id for item in result.selection.best] == [
        "pending",
        "opened",
        "excluded",
    ]
    assert len(run.store.writes) == 1
    assert run.store.offers[0].last_seen == run.store.offers[2].last_seen == yesterday
    assert run.store.offers[3].status is OfferStatus.EXCLUDED


def test_card_rechecked_on_return_and_detail_excluded_for_next_run() -> None:
    run = Reading(
        make_criteria(
            **{"exclusions.technologies": ("Java",), "limits.fit_threshold": 0}
        )
    )
    run.board.results = [(make_card("card", title="Java"), make_card("detail"))]
    run.board.details["detail"] = make_offer("detail", description="Java")
    first = use_case(run).execute()

    assert first.offers_opened == 1
    assert [row.offer is not None for row in run.store.writes[0]] == [False, True]
    assert len(first.selection.rejected) == 2

    run.sources.criteria = make_criteria(**{"limits.fit_threshold": 0})
    run.board.results = [(make_card("card"), make_card("detail"))]
    second = use_case(run).execute()

    assert second.offers_opened == 1
    assert [item.offer_id for item in second.selection.best] == ["card", "detail"]
    assert run.events.count("open detail") == 1


def test_mark_in_another_origin_prevents_scoring_pending() -> None:
    run = Reading(make_criteria(**{"limits.fit_threshold": 0}))
    run.store.offers = [
        make_tracked("a", status=OfferStatus.PENDING_AFTER_RISK, with_offer=True),
        make_tracked("a", key=2, origin=OfferOrigin.LEGACY, mark=OfferMark.APPLIED),
    ]

    result = use_case(run).execute()

    assert result.selection.best == ()
    assert result.selection.rejected[0].rejections[0].reason == "applied"
    assert result.pending_reviewed == 0
    assert run.store.writes == []
