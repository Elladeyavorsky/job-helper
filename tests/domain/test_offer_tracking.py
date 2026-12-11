"""Seguimiento de ofertas: estados, origen, ofertas conocidas, marcas y registros."""

from dataclasses import replace
from datetime import date

import pytest
from support import CRITERIA, TODAY, make_criteria, make_offer, make_tracked

from job_helper.domain import (
    AspectScore,
    OfferMark,
    OfferOrigin,
    OfferStatus,
    RubricAspect,
    StoredScore,
    counts_as_known,
    find_by_offer_id,
    find_linkedin,
    known_linkedin_ids,
    mark_of,
    record,
    record_sighting,
    review_offers,
)

YESTERDAY = date(2026, 12, 10)
SCORE = StoredScore(
    aspects=tuple(
        AspectScore(aspect=aspect, score=50, reason="motivo") for aspect in RubricAspect
    ),
    total=50,
)


def test_status_origin_and_mark_values_are_stable() -> None:
    assert [status.value for status in OfferStatus] == [
        "discovered",
        "opened",
        "pending_after_risk",
        "scored",
        "excluded",
        "rejected",
        "seen",
    ]
    assert [origin.value for origin in OfferOrigin] == ["linkedin", "local", "legacy"]
    assert [mark.value for mark in OfferMark] == ["applied", "not_interested"]


@pytest.mark.parametrize(
    ("origin", "status", "with_offer", "known"),
    [
        (OfferOrigin.LINKEDIN, OfferStatus.DISCOVERED, False, False),
        (OfferOrigin.LINKEDIN, OfferStatus.OPENED, True, True),
        (OfferOrigin.LINKEDIN, OfferStatus.PENDING_AFTER_RISK, True, True),
        (OfferOrigin.LINKEDIN, OfferStatus.SCORED, True, True),
        # Descartada sin abrir: se puede volver a evaluar si aparece.
        (OfferOrigin.LINKEDIN, OfferStatus.EXCLUDED, False, False),
        # Descartada tras abrirla: no se reabre, se reevalúa con lo guardado.
        (OfferOrigin.LINKEDIN, OfferStatus.EXCLUDED, True, True),
        (OfferOrigin.LEGACY, OfferStatus.SEEN, False, True),
        (OfferOrigin.LEGACY, OfferStatus.REJECTED, False, True),
        (OfferOrigin.LEGACY, OfferStatus.SCORED, False, True),
        (OfferOrigin.LOCAL, OfferStatus.SCORED, False, False),
    ],
)
def test_counts_as_known(
    origin: OfferOrigin, status: OfferStatus, with_offer: bool, known: bool
) -> None:
    tracked = make_tracked(origin=origin, status=status, with_offer=with_offer)

    assert counts_as_known(tracked) is known


def test_known_linkedin_ids() -> None:
    tracked = [
        make_tracked("a", status=OfferStatus.SCORED),
        make_tracked("b", status=OfferStatus.DISCOVERED),
        make_tracked("c", origin=OfferOrigin.LEGACY, status=OfferStatus.SEEN),
        make_tracked("d", origin=OfferOrigin.LOCAL),
    ]

    assert known_linkedin_ids(tracked) == frozenset({"a", "c"})


def test_mark_is_found_in_any_origin_by_identity() -> None:
    marked = make_tracked("x", origin=OfferOrigin.LEGACY, mark=OfferMark.NOT_INTERESTED)
    offer = make_offer("x")

    assert mark_of(offer.identity, [make_tracked("y"), marked]) is (
        OfferMark.NOT_INTERESTED
    )
    assert mark_of(make_offer("z").identity, [marked]) is None


def test_review_matches_only_rows_of_the_same_origin() -> None:
    legacy = make_tracked("a", origin=OfferOrigin.LEGACY)
    local = make_tracked("a", key=2, origin=OfferOrigin.LOCAL)

    only_legacy = review_offers([make_offer("a")], CRITERIA, [legacy])
    with_local = review_offers([make_offer("a")], CRITERIA, [legacy, local])

    # Una oferta del fichero con una fila legacy se reprocesa como nueva.
    assert only_legacy.accepted[0].tracked is None
    assert with_local.accepted[0].tracked is local


