"""Caso de uso ScoreOffers con fuentes y puntuador en memoria."""

from collections.abc import Sequence
from dataclasses import FrozenInstanceError, asdict

import pytest

from job_helper.application import (
    AspectScoreSummary,
    CriteriaSource,
    DomainError,
    OfferScorer,
    OfferSource,
    ProfileSource,
    ScoredOffers,
    ScoredOfferSummary,
    ScoreOffers,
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
    SimilarOffer,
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


def _offer(name: str, title: str | None = None) -> Offer:
    return Offer(
        offer_id=name,
        url=f"https://example.com/{name}",
        title=title or f"Puesto {name}",
        company=f"Empresa {name}",
        description=f"Descripción {name}",
    )


def _identification(name: str) -> dict[str, str]:
    return {
        "offer_id": name,
        "url": f"https://example.com/{name}",
        "title": f"Puesto {name}",
        "company": f"Empresa {name}",
    }


def _aspects(score: int = 80) -> tuple[AspectScore, ...]:
    return tuple(
        AspectScore(aspect=aspect, score=score, reason=f"motivo {aspect.value}")
        for aspect in RubricAspect
    )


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
    def __init__(self, calls: list[str], error: DomainError | None = None) -> None:
        self._calls = calls
        self._error = error

    def load_criteria(self) -> Criteria:
        self._calls.append("criteria")
        if self._error:
            raise self._error
        return CRITERIA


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
        self,
        *,
        offer: Offer,
        profile: Profile,
        criteria: Criteria,
        similar: Sequence[SimilarOffer] = (),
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
) -> ScoreOffers:
    return ScoreOffers(
        profiles=FakeProfileSource(calls),
        criteria=FakeCriteriaSource(calls),
        offers=FakeOfferSource(calls, offers),
        scorer=scorer or FakeScorer(calls),
    )


def _ids(items: tuple[ScoredOfferSummary | UnscoredOfferSummary, ...]) -> list[str]:
    return [item.offer_id for item in items]


def test_loads_in_order_and_scores_each_offer() -> None:
    calls: list[str] = []
    scorer = FakeScorer(calls)
    # Una excluida por título y más ofertas que `max_offers_opened`: se puntúan todas.
    offers = (_offer("c"), _offer("a", title="Java"), _offer("b"))

    _use_case(calls, *offers, scorer=scorer).execute()

    assert calls == [
        "profile",
        "criteria",
        "offers",
        "score c",
        "score a",
        "score b",
    ]
    assert scorer.requests == [(offer, PROFILE, CRITERIA) for offer in offers]


def test_result_shape() -> None:
    calls: list[str] = []
    scorer = FakeScorer(
        calls,
        {
            "low": [_aspects(69)],
            "x": [_error("score.malformed"), _error("score.malformed")],
            "mid": [tuple(reversed(_aspects(70)))],
            "top": [_aspects(90)],
            "y": [_error("score.invalid"), _error("score.invalid")],
        },
    )
    offers = tuple(_offer(name) for name in ("low", "x", "mid", "top", "y"))

    result = _use_case(calls, *offers, scorer=scorer).execute()

    def summary(name: str, score: int) -> dict[str, object]:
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

    assert asdict(result) == {
        "best": (summary("top", 90), summary("mid", 70)),
        "unscored": (
            _identification("x") | {"code": "score.malformed"},
            _identification("y") | {"code": "score.invalid"},
        ),
    }
    assert type(result) is ScoredOffers
    assert type(result.best[0]) is ScoredOfferSummary
    assert type(result.best[0].aspects[0]) is AspectScoreSummary
    # La clave sale como texto, no como el enumerado del dominio.
    assert type(result.best[0].aspects[0].aspect) is str
    assert type(result.unscored[0]) is UnscoredOfferSummary


@pytest.mark.parametrize(
    ("data", "field"),
    [
        (ScoredOffers(best=(), unscored=()), "best"),
        (
            ScoredOfferSummary(
                offer_id="a", url="u", title="t", company="c", total=1.0, aspects=()
            ),
            "total",
        ),
        (AspectScoreSummary(aspect="salary", score=1, reason="r"), "score"),
        (
            UnscoredOfferSummary(
                offer_id="a", url="u", title="t", company="c", code="score.invalid"
            ),
            "code",
        ),
    ],
)
def test_result_is_immutable(data: object, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(data, field, None)


@pytest.mark.parametrize(
    "first_answer",
    [
        _error("score.malformed"),
        _error("score.missing"),
        _error("score.unexpected"),
        _error("score.invalid"),
        # El puntuador responde, pero el dominio rechaza las notas.
        _aspects()[1:],
        (*_aspects(), _aspects()[0]),
    ],
    ids=["malformed", "missing", "unexpected", "invalid", "incomplete", "repeated"],
)
def test_retries_once_after_invalid_answer(
    first_answer: tuple[AspectScore, ...] | Exception,
) -> None:
    calls: list[str] = []
    scorer = FakeScorer(calls, {"a": [first_answer, _aspects()]})

    result = _use_case(calls, _offer("a"), scorer=scorer).execute()

    assert _ids(result.best) == ["a"]
    assert result.unscored == ()
    assert calls.count("score a") == 2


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
    assert result.unscored == (UnscoredOfferSummary(**_identification("b"), code=code),)
    assert calls[3:] == ["score a", "score b", "score b", "score c"]


@pytest.mark.parametrize("code", ["model.unreachable", "model.not_installed"])
def test_model_error_stops_without_retry(code: str) -> None:
    calls: list[str] = []
    error = _error(code)
    scorer = FakeScorer(calls, {"b": [error]})
    use_case = _use_case(calls, _offer("a"), _offer("b"), _offer("c"), scorer=scorer)

    with pytest.raises(DomainError) as raised:
        use_case.execute()

    assert raised.value is error
    assert calls[3:] == ["score a", "score b"]


@pytest.mark.parametrize("code", ["model.unreachable", "model.not_installed"])
def test_model_error_on_retry_stops(code: str) -> None:
    calls: list[str] = []
    error = _error(code)
    scorer = FakeScorer(calls, {"a": [_error("score.malformed"), error]})
    use_case = _use_case(calls, _offer("a"), _offer("b"), scorer=scorer)

    with pytest.raises(DomainError) as raised:
        use_case.execute()

    assert raised.value is error
    assert calls[3:] == ["score a", "score a"]


@pytest.mark.parametrize(
    "error",
    [RuntimeError("fallo"), _error("offer.invalid")],
    ids=["not_domain", "other_code"],
)
def test_other_error_is_not_retried(error: Exception) -> None:
    calls: list[str] = []
    scorer = FakeScorer(calls, {"a": [error]})
    use_case = _use_case(calls, _offer("a"), _offer("b"), scorer=scorer)

    with pytest.raises(type(error)) as raised:
        use_case.execute()

    assert raised.value is error
    assert calls[3:] == ["score a"]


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
    use_case = ScoreOffers(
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

    assert result == ScoredOffers(best=(), unscored=())
    assert calls == ["profile", "criteria", "offers"]


def test_repeated_offers_are_scored() -> None:
    calls: list[str] = []

    result = _use_case(calls, _offer("a"), _offer("a")).execute()

    assert _ids(result.best) == ["a", "a"]
    assert calls[3:] == ["score a", "score a"]
