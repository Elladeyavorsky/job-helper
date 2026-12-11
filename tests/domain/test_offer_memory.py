"""Memoria de ofertas marcadas: qué se recuerda, qué se saca y qué parecidas llegan."""

from datetime import date

import pytest

from job_helper.domain import (
    SIMILAR_OFFERS_LIMIT,
    MarkedOffer,
    MemoryChanges,
    Offer,
    OfferIdentity,
    OfferMark,
    OfferOrigin,
    OfferStatus,
    SimilarOffer,
    TrackedOffer,
    marked_offer,
    memory_changes,
    similar_offers,
)

TODAY = date(2026, 2, 20)


def _tracked(
    key: int, offer_id: str, mark: OfferMark | None = None, **changes: object
) -> TrackedOffer:
    data = {
        "key": key,
        "identity": OfferIdentity(
            offer_id=offer_id,
            url=f"https://example.com/{offer_id}",
            title=f"Puesto {offer_id}",
            company=f"Empresa {offer_id}",
            location="Madrid",
        ),
        "origin": OfferOrigin.LINKEDIN,
        "status": OfferStatus.SCORED,
        "mark": mark,
        "first_seen": TODAY,
        "last_seen": TODAY,
        "description": f"Descripción {offer_id}",
        "score": None,
    }
    return TrackedOffer(**data | changes)


def _marked(offer_id: str, mark: OfferMark) -> MarkedOffer:
    return MarkedOffer(
        offer_id=offer_id,
        title=f"Puesto {offer_id}",
        company=f"Empresa {offer_id}",
        location="Madrid",
        description=f"Descripción {offer_id}",
        mark=mark,
    )


def _similar(offer_id: str, mark: OfferMark = OfferMark.APPLIED) -> SimilarOffer:
    return SimilarOffer(
        offer_id=offer_id, mark=mark, title=f"Puesto {offer_id}", company="Otra"
    )


def _offer(offer_id: str) -> Offer:
    return Offer(
        offer_id=offer_id,
        url=f"https://example.com/{offer_id}",
        title=f"Puesto {offer_id}",
        company="Empresa",
        description="descripción",
    )


def test_marked_offer_copies_what_memory_keeps() -> None:
    tracked = _tracked(1, "a", OfferMark.NOT_INTERESTED)

    assert marked_offer(tracked) == _marked("a", OfferMark.NOT_INTERESTED)


def test_unmarked_offer_is_not_remembered() -> None:
    assert marked_offer(_tracked(1, "a")) is None


def test_marked_offer_without_saved_description() -> None:
    # CB-04
    tracked = _tracked(1, "a", OfferMark.APPLIED, description=None)

    assert marked_offer(tracked).description is None


def test_memory_changes() -> None:
    # Escenario 4
    tracked = (
        _tracked(1, "a", OfferMark.APPLIED),
        _tracked(2, "b", OfferMark.NOT_INTERESTED),
        _tracked(3, "c", OfferMark.APPLIED),
        _tracked(4, "d"),
    )
    remembered = {
        "b": OfferMark.APPLIED,
        "c": OfferMark.APPLIED,
        "e": OfferMark.APPLIED,
    }

    changes = memory_changes(tracked, remembered)

    assert changes == MemoryChanges(
        remember=(
            _marked("a", OfferMark.APPLIED),
            _marked("b", OfferMark.NOT_INTERESTED),
        ),
        forget=("e",),
    )


def test_remembered_offer_with_same_mark_is_left_alone() -> None:
    tracked = (_tracked(1, "a", OfferMark.APPLIED),)

    changes = memory_changes(tracked, {"a": OfferMark.APPLIED})

    assert changes == MemoryChanges(remember=(), forget=())


def test_empty_inputs_change_nothing() -> None:
    # CB-05
    assert memory_changes((), {}) == MemoryChanges(remember=(), forget=())


def test_offer_id_compares_as_text() -> None:
    tracked = (_tracked(1, "Oferta  Única", OfferMark.APPLIED),)

    changes = memory_changes(tracked, {"oferta unica": OfferMark.APPLIED})

    assert changes == MemoryChanges(remember=(), forget=())


def test_repeated_offer_is_remembered_once() -> None:
    tracked = (
        _tracked(1, "a", OfferMark.APPLIED),
        _tracked(2, "A", OfferMark.NOT_INTERESTED),
    )

    changes = memory_changes(tracked, {})

    assert changes.remember == (_marked("a", OfferMark.APPLIED),)


@pytest.mark.parametrize(
    ("found", "expected"),
    [
        ([], []),
        (
            [_similar("a"), _similar("b"), _similar("c"), _similar("d")],
            ["b", "c", "d"],
        ),
        ([_similar("x"), _similar("y")], ["x", "y"]),
    ],
    ids=["none", "limit_keeps_first_three", "under_limit"],
)
def test_similar_offers_limit(found: list[SimilarOffer], expected: list[str]) -> None:
    # Escenario 5: como mucho tres, y la propia oferta («a») no cuenta
    result = similar_offers(_offer("a"), found)

    assert [item.offer_id for item in result] == expected


def test_similar_offers_never_contains_the_offer_itself() -> None:
    found = [_similar("a"), _similar("b"), _similar("c"), _similar("d")]

    result = similar_offers(_offer("a"), found)

    assert result == (_similar("b"), _similar("c"), _similar("d"))
    assert len(result) == SIMILAR_OFFERS_LIMIT


def test_similar_offers_keeps_memory_order() -> None:
    found = [_similar("z"), _similar("m", OfferMark.NOT_INTERESTED)]

    assert similar_offers(_offer("a"), found) == tuple(found)
