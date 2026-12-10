"""Seguimiento de ofertas entre ejecuciones."""

import hashlib
from dataclasses import fields, replace
from datetime import date

import pytest

from job_helper.domain import (
    AspectScore,
    Criteria,
    Exclusions,
    Limits,
    Modality,
    ModelGuidance,
    Offer,
    OfferIdentity,
    OfferMark,
    OfferStatus,
    Preferences,
    Profile,
    Rubric,
    RubricAspect,
    SalaryPreference,
    ScoringRules,
    Search,
    Sighting,
    SimilarOffer,
    StoredScore,
    TrackedOffer,
    find_by_offer_id,
    record_sighting,
    reuse_score,
    review_offers,
    score_offer,
    scoring_fingerprint,
)

BEFORE = date(2026, 1, 10)
TODAY = date(2026, 2, 20)

CRITERIA = Criteria(
    searches=(
        Search(
            roles=("rol",),
            locations=("lugar",),
            modality=Modality.REMOTE,
            posted_within="r86400",
        ),
    ),
    limits=Limits(
        max_searches=1,
        max_offers_opened=1,
        max_offers_opened_per_day=1,
        fit_threshold=70,
    ),
    preferences=Preferences(
        levels=(),
        modalities=(),
        hybrid_locations=(),
        salary=SalaryPreference(minimum=30000, desired=(35000, 40000)),
        company_types=(),
        prefers_own_product=True,
        sectors=(),
        contract_preferred="indefinido",
        contract_accepted=(),
    ),
    exclusions=Exclusions(
        seniority=(),
        modalities=(),
        hybrid_outside_preferred_locations=False,
        salary_below_minimum=False,
        title_words=("Java",),
        description_words=(),
        sectors=(),
        contract_types=(),
    ),
    accepted_languages=("español",),
    model_guidance=ModelGuidance(penalize=()),
    rubric=Rubric(
        role_fit=30,
        stack_fit=20,
        seniority=15,
        modality_and_location=10,
        salary=10,
        company_and_sector=15,
    ),
    rules=ScoringRules(missing_data_does_not_penalize=True),
)

PROFILE = Profile(
    summary="resumen",
    experience="experiencia",
    education="formación",
    stack_mastered="dominado",
    stack_learning="aprendiendo",
    languages="idiomas",
    looking_for="busco",
    not_wanted="no quiero",
    ideal_offer_examples="ideales",
    rejected_offer_examples="rechazadas",
)

ASPECTS = tuple(
    AspectScore(aspect=aspect, score=80, reason="motivo") for aspect in RubricAspect
)


def _offer(name: str = "1", /, **changes: object) -> Offer:
    data = {
        "offer_id": name,
        "url": f"https://example.com/{name}",
        "title": f"Puesto {name}",
        "company": "Empresa",
        "description": "descripción",
    }
    return Offer(**data | changes)


def _tracked(
    offer: Offer,
    *,
    key: int = 1,
    mark: OfferMark | None = None,
    score: StoredScore | None = None,
) -> TrackedOffer:
    return TrackedOffer(
        key=key,
        identity=offer.identity,
        status=OfferStatus.SEEN,
        mark=mark,
        first_seen=BEFORE,
        last_seen=BEFORE,
        score=score,
    )


def _score(fingerprint: str = "huella") -> StoredScore:
    return StoredScore(aspects=ASPECTS, total=80.0, fingerprint=fingerprint)


def _reasons(review) -> dict[str, list[tuple[str, str | None]]]:
    return {
        item.offer.offer_id: [(r.reason.value, r.detail) for r in item.rejections]
        for item in review.rejected
    }


def test_status_and_mark_values_are_stable() -> None:
    assert [status.value for status in OfferStatus] == ["seen", "rejected", "scored"]
    assert [mark.value for mark in OfferMark] == ["applied", "not_interested"]


SAVED = {
    "offer_id": "Ref-Á",
    "url": "https://example.com/guardada",
    "title": "Programación Python",
    "company": "Compañía Ejemplo",
    "location": "Villaejemplo",
}


@pytest.mark.parametrize(
    "changes",
    [
        {"offer_id": " ref-a "},
        {"url": "HTTPS://EXAMPLE.COM/guardada "},
        {
            "title": " programacion   PYTHON",
            "company": "compania  ejemplo",
            "location": "VILLAEJEMPLO ",
        },
    ],
    ids=["offer_id", "url", "title_company_location"],
)
def test_review_matches_tracked_offer(changes: dict) -> None:
    saved = _tracked(Offer(**SAVED, description=""))
    offer = _offer("otra", **changes)

    review = review_offers([offer], CRITERIA, [saved])

    assert review.accepted == (Sighting(offer=offer, tracked=saved),)
    assert review.rejected == ()


