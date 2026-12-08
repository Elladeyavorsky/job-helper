"""Puntuación de ofertas en el dominio."""

import pytest

from job_helper.domain import (
    BEST_OFFERS_LIMIT,
    AspectScore,
    DomainError,
    LeftOutOffer,
    LeftOutReason,
    Offer,
    OfferRanking,
    Rubric,
    RubricAspect,
    ScoredOffer,
    best_offers,
    rank_offers,
    score_offer,
)

RUBRIC = Rubric(
    role_fit=30,
    stack_fit=20,
    seniority=15,
    modality_and_location=10,
    salary=10,
    company_and_sector=15,
)


def _offer(offer_id: str = "a") -> Offer:
    return Offer(
        offer_id=offer_id,
        url=f"https://example.test/{offer_id}",
        title="puesto",
        company="empresa",
        description="descripción",
    )


def _aspects(*scores: int) -> list[AspectScore]:
    values = scores or (50,) * len(RubricAspect)
    return [
        AspectScore(aspect=aspect, score=score, reason="motivo")
        for aspect, score in zip(RubricAspect, values, strict=True)
    ]


def _scored(offer_id: str, total: float) -> ScoredOffer:
    return ScoredOffer(offer=_offer(offer_id), aspects=(), total=total)


def _ids(scored: tuple[ScoredOffer, ...]) -> list[str]:
    return [item.offer.offer_id for item in scored]


def _left_out(left_out: tuple[LeftOutOffer, ...]) -> list[tuple[str, str]]:
    return [(item.scored.offer.offer_id, item.reason.value) for item in left_out]


def test_total_is_weighted_sum() -> None:
    offer = _offer()

    scored = score_offer(
        offer=offer, aspects=_aspects(81, 70, 60, 50, 40, 33), rubric=RUBRIC
    )

    # (30*81 + 20*70 + 15*60 + 10*50 + 10*40 + 15*33) / 100
    assert scored.total == 61.25
    assert scored.offer is offer


@pytest.mark.parametrize("score", [0, 100])
def test_total_stays_in_range(score: int) -> None:
    aspects = _aspects(*(score,) * len(RubricAspect))

    assert score_offer(offer=_offer(), aspects=aspects, rubric=RUBRIC).total == score


def test_aspects_follow_rubric_order() -> None:
    aspects = _aspects(1, 2, 3, 4, 5, 6)

    scored = score_offer(offer=_offer(), aspects=aspects[::-1], rubric=RUBRIC)

    assert scored.aspects == tuple(aspects)


@pytest.mark.parametrize("aspect", list(RubricAspect))
def test_missing_aspect(aspect: RubricAspect) -> None:
    aspects = [item for item in _aspects() if item.aspect is not aspect]

    with pytest.raises(DomainError) as raised:
        score_offer(offer=_offer(), aspects=aspects, rubric=RUBRIC)

    assert raised.value.code == "score.missing"
    assert raised.value.field == aspect.value


@pytest.mark.parametrize("aspect", list(RubricAspect))
def test_repeated_aspect(aspect: RubricAspect) -> None:
    repeated = AspectScore(aspect=aspect, score=10, reason="motivo")

    with pytest.raises(DomainError) as raised:
        score_offer(offer=_offer(), aspects=[*_aspects(), repeated], rubric=RUBRIC)

    assert raised.value.code == "score.unexpected"
    assert raised.value.field == aspect.value


@pytest.mark.parametrize(
    ("score", "valid"), [(-1, False), (0, True), (100, True), (101, False)]
)
def test_aspect_score_range(score: int, valid: bool) -> None:
    def build() -> AspectScore:
        return AspectScore(aspect=RubricAspect.SALARY, score=score, reason="motivo")

    if valid:
        assert build().score == score
        return
    with pytest.raises(DomainError) as raised:
        build()
    assert raised.value.code == "score.invalid"
    assert raised.value.field == "salary"


@pytest.mark.parametrize("reason", ["", "  \n\t"])
def test_aspect_reason_cannot_be_empty(reason: str) -> None:
    with pytest.raises(DomainError) as raised:
        AspectScore(aspect=RubricAspect.SENIORITY, score=50, reason=reason)

    assert raised.value.code == "score.invalid"
    assert raised.value.field == "seniority"


def test_zero_weight_aspect() -> None:
    rubric = Rubric(
        role_fit=100,
        stack_fit=0,
        seniority=0,
        modality_and_location=0,
        salary=0,
        company_and_sector=0,
    )

    scored = score_offer(
        offer=_offer(), aspects=_aspects(40, 100, 100, 100, 100, 100), rubric=rubric
    )

    assert scored.total == 40
    assert [item.score for item in scored.aspects] == [40, 100, 100, 100, 100, 100]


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
        _scored("below", 69.95),
        _scored("equal", 70),
        _scored("above", 70.05),
        _scored("full", 100),
    ]

    best = best_offers(scored, fit_threshold=fit_threshold)

    assert sorted(_ids(best)) == sorted(expected)
    assert [item.total for item in best] == sorted(
        (item.total for item in best), reverse=True
    )


@pytest.mark.parametrize("scored", [[], [_scored("a", 69.95)]])
def test_best_offers_can_be_empty(scored: list[ScoredOffer]) -> None:
    assert best_offers(scored, fit_threshold=70) == ()


def test_rank_offers_left_out_reasons() -> None:
    totals = {
        "low": 10,
        "a": 71,
        "b": 99,
        "c": 80,
        "d": 75,
        "near": 69.95,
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

    ranking = rank_offers([_scored("below", 69.95), *fitting], fit_threshold=70)

    assert ranking.best == tuple(fitting)
    assert _left_out(ranking.left_out) == [("below", "below_threshold")]


def test_rank_offers_without_scored_offers() -> None:
    assert rank_offers([], fit_threshold=70) == OfferRanking(best=(), left_out=())


def test_rank_offers_reason_values() -> None:
    assert [reason.value for reason in LeftOutReason] == [
        "below_threshold",
        "best_limit",
    ]
