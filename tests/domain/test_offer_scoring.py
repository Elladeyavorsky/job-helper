"""Reparto de las ofertas puntuadas: las mejores, como mucho cinco."""

import pytest
from support import make_offer

from job_helper.domain import (
    BEST_OFFERS_LIMIT,
    AspectScore,
    LeftOutOffer,
    LeftOutReason,
    Modality,
    OfferRanking,
    RubricAspect,
    ScoredOffer,
    best_offers,
    rank_offers,
)


def _offer(offer_id: str = "a"):
    return make_offer(offer_id)


def _scored(offer_id: str, total: int) -> ScoredOffer:
    return ScoredOffer(offer=_offer(offer_id), aspects=(), total=total)


def _ids(scored: tuple[ScoredOffer, ...]) -> list[str]:
    return [item.offer.offer_id for item in scored]


def _left_out(left_out: tuple[LeftOutOffer, ...]) -> list[tuple[str, str]]:
    return [(item.scored.offer.offer_id, item.reason.value) for item in left_out]


def test_best_offers_keeps_five_sorted() -> None:
    totals = {"a": 71, "b": 99, "c": 80, "d": 75, "e": 90, "f": 70, "g": 85}
    scored = [_scored(offer_id, total) for offer_id, total in totals.items()]

    best = best_offers(scored, fit_threshold=70)

    assert BEST_OFFERS_LIMIT == 5
    assert _ids(best) == ["b", "e", "g", "c", "d"]


def test_best_offers_ties_keep_source_order() -> None:
    totals = {"z": 80, "y": 90, "b": 80, "x": 75, "a": 80, "w": 71, "v": 70}
    scored = [_scored(offer_id, total) for offer_id, total in totals.items()]

    assert _ids(best_offers(scored, fit_threshold=70)) == ["y", "z", "b", "a", "x"]


@pytest.mark.parametrize(
    ("fit_threshold", "expected"),
    [
        (70, ["above", "full", "equal"]),
        (0, ["full", "above", "equal", "below", "zero"]),
        (100, ["full"]),
    ],
)
def test_best_offers_threshold_is_inclusive(
    fit_threshold: int, expected: list[str]
) -> None:
    scored = [
        _scored("zero", 0),
        _scored("below", 69),
        _scored("equal", 70),
        _scored("above", 71),
        _scored("full", 100),
    ]

    best = best_offers(scored, fit_threshold=fit_threshold)

    assert sorted(_ids(best)) == sorted(expected)
    assert [item.total for item in best] == sorted(
        (item.total for item in best), reverse=True
    )


@pytest.mark.parametrize("scored", [[], [_scored("a", 69)]])
def test_best_offers_can_be_empty(scored: list[ScoredOffer]) -> None:
    assert best_offers(scored, fit_threshold=70) == ()


def test_rank_offers_left_out_reasons() -> None:
    totals = {
        "low": 10,
        "a": 71,
        "b": 99,
        "c": 80,
        "d": 75,
        "near": 69,
        "e": 90,
        "f": 70,
        "g": 85,
    }
    scored = [_scored(offer_id, total) for offer_id, total in totals.items()]

    ranking = rank_offers(scored, fit_threshold=70)

    assert _ids(ranking.best) == ["b", "e", "g", "c", "d"]
    assert _left_out(ranking.left_out) == [
        ("a", "best_limit"),
        ("f", "best_limit"),
        ("near", "below_threshold"),
        ("low", "below_threshold"),
    ]
    kept = [*ranking.best, *(item.scored for item in ranking.left_out)]
    assert len(kept) == len(scored)
    assert all(any(item is original for item in kept) for original in scored)


def test_rank_offers_ties_at_limit_keep_source_order() -> None:
    totals = {"z": 80, "low_1": 50, "y": 90, "x": 85, "w": 85, "b": 80, "a": 80}
    totals["low_2"] = 50
    scored = [_scored(offer_id, total) for offer_id, total in totals.items()]

    ranking = rank_offers(scored, fit_threshold=70)

    assert _ids(ranking.best) == ["y", "x", "w", "z", "b"]
    assert _left_out(ranking.left_out) == [
        ("a", "best_limit"),
        ("low_1", "below_threshold"),
        ("low_2", "below_threshold"),
    ]


@pytest.mark.parametrize("count", [1, BEST_OFFERS_LIMIT])
def test_rank_offers_threshold_is_inclusive(count: int) -> None:
    fitting = [_scored(str(index), 70) for index in range(count)]

    ranking = rank_offers([_scored("below", 69), *fitting], fit_threshold=70)

    assert ranking.best == tuple(fitting)
    assert _left_out(ranking.left_out) == [("below", "below_threshold")]


def test_rank_offers_without_scored_offers() -> None:
    assert rank_offers([], fit_threshold=70) == OfferRanking(best=(), left_out=())


def test_rank_offers_reason_values() -> None:
    assert [reason.value for reason in LeftOutReason] == [
        "below_threshold",
        "best_limit",
        "hybrid_stack_below_threshold",
    ]


def test_hybrid_stack_threshold_applies_only_to_hybrids_and_is_inclusive() -> None:
    def candidate(offer_id: str, modality: Modality, stack: int) -> ScoredOffer:
        return ScoredOffer(
            offer=make_offer(offer_id, modality=modality),
            aspects=(
                AspectScore(
                    aspect=RubricAspect.STACK_FIT, score=stack, reason="motivo"
                ),
            ),
            total=90,
        )

    ranking = rank_offers(
        [
            candidate("híbrida-fuera", Modality.HYBRID, 69),
            candidate("remota", Modality.REMOTE, 69),
            candidate("híbrida-en-el-mínimo", Modality.HYBRID, 70),
        ],
        fit_threshold=70,
        hybrid_stack_threshold=70,
    )

    assert _ids(ranking.best) == ["remota", "híbrida-en-el-mínimo"]
    assert _left_out(ranking.left_out) == [
        ("híbrida-fuera", "hybrid_stack_below_threshold")
    ]


@pytest.mark.parametrize("score", [-1, 101])
def test_aspect_score_out_of_range_is_a_programming_error(score: int) -> None:
    with pytest.raises(ValueError):
        AspectScore(aspect=RubricAspect.SALARY, score=score, reason="motivo")


@pytest.mark.parametrize("reason", ["", "  "])
def test_aspect_reason_cannot_be_empty(reason: str) -> None:
    with pytest.raises(ValueError):
        AspectScore(aspect=RubricAspect.SALARY, score=50, reason=reason)