@pytest.mark.parametrize(
    ("saved_location", "location"),
    [("Madrid", None), (None, "Madrid"), (None, None), ("Madrid", "Villaejemplo")],
)
def test_title_and_company_need_the_same_location(
    saved_location: str | None, location: str | None
) -> None:
    # CB-03
    saved = _tracked(_offer("a", title="Puesto", location=saved_location))
    offer = _offer("b", title="Puesto", location=location)

    review = review_offers([offer], CRITERIA, [saved])

    assert review.accepted == (Sighting(offer=offer, tracked=None),)


def test_tracked_offer_matches_once() -> None:
    # CB-02: cuenta la primera guardada y cada una se asigna una sola vez.
    first = _tracked(_offer("a", location="Villaejemplo"), key=1)
    second = _tracked(_offer("b"), key=2)
    # Coincide con las dos guardadas.
    both = _offer("a", url="https://example.com/b")
    # Solo coincide con la primera, ya tomada, y no repite a `both`.
    taken = _offer(
        "c", url="https://example.com/c", title="Puesto a", location="Villaejemplo"
    )

    review = review_offers([both, taken], CRITERIA, [first, second])

    assert review.accepted == (
        Sighting(offer=both, tracked=first),
        Sighting(offer=taken, tracked=None),
    )


def test_later_offer_takes_the_next_free_match() -> None:
    first = _tracked(_offer("a", location="Villaejemplo"), key=1)
    second = _tracked(_offer("b", title="Puesto a", location="Villaejemplo"), key=2)
    offers = [
        _offer("a"),
        _offer("c", title="Puesto a", location="Villaejemplo"),
    ]

    review = review_offers(offers, CRITERIA, [first, second])

    assert [item.tracked for item in review.accepted] == [first, second]


def test_duplicate_does_not_look_for_a_tracked_offer() -> None:
    # RF-05
    saved = _tracked(_offer("b"), mark=OfferMark.APPLIED)
    original = _offer("a")
    duplicate = _offer("b", url="https://example.com/a")
    offers = [original, duplicate]

    review = review_offers(offers, CRITERIA, [saved])

    assert review.accepted == (Sighting(offer=original, tracked=None),)
    assert _reasons(review) == {"b": [("duplicate", "a")]}
    assert review.rejected_sightings == ()


@pytest.mark.parametrize("mark", list(OfferMark))
def test_marked_offer_is_rejected_with_its_mark(mark: OfferMark) -> None:
    saved = _tracked(_offer("a"), mark=mark)
    offer = _offer("a")

    review = review_offers([offer], CRITERIA, [saved])

    assert review.accepted == ()
    assert _reasons(review) == {"a": [(mark.value, None)]}
    assert review.rejected_sightings == (Sighting(offer=offer, tracked=saved),)


def test_review_keeps_the_file_order() -> None:
    offers = [
        _offer("excluida", title="Java"),
        _offer("buena"),
        _offer("buena"),
        _offer("marcada"),
        _offer("otra"),
    ]
    saved = _tracked(offers[3], mark=OfferMark.NOT_INTERESTED)

    review = review_offers(offers, CRITERIA, [saved])

    assert [item.offer for item in review.accepted] == [offers[1], offers[4]]
    assert [item.offer for item in review.rejected] == [offers[0], *offers[2:4]]
    assert [item.offer for item in review.rejected_sightings] == [offers[0], offers[3]]


def _fingerprint(**changes: object) -> str:
    data = {
        "offer": _offer(),
        "profile": PROFILE,
        "criteria": CRITERIA,
        "model": "modelo",
    }
    return scoring_fingerprint(**data | changes)


OFFER_CHANGES = {
    "offer_id": "2",
    "url": "https://example.com/2",
    "title": "Otro",
    "company": "Otra",
    "description": "otra",
    "location": "Madrid",
    "modality": Modality.REMOTE,
    "seniority": "junior",
    "salary_min": 1000,
    "salary_max": 2000,
    "contract_type": "temporal",
    "sector": "salud",
    "required_languages": ("inglés",),
}


def test_fingerprint_is_stable_for_equal_inputs() -> None:
    again = _fingerprint(
        offer=_offer(), profile=replace(PROFILE), criteria=replace(CRITERIA)
    )

    assert _fingerprint() == again
    assert len(again) == 64
    assert set(again) <= set("0123456789abcdef")


@pytest.mark.parametrize(
    "changes",
    [
        *(
            {"offer": replace(_offer(), **{name: value})}
            for name, value in OFFER_CHANGES.items()
        ),
        *(
            {"profile": replace(PROFILE, **{field.name: "cambiado"})}
            for field in fields(Profile)
        ),
        {"criteria": replace(CRITERIA, accepted_languages=("inglés",))},
        {
            "criteria": replace(
                CRITERIA, rules=ScoringRules(missing_data_does_not_penalize=False)
            )
        },
        {"model": "otro-modelo"},
    ],
)
def test_fingerprint_changes_with_each_input(changes: dict) -> None:
    assert _fingerprint(**changes) != _fingerprint()