@pytest.mark.parametrize("mark", list(OfferMark))
def test_marked_offer_is_rejected_whatever_the_origin(mark: OfferMark) -> None:
    legacy = make_tracked("a", origin=OfferOrigin.LEGACY, mark=mark)

    review = review_offers([make_offer("a")], CRITERIA, [legacy])

    assert review.accepted == ()
    assert [r.reason.value for r in review.rejected[0].rejections] == [mark.value]
    # La marcada no se vuelve a guardar: su fila ya tiene la marca.
    assert review.rejected_sightings == ()


def test_excluded_local_offer_is_saved() -> None:
    criteria = make_criteria(**{"exclusions.title_words": ("puesto",)})

    review = review_offers([make_offer("a")], criteria, [])

    assert len(review.rejected_sightings) == 1


def test_duplicate_does_not_look_for_a_tracked_offer() -> None:
    tracked = make_tracked("a", origin=OfferOrigin.LOCAL)

    review = review_offers([make_offer("a"), make_offer("a")], CRITERIA, [tracked])

    assert review.accepted[0].tracked is tracked
    assert [r.reason.value for r in review.rejected[0].rejections] == ["duplicate"]
    assert review.rejected_sightings == ()


def test_record_new_offer() -> None:
    offer = make_offer("n")

    new = record(
        None,
        identity=offer.identity,
        origin=OfferOrigin.LINKEDIN,
        status=OfferStatus.PENDING_AFTER_RISK,
        today=TODAY,
        description=offer.description,
        offer=offer,
    )

    assert new.key is None
    assert new.mark is None
    assert (new.first_seen, new.last_seen) == (TODAY, TODAY)
    assert new.offer is offer
    assert new.origin is OfferOrigin.LINKEDIN


def test_record_keeps_key_mark_first_seen_score_and_offer() -> None:
    old = make_tracked(
        "a",
        key=9,
        mark=OfferMark.APPLIED,
        first_seen=YESTERDAY,
        last_seen=YESTERDAY,
        score=SCORE,
        with_offer=True,
    )

    updated = record(
        old,
        identity=old.identity,
        origin=OfferOrigin.LINKEDIN,
        status=OfferStatus.EXCLUDED,
        today=TODAY,
    )

    assert updated.key == 9
    assert updated.mark is OfferMark.APPLIED
    assert updated.first_seen == YESTERDAY
    assert updated.last_seen == TODAY
    assert updated.score == SCORE
    assert updated.offer == old.offer
    assert updated.status is OfferStatus.EXCLUDED


def test_reevaluated_offer_keeps_its_last_seen() -> None:
    old = make_tracked("a", last_seen=YESTERDAY, with_offer=True)

    updated = record(
        old,
        identity=old.identity,
        origin=OfferOrigin.LINKEDIN,
        status=OfferStatus.SCORED,
        today=TODAY,
        seen_today=False,
    )

    assert updated.last_seen == YESTERDAY


def test_record_sighting_is_local_by_default() -> None:
    review = review_offers([make_offer("a")], CRITERIA, [])

    saved = record_sighting(
        review.accepted[0], status=OfferStatus.SCORED, score=SCORE, today=TODAY
    )

    assert saved.origin is OfferOrigin.LOCAL
    assert saved.score == SCORE


@pytest.mark.parametrize("mark", [*OfferMark, None])
def test_with_mark_returns_a_copy(mark: OfferMark | None) -> None:
    tracked = make_tracked()

    assert tracked.with_mark(mark) == replace(tracked, mark=mark)


def test_find_by_offer_id_and_find_linkedin() -> None:
    legacy = make_tracked("a", key=1, origin=OfferOrigin.LEGACY)
    linkedin = make_tracked("a", key=2)

    assert find_by_offer_id([legacy, linkedin], " A ") is legacy
    assert find_linkedin([legacy, linkedin], "a") is linkedin
    assert find_linkedin([legacy], "a") is None
