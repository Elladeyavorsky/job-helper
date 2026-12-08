"""Caso de uso SelectAndScoreOffers con fuentes y puntuador en memoria."""

from dataclasses import FrozenInstanceError, asdict, replace

import pytest

from job_helper.application import (
    AspectScoreSummary,
    CriteriaSource,
    DomainError,
    LeftOutOfferSummary,
    OfferScorer,
    OfferSource,
    OfferSummary,
    ProfileSource,
    RejectionSummary,
    ScoredOfferSummary,
    SelectAndScoreOffers,
    SelectedAndScoredOffers,
    UnscoredOfferSummary,
)
from job_helper.domain import (
    AspectScore,
    Criteria,
    Exclusions,
    Limits,
    Modality,
    ModelGuidance,
    Offer,
    Preferences,
    Profile,
    Rubric,
    RubricAspect,
    SalaryPreference,
    ScoringRules,
    Search,
    domain_error,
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

CRITERIA = Criteria(
    searches=(
        Search(
            roles=("rol",),
            locations=("lugar",),
            modality=Modality.REMOTE,
            posted_within="r86400",
        ),
    ),
    limits=Limits(max_searches=1, max_offers_opened=1, fit_threshold=70),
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
        salary_below_minimum=True,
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


def _offer(name: str, **changes: object) -> Offer:
    data = {
        "offer_id": name,
        "url": f"https://example.com/{name}",
        "title": f"Puesto {name}",
        "company": f"Empresa {name}",
        "description": f"Descripción {name}",
    }
    return Offer(**data | changes)


def _identification(name: str, title: str | None = None) -> dict[str, str]:
    return {
        "offer_id": name,
        "url": f"https://example.com/{name}",
        "title": title or f"Puesto {name}",
        "company": f"Empresa {name}",
    }


def _aspects(score: int = 80) -> tuple[AspectScore, ...]:
    return tuple(
        AspectScore(aspect=aspect, score=score, reason=f"motivo {aspect.value}")
        for aspect in RubricAspect
    )


def _scored_fields(name: str, score: int) -> dict[str, object]:
    return _identification(name) | {
        "total": float(score),
        "aspects": tuple(
            {
                "aspect": aspect.value,
                "score": score,
                "reason": f"motivo {aspect.value}",
            }
            for aspect in RubricAspect
        ),
    }


def _error(code: str) -> DomainError:
    return domain_error(*code.split("."))


class FakeProfileSource(ProfileSource):
    def __init__(self, calls: list[str], error: DomainError | None = None) -> None:
        self._calls = calls
        self._error = error

    def load_profile(self) -> Profile:
        self._calls.append("profile")
        if self._error:
            raise self._error
        return PROFILE


class FakeCriteriaSource(CriteriaSource):
    """Devuelve `criteria`, que se puede cambiar entre ejecuciones."""

    def __init__(self, calls: list[str], error: DomainError | None = None) -> None:
        self._calls = calls
        self._error = error
        self.criteria = CRITERIA

    def load_criteria(self) -> Criteria:
        self._calls.append("criteria")
        if self._error:
            raise self._error
        return self.criteria


class FakeOfferSource(OfferSource):
    def __init__(
        self,
        calls: list[str],
        offers: tuple[Offer, ...] = (),
        error: DomainError | None = None,
    ) -> None:
        self._calls = calls
        self._offers = offers
        self._error = error

    def load_offers(self) -> tuple[Offer, ...]:
        self._calls.append("offers")
        if self._error:
            raise self._error
        return self._offers


class FakeScorer(OfferScorer):
    """Responde, por oferta, la secuencia dada; sin secuencia, notas de 80.

    Cada elemento es una tupla de notas o una excepción que se lanza.
    """

    def __init__(
        self,
        calls: list[str],
        answers: dict[str, list[tuple[AspectScore, ...] | Exception]] | None = None,
    ) -> None:
        self._calls = calls
        self._answers = {key: list(value) for key, value in (answers or {}).items()}
        self.requests: list[tuple[Offer, Profile, Criteria]] = []

    def score_aspects(
        self, *, offer: Offer, profile: Profile, criteria: Criteria
    ) -> tuple[AspectScore, ...]:
        self._calls.append(f"score {offer.offer_id}")
        self.requests.append((offer, profile, criteria))
        if offer.offer_id not in self._answers:
            return _aspects()
        answer = self._answers[offer.offer_id].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def _use_case(
    calls: list[str], *offers: Offer, scorer: FakeScorer | None = None
) -> SelectAndScoreOffers:
    return SelectAndScoreOffers(
        profiles=FakeProfileSource(calls),
        criteria=FakeCriteriaSource(calls),
        offers=FakeOfferSource(calls, offers),
        scorer=scorer or FakeScorer(calls),
    )


def _ids(items: tuple[object, ...]) -> list[str]:
    return [item.offer_id for item in items]


def _groups(result: SelectedAndScoredOffers) -> dict[str, list[str]]:
    return {
        "best": _ids(result.best),
        "left_out": _ids(result.left_out),
        "rejected": _ids(result.rejected),
        "unscored": _ids(result.unscored),
    }


def test_changed_criteria_change_rejection() -> None:
    calls: list[str] = []
    criteria = FakeCriteriaSource(calls)
    scorer = FakeScorer(calls)
    use_case = SelectAndScoreOffers(
        profiles=FakeProfileSource(calls),
        criteria=criteria,
        offers=FakeOfferSource(
            calls,
            (
                _offer("a", title="Java"),
                _offer("b", title="Java", salary_max=1000),
            ),
        ),
        scorer=scorer,
    )

    before = use_case.execute()
    assert _ids(before.rejected) == ["a", "b"]
    assert scorer.requests == []

    criteria.criteria = replace(
        CRITERIA, exclusions=replace(CRITERIA.exclusions, title_words=())
    )
    after = use_case.execute()

    assert _ids(after.best) == ["a"]
    # La otra sigue descartada por el motivo que todavía le aplica.
    (rejected,) = after.rejected
    assert rejected.offer_id == "b"
    assert rejected.rejections == (RejectionSummary(reason="salary", detail=None),)
    assert [offer.offer_id for offer, _, _ in scorer.requests] == ["a"]


def test_rejected_offers_are_not_scored() -> None:
    calls: list[str] = []
    scorer = FakeScorer(calls)
    # Hay más aceptadas que `max_offers_opened`: se puntúan todas.
    first, excluded, duplicate, second = (
        _offer("c"),
        _offer("x", title="Java"),
        _offer("d", url="https://example.com/c"),
        _offer("a"),
    )

    result = _use_case(
        calls, first, excluded, duplicate, second, scorer=scorer
    ).execute()

    assert calls == ["profile", "criteria", "offers", "score c", "score a"]
    assert scorer.requests == [(offer, PROFILE, CRITERIA) for offer in (first, second)]
    assert [(item.offer_id, item.rejections) for item in result.rejected] == [
        ("x", (RejectionSummary(reason="title_word", detail="Java"),)),
        ("d", (RejectionSummary(reason="duplicate", detail="c"),)),
    ]


def test_every_offer_appears_once() -> None:
    calls: list[str] = []
    scorer = FakeScorer(
        calls,
        {
            "low": [_aspects(10)],
            "bad": [_error("score.malformed"), _error("score.malformed")],
        },
    )
    names = ("low", "ok1", "ok2", "ok3", "bad", "ok4", "ok5", "ok6")
    offers = (
        *(_offer(name) for name in names),
        _offer("java", title="Java"),
        _offer("copy", url="https://example.com/ok1"),
    )

    result = _use_case(calls, *offers, scorer=scorer).execute()

    assert _groups(result) == {
        "best": ["ok1", "ok2", "ok3", "ok4", "ok5"],
        "left_out": ["ok6", "low"],
        "rejected": ["java", "copy"],
        "unscored": ["bad"],
    }
    grouped = [name for group in _groups(result).values() for name in group]
    assert sorted(grouped) == sorted(offer.offer_id for offer in offers)


def test_duplicate_is_rejected_although_original_is_scored() -> None:
    calls: list[str] = []

    result = _use_case(calls, _offer("a"), _offer("a")).execute()

    assert _groups(result) == {
        "best": ["a"],
        "left_out": [],
        "rejected": ["a"],
        "unscored": [],
    }
    assert result.rejected[0].rejections == (
        RejectionSummary(reason="duplicate", detail="a"),
    )
    assert calls.count("score a") == 1


def test_result_shape() -> None:
    calls: list[str] = []
    scores = {"low": 69, "n1": 90, "n2": 90, "n3": 90, "n4": 90, "n5": 90}
    answers: dict[str, list[tuple[AspectScore, ...] | Exception]] = {
        name: [_aspects(score)] for name, score in scores.items()
    }
    # Las notas salen en el orden de la rúbrica aunque lleguen en otro.
    answers["edge"] = [tuple(reversed(_aspects(70)))]
    answers["x"] = [_error("score.invalid"), _error("score.invalid")]
    offers = (
        *(_offer(name) for name in ("low", "edge", "n1", "n2", "x", "n3", "n4", "n5")),
        _offer("j", title="Java", salary_max=1000),
    )

    result = _use_case(calls, *offers, scorer=FakeScorer(calls, answers)).execute()

    assert asdict(result) == {
        "best": tuple(
            _scored_fields(name, 90) for name in ("n1", "n2", "n3", "n4", "n5")
        ),
        "left_out": (
            _scored_fields("edge", 70) | {"reason": "best_limit"},
            _scored_fields("low", 69) | {"reason": "below_threshold"},
        ),
        # Una sola vez y con todos sus motivos.
        "rejected": (
            _identification("j", "Java")
            | {
                "rejections": (
                    {"reason": "salary", "detail": None},
                    {"reason": "title_word", "detail": "Java"},
                )
            },
        ),
        "unscored": (_identification("x") | {"code": "score.invalid"},),
    }
    assert type(result) is SelectedAndScoredOffers
    assert type(result.best[0]) is ScoredOfferSummary
    assert type(result.best[0].aspects[0]) is AspectScoreSummary
    assert type(result.left_out[0]) is LeftOutOfferSummary
    assert type(result.left_out[0].reason) is str
    assert type(result.rejected[0]) is OfferSummary
    assert type(result.unscored[0]) is UnscoredOfferSummary


@pytest.mark.parametrize(
    ("data", "field"),
    [
        (
            SelectedAndScoredOffers(best=(), left_out=(), rejected=(), unscored=()),
            "best",
        ),
        (
            LeftOutOfferSummary(
                offer_id="a",
                url="u",
                title="t",
                company="c",
                total=1.0,
                aspects=(),
                reason="best_limit",
            ),
            "reason",
        ),
    ],
    ids=["result", "left_out"],
)
def test_result_is_immutable(data: object, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(data, field, None)


def test_total_equal_to_threshold_is_best() -> None:
    calls: list[str] = []
    scorer = FakeScorer(calls, {"a": [_aspects(70)]})

    result = _use_case(calls, _offer("a"), scorer=scorer).execute()

    assert _ids(result.best) == ["a"]
    assert result.left_out == ()


def test_tie_at_fifth_place_keeps_source_order() -> None:
    calls: list[str] = []
    names = ("a", "b", "c", "d", "e", "f")

    result = _use_case(calls, *(_offer(name) for name in names)).execute()

    assert _ids(result.best) == ["a", "b", "c", "d", "e"]
    assert [(item.offer_id, item.reason) for item in result.left_out] == [
        ("f", "best_limit")
    ]


def test_five_fitting_offers_have_no_best_limit() -> None:
    calls: list[str] = []
    scorer = FakeScorer(calls, {"low": [_aspects(10)]})
    names = ("low", "a", "b", "c", "d", "e")

    result = _use_case(
        calls, *(_offer(name) for name in names), scorer=scorer
    ).execute()

    assert _ids(result.best) == ["a", "b", "c", "d", "e"]
    assert [(item.offer_id, item.reason) for item in result.left_out] == [
        ("low", "below_threshold")
    ]


@pytest.mark.parametrize(
    ("second_answer", "code"),
    [
        (_error("score.unexpected"), "score.unexpected"),
        (_aspects()[1:], "score.missing"),
    ],
    ids=["scorer", "domain"],
)
def test_offer_unscored_after_second_failure(
    second_answer: tuple[AspectScore, ...] | Exception, code: str
) -> None:
    calls: list[str] = []
    # La tercera respuesta sería válida, pero no se pide.
    scorer = FakeScorer(
        calls, {"b": [_error("score.malformed"), second_answer, _aspects()]}
    )

    result = _use_case(
        calls, _offer("a"), _offer("b"), _offer("c"), scorer=scorer
    ).execute()

    assert _ids(result.best) == ["a", "c"]
    assert result.left_out == ()
    assert result.unscored == (UnscoredOfferSummary(**_identification("b"), code=code),)
    assert calls[3:] == ["score a", "score b", "score b", "score c"]


def test_retries_once_after_invalid_answer() -> None:
    calls: list[str] = []
    scorer = FakeScorer(calls, {"a": [_error("score.malformed"), _aspects()]})

    result = _use_case(calls, _offer("a"), scorer=scorer).execute()

    assert _ids(result.best) == ["a"]
    assert result.unscored == ()
    assert calls.count("score a") == 2


@pytest.mark.parametrize("code", ["model.unreachable", "model.not_installed"])
@pytest.mark.parametrize("previous_failures", [0, 1], ids=["first", "retry"])
def test_model_error_stops(code: str, previous_failures: int) -> None:
    calls: list[str] = []
    error = _error(code)
    failures = [_error("score.malformed")] * previous_failures
    scorer = FakeScorer(calls, {"b": [*failures, error]})
    use_case = _use_case(calls, _offer("a"), _offer("b"), _offer("c"), scorer=scorer)

    with pytest.raises(DomainError) as raised:
        use_case.execute()

    assert raised.value is error
    assert calls[3:] == ["score a", *["score b"] * (previous_failures + 1)]


@pytest.mark.parametrize(
    ("failing", "code", "loaded"),
    [
        ("profile", "profile.not_found", ["profile"]),
        ("criteria", "criteria.invalid", ["profile", "criteria"]),
        ("offers", "offer.malformed", ["profile", "criteria", "offers"]),
    ],
)
def test_load_error_does_not_call_scorer(
    failing: str, code: str, loaded: list[str]
) -> None:
    calls: list[str] = []
    error = _error(code)
    errors = {failing: error}
    use_case = SelectAndScoreOffers(
        profiles=FakeProfileSource(calls, errors.get("profile")),
        criteria=FakeCriteriaSource(calls, errors.get("criteria")),
        offers=FakeOfferSource(calls, (_offer("a"),), errors.get("offers")),
        scorer=FakeScorer(calls),
    )

    with pytest.raises(DomainError) as raised:
        use_case.execute()

    assert raised.value is error
    assert calls == loaded


def test_no_offers() -> None:
    calls: list[str] = []

    result = _use_case(calls).execute()

    assert result == SelectedAndScoredOffers(
        best=(), left_out=(), rejected=(), unscored=()
    )
    assert calls == ["profile", "criteria", "offers"]


def test_all_rejected_does_not_call_scorer() -> None:
    calls: list[str] = []

    result = _use_case(
        calls, _offer("a", title="Java"), _offer("b", salary_max=1000)
    ).execute()

    assert _groups(result) == {
        "best": [],
        "left_out": [],
        "rejected": ["a", "b"],
        "unscored": [],
    }
    assert calls == ["profile", "criteria", "offers"]