def _similar(offer_id: str, mark: OfferMark = OfferMark.APPLIED) -> SimilarOffer:
    return SimilarOffer(offer_id=offer_id, mark=mark, title="Puesto", company="Otra")


def test_fingerprint_without_similar_is_unchanged() -> None:
    # Escenario 8
    decided = (_offer(), PROFILE, CRITERIA, "modelo")
    previous = hashlib.sha256(repr(decided).encode()).hexdigest()

    assert _fingerprint() == previous
    assert _fingerprint(similar=()) == previous


def test_fingerprint_ignores_similar_order() -> None:
    # Escenario 8
    first, second = _similar("x"), _similar("y", OfferMark.NOT_INTERESTED)

    assert _fingerprint(similar=(first, second)) == _fingerprint(
        similar=(second, first)
    )


@pytest.mark.parametrize(
    "similar",
    [
        (_similar("x"),),
        (_similar("x", OfferMark.NOT_INTERESTED),),
        (_similar("x"), _similar("y")),
    ],
    ids=["one", "other_mark", "two"],
)
def test_fingerprint_changes_with_similar(similar: tuple[SimilarOffer, ...]) -> None:
    # Escenario 7
    assert _fingerprint(similar=similar) != _fingerprint()


def test_every_offer_field_is_covered_by_the_fingerprint_test() -> None:
    assert set(OFFER_CHANGES) == {field.name for field in fields(Offer)}


def test_score_with_the_same_fingerprint_is_reused() -> None:
    offer = _offer()
    sighting = Sighting(offer=offer, tracked=_tracked(offer, score=_score()))

    reused = reuse_score(sighting, fingerprint="huella", rubric=CRITERIA.rubric)

    assert reused == score_offer(offer=offer, aspects=ASPECTS, rubric=CRITERIA.rubric)


@pytest.mark.parametrize(
    "tracked",
    [
        None,
        _tracked(_offer()),
        _tracked(_offer(), score=_score("otra-huella")),
    ],
    ids=["new", "without_score", "other_fingerprint"],
)
def test_score_is_not_reused(tracked: TrackedOffer | None) -> None:
    sighting = Sighting(offer=_offer(), tracked=tracked)

    assert reuse_score(sighting, fingerprint="huella", rubric=CRITERIA.rubric) is None


def test_record_new_offer() -> None:
    offer = _offer(location="Madrid")

    recorded = record_sighting(
        Sighting(offer=offer, tracked=None),
        status=OfferStatus.SCORED,
        score=_score(),
        today=TODAY,
    )

    assert recorded == TrackedOffer(
        key=None,
        identity=offer.identity,
        status=OfferStatus.SCORED,
        mark=None,
        first_seen=TODAY,
        last_seen=TODAY,
        score=_score(),
        description=offer.description,
    )


@pytest.mark.parametrize(
    ("score", "expected"),
    [(None, _score("anterior")), (_score("nueva"), _score("nueva"))],
    ids=["keeps_previous", "replaces"],
)
def test_record_known_offer(score: StoredScore | None, expected: StoredScore) -> None:
    saved = _tracked(
        _offer("a"), key=7, mark=OfferMark.APPLIED, score=_score("anterior")
    )
    offer = _offer("a", title="Título nuevo", company="Nueva", location="Madrid")

    recorded = record_sighting(
        Sighting(offer=offer, tracked=saved),
        status=OfferStatus.REJECTED,
        score=score,
        today=TODAY,
    )

    assert recorded == TrackedOffer(
        key=7,
        identity=offer.identity,
        status=OfferStatus.REJECTED,
        mark=OfferMark.APPLIED,
        first_seen=BEFORE,
        last_seen=TODAY,
        score=expected,
        description=offer.description,
    )


@pytest.mark.parametrize("mark", [OfferMark.NOT_INTERESTED, None])
def test_with_mark_returns_a_copy(mark: OfferMark | None) -> None:
    saved = _tracked(_offer(), mark=OfferMark.APPLIED)

    changed = saved.with_mark(mark)

    assert changed == replace(saved, mark=mark)
    assert saved.mark is OfferMark.APPLIED


def test_find_by_offer_id_returns_the_first_saved() -> None:
    # CB-08
    first = _tracked(_offer("Ref-Á"), key=1)
    second = _tracked(_offer("ref-a"), key=2)

    assert find_by_offer_id([first, second], " REF-A ") is first


@pytest.mark.parametrize("offer_id", ["otra", "", "https://example.com/a"])
def test_find_by_offer_id_without_match(offer_id: str) -> None:
    saved = TrackedOffer(
        key=1,
        identity=OfferIdentity(
            offer_id="a",
            url="https://example.com/a",
            title="Puesto",
            company="Empresa",
            location=None,
        ),
        status=OfferStatus.SEEN,
        mark=None,
        first_seen=BEFORE,
        last_seen=BEFORE,
        score=None,
    )

    assert find_by_offer_id([saved], offer_id) is None
