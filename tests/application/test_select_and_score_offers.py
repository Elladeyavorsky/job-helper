"""Caso de uso SelectAndScoreOffers con fuentes, puntuador y almacén en memoria."""

from collections.abc import Callable, Sequence
from dataclasses import FrozenInstanceError, asdict, replace
from datetime import date
from pathlib import Path

import pytest

from job_helper.application import (
    AspectScoreSummary,
    CriteriaSource,
    DomainError,
    LeftOutOfferSummary,
    MarkOffer,
    OfferMemory,
    OfferScorer,
    OfferSource,
    OfferStore,
    OfferSummary,
    ProfileSource,
    RejectionSummary,
    ScoredOfferSummary,
    SelectAndScoreOffers,
    SelectedAndScoredOffers,
    UnmarkOffer,
    UnscoredOfferSummary,
)
from job_helper.domain import (
    SIMILAR_OFFERS_LIMIT,
    AspectScore,
    Criteria,
    Exclusions,
    Limits,
    MarkedOffer,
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
    SimilarOffer,
    StoredScore,
    TrackedOffer,
    domain_error,
    scoring_fingerprint,
)
from job_helper.infrastructure.storage import SqliteOfferStore

BEFORE = date(2026, 1, 10)
TODAY = date(2026, 2, 20)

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
    """Devuelve `profile`, que se puede cambiar entre ejecuciones."""

    def __init__(self, calls: list[str], error: DomainError | None = None) -> None:
        self._calls = calls
        self._error = error
        self.profile = PROFILE

    def load_profile(self) -> Profile:
        self._calls.append("profile")
        if self._error:
            raise self._error
        return self.profile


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
    """Devuelve `offers`, que se puede cambiar entre ejecuciones."""

    def __init__(
        self,
        calls: list[str],
        offers: tuple[Offer, ...] = (),
        error: DomainError | None = None,
    ) -> None:
        self._calls = calls
        self.offers = offers
        self._error = error

    def load_offers(self) -> tuple[Offer, ...]:
        self._calls.append("offers")
        if self._error:
            raise self._error
        return self.offers


class FakeScorer(OfferScorer):
    """Responde, por oferta, la secuencia dada; sin secuencia, notas de 80.

    Cada elemento es una tupla de notas o una excepción que se lanza.
    """

    model = "modelo"

    def __init__(
        self,
        calls: list[str],
        answers: dict[str, list[tuple[AspectScore, ...] | Exception]] | None = None,
    ) -> None:
        self._calls = calls
        self._answers = {key: list(value) for key, value in (answers or {}).items()}
        self.requests: list[tuple[Offer, Profile, Criteria]] = []
        self.similar_requests: list[tuple[SimilarOffer, ...]] = []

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
        self.similar_requests.append(tuple(similar))
        if offer.offer_id not in self._answers:
            return _aspects()
        answer = self._answers[offer.offer_id].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeStore(OfferStore):
    """Guarda en memoria, en orden de alta, y anota cada escritura en `saves`."""

    def __init__(
        self, calls: list[str] | None = None, error: DomainError | None = None
    ) -> None:
        self._calls = [] if calls is None else calls
        self._error = error
        self.offers: tuple[TrackedOffer, ...] = ()
        self.saves: list[tuple[TrackedOffer, ...]] = []

    def load_tracked_offers(self) -> tuple[TrackedOffer, ...]:
        self._calls.append("load")
        if self._error:
            raise self._error
        return self.offers

    def save_tracked_offers(self, offers: Sequence[TrackedOffer]) -> None:
        self._calls.append("save")
        self.saves.append(tuple(offers))
        stored = {item.key: item for item in self.offers}
        for item in offers:
            key = len(stored) + 1 if item.key is None else item.key
            # La marca de una ya guardada no se escribe, como pide el puerto.
            mark = item.mark if item.key is None else stored[key].mark
            stored[key] = replace(item, key=key, mark=mark)
        self.offers = tuple(stored.values())

    def save_offer_mark(self, key: int, mark: OfferMark | None) -> None:
        self.offers = tuple(
            replace(item, mark=mark) if item.key == key else item
            for item in self.offers
        )

    def by_id(self) -> dict[str, TrackedOffer]:
        return {item.identity.offer_id: item for item in self.offers}


class FakeOfferMemory(OfferMemory):
    """Memoria en un diccionario que anota cada llamada en `calls`.

    `similar` son las parecidas de cualquier oferta. `error` hace fallar cada
    operación; `similar_errors` solo la búsqueda de las ofertas que nombra.
    """

    def __init__(
        self,
        calls: list[str] | None = None,
        *,
        entries: Sequence[MarkedOffer] = (),
        similar: Sequence[SimilarOffer] = (),
        error: DomainError | None = None,
        similar_errors: dict[str, DomainError] | None = None,
    ) -> None:
        self._calls = [] if calls is None else calls
        self.entries: dict[str, MarkedOffer] = {item.offer_id: item for item in entries}
        self.similar = tuple(similar)
        self._error = error
        self._similar_errors = similar_errors or {}
        self.searched: list[str] = []
        self.limits: list[int] = []

    def _touch(self, call: str) -> None:
        self._calls.append(f"memory {call}")
        if self._error:
            raise self._error

    def remembered_marks(self) -> dict[str, OfferMark]:
        self._touch("marks")
        return {offer_id: item.mark for offer_id, item in self.entries.items()}

    def remember(self, offer: MarkedOffer) -> None:
        self._touch(f"remember {offer.offer_id}")
        self.entries[offer.offer_id] = offer

    def forget(self, offer_id: str) -> None:
        self._touch(f"forget {offer_id}")
        self.entries.pop(offer_id, None)

    def find_similar(self, offer: Offer, *, limit: int) -> tuple[SimilarOffer, ...]:
        self._touch(f"similar {offer.offer_id}")
        self.searched.append(offer.offer_id)
        self.limits.append(limit)
        if offer.offer_id in self._similar_errors:
            raise self._similar_errors[offer.offer_id]
        return self.similar


def _use_case(
    calls: list[str],
    *offers: Offer,
    scorer: FakeScorer | None = None,
    store: OfferStore | None = None,
    memory: OfferMemory | None = None,
    profiles: FakeProfileSource | None = None,
    criteria: FakeCriteriaSource | None = None,
    today: Callable[[], date] = lambda: TODAY,
) -> SelectAndScoreOffers:
    return SelectAndScoreOffers(
        profiles=profiles or FakeProfileSource(calls),
        criteria=criteria or FakeCriteriaSource(calls),
        offers=FakeOfferSource(calls, offers),
        scorer=scorer or FakeScorer(calls),
        store=store or FakeStore(),
        memory=FakeOfferMemory() if memory is None else memory,
        today=today,
    )


def _requested(scorer: FakeScorer) -> list[str]:
    return [offer.offer_id for offer, _, _ in scorer.requests]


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
        store=FakeStore(),
        memory=FakeOfferMemory(),
        today=lambda: TODAY,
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
        "memory_available": True,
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
            SelectedAndScoredOffers(
                best=(), left_out=(), rejected=(), unscored=(), memory_available=True
            ),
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
        store=FakeStore(calls),
        memory=FakeOfferMemory(calls),
        today=lambda: TODAY,
    )

    with pytest.raises(DomainError) as raised:
        use_case.execute()

    assert raised.value is error
    assert calls == loaded


def test_no_offers() -> None:
    calls: list[str] = []

    result = _use_case(calls).execute()

    assert result == SelectedAndScoredOffers(
        best=(), left_out=(), rejected=(), unscored=(), memory_available=True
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


SIX = ("a", "b", "c", "d", "e", "f")


def test_second_run_reuses_scores() -> None:
    calls: list[str] = []
    store = FakeStore()
    scores = {"a": 90, "b": 10, "c": 80, "d": 75, "e": 85, "f": 70, "g": 95}
    offers = tuple(_offer(name) for name in scores)
    first_scorer = FakeScorer(
        calls, {name: [_aspects(score)] for name, score in scores.items()}
    )
    first = _use_case(calls, *offers, scorer=first_scorer, store=store).execute()

    scorer = FakeScorer(calls)
    second = _use_case(calls, *offers, scorer=scorer, store=store).execute()

    assert scorer.requests == []
    assert second == first
    assert [item.total for item in second.best] == [95.0, 90.0, 85.0, 80.0, 75.0]
    assert [item.total for item in second.left_out] == [70.0, 10.0]
    assert len(store.offers) == len(scores)


@pytest.mark.parametrize(
    ("changed", "requested"),
    [
        ("profile", ["a", "b"]),
        ("criteria", ["a", "b"]),
        ("model", ["a", "b"]),
        ("offer", ["b"]),
    ],
)
def test_changed_input_scores_again(changed: str, requested: list[str]) -> None:
    calls: list[str] = []
    store = FakeStore()
    profiles = FakeProfileSource(calls)
    criteria = FakeCriteriaSource(calls)
    offers = (_offer("a"), _offer("b"))
    _use_case(
        calls, *offers, store=store, profiles=profiles, criteria=criteria
    ).execute()
    before = store.by_id()

    scorer = FakeScorer(calls, {name: [_aspects(90)] for name in requested})
    match changed:
        case "profile":
            profiles.profile = replace(PROFILE, summary="otro resumen")
        case "criteria":
            criteria.criteria = replace(CRITERIA, accepted_languages=("inglés",))
        case "model":
            scorer.model = "otro modelo"
        case "offer":
            offers = (offers[0], replace(offers[1], description="otra"))
    _use_case(
        calls,
        *offers,
        scorer=scorer,
        store=store,
        profiles=profiles,
        criteria=criteria,
    ).execute()

    assert _requested(scorer) == requested
    after = store.by_id()
    for name in ("a", "b"):
        if name in requested:
            assert after[name].score.total == 90.0
            assert after[name].score.aspects == _aspects(90)
            assert after[name].score.fingerprint != before[name].score.fingerprint
        else:
            assert after[name].score == before[name].score


def test_not_interested_offer_gives_up_its_place() -> None:
    calls: list[str] = []
    store = FakeStore()
    offers = tuple(_offer(name) for name in SIX)
    first = _use_case(calls, *offers, store=store).execute()
    assert _ids(first.best) == ["a", "b", "c", "d", "e"]

    MarkOffer(store=store, memory=FakeOfferMemory()).execute(
        offer_id="b", mark="not_interested"
    )
    scorer = FakeScorer(calls)
    # Con otro modelo se puntúa todo de nuevo, salvo la marcada.
    scorer.model = "otro modelo"
    result = _use_case(calls, *offers, scorer=scorer, store=store).execute()

    assert _groups(result) == {
        "best": ["a", "c", "d", "e", "f"],
        "left_out": [],
        "rejected": ["b"],
        "unscored": [],
    }
    assert result.rejected[0].rejections == (
        RejectionSummary(reason="not_interested", detail=None),
    )
    assert _requested(scorer) == ["a", "c", "d", "e", "f"]


def test_applied_offer_is_rejected() -> None:
    calls: list[str] = []
    store = FakeStore()
    _use_case(calls, _offer("a"), store=store).execute()
    score = store.by_id()["a"].score

    MarkOffer(store=store, memory=FakeOfferMemory()).execute(
        offer_id="a", mark="applied"
    )
    scorer = FakeScorer(calls)
    result = _use_case(calls, _offer("a"), scorer=scorer, store=store).execute()

    assert _groups(result) == {
        "best": [],
        "left_out": [],
        "rejected": ["a"],
        "unscored": [],
    }
    assert result.rejected[0].rejections == (
        RejectionSummary(reason="applied", detail=None),
    )
    assert scorer.requests == []
    stored = store.by_id()["a"]
    assert stored.status is OfferStatus.REJECTED
    assert stored.mark is OfferMark.APPLIED
    assert stored.score == score


def test_unmarked_offer_competes_again() -> None:
    calls: list[str] = []
    store = FakeStore()
    offers = (_offer("a"), _offer("b"))
    first = _use_case(calls, *offers, store=store).execute()
    MarkOffer(store=store, memory=FakeOfferMemory()).execute(
        offer_id="a", mark="applied"
    )
    _use_case(calls, *offers, store=store).execute()

    UnmarkOffer(store=store, memory=FakeOfferMemory()).execute(offer_id="a")
    scorer = FakeScorer(calls)
    result = _use_case(calls, *offers, scorer=scorer, store=store).execute()

    assert result == first
    assert scorer.requests == []
    assert store.by_id()["a"].status is OfferStatus.SCORED


def test_known_offer_keeps_first_seen() -> None:
    calls: list[str] = []
    store = FakeStore()
    _use_case(
        calls, _offer("a"), _offer("gone"), store=store, today=lambda: BEFORE
    ).execute()
    MarkOffer(store=store, memory=FakeOfferMemory()).execute(
        offer_id="a", mark="applied"
    )
    gone = store.by_id()["gone"]
    renamed = _offer(
        "new",
        url="https://example.com/a",
        title="Otro puesto",
        company="Otra empresa",
        location="Madrid",
    )

    _use_case(calls, renamed, store=store).execute()

    known, absent = store.offers
    assert known.identity == OfferIdentity(
        offer_id="new",
        url="https://example.com/a",
        title="Otro puesto",
        company="Otra empresa",
        location="Madrid",
    )
    assert (known.first_seen, known.last_seen) == (BEFORE, TODAY)
    assert known.mark is OfferMark.APPLIED
    # La que no está en el fichero conserva lo guardado.
    assert absent == gone


def test_saved_statuses() -> None:
    calls: list[str] = []
    store = FakeStore(calls)
    scorer = FakeScorer(
        calls, {"bad": [_error("score.malformed"), _error("score.malformed")]}
    )
    excluded = _offer("java", title="Java")
    scored = _offer("ok")
    copy = _offer("copy", url="https://example.com/ok")
    days: list[date] = []

    def today() -> date:
        days.append(TODAY)
        return TODAY

    _use_case(
        calls,
        excluded,
        scored,
        _offer("bad"),
        copy,
        scorer=scorer,
        store=store,
        today=today,
    ).execute()

    saved = store.by_id()
    # La duplicada no se guarda.
    assert {name: item.status for name, item in saved.items()} == {
        "java": OfferStatus.REJECTED,
        "ok": OfferStatus.SCORED,
        "bad": OfferStatus.SEEN,
    }
    for item in saved.values():
        assert (item.first_seen, item.last_seen, item.mark) == (TODAY, TODAY, None)
    assert saved["java"].score is None
    assert saved["bad"].score is None
    assert saved["ok"].identity == scored.identity
    assert saved["ok"].score == StoredScore(
        aspects=_aspects(),
        total=80.0,
        fingerprint=scoring_fingerprint(
            offer=scored, profile=PROFILE, criteria=CRITERIA, model="modelo"
        ),
    )
    # Una sola escritura, al final, y un solo vistazo al reloj.
    assert len(store.saves) == 1
    assert calls == [
        "profile",
        "criteria",
        "offers",
        "load",
        "score ok",
        "score bad",
        "score bad",
        "save",
    ]
    assert len(days) == 1


def test_duplicate_does_not_change_stored_offer() -> None:
    calls: list[str] = []
    store = FakeStore()
    _use_case(
        calls, _offer("a"), _offer("b"), store=store, today=lambda: BEFORE
    ).execute()
    other = store.by_id()["b"]
    # Repite la dirección de «a» y el identificador de «b», que está guardada.
    duplicate = _offer("b", url="https://example.com/a")

    _use_case(calls, _offer("a"), duplicate, store=store).execute()

    assert len(store.offers) == 2
    assert store.by_id()["b"] == other


def test_store_error_does_not_call_scorer() -> None:
    calls: list[str] = []
    error = _error("store.malformed")
    store = FakeStore(calls, error)

    with pytest.raises(DomainError) as raised:
        _use_case(calls, _offer("a"), store=store).execute()

    assert raised.value is error
    assert calls == ["profile", "criteria", "offers", "load"]
    assert store.saves == []


@pytest.mark.parametrize("code", ["model.unreachable", "model.not_installed"])
def test_model_error_saves_nothing(code: str) -> None:
    calls: list[str] = []
    store = FakeStore()
    offers = (_offer("a"), _offer("b"))
    _use_case(calls, *offers, store=store, today=lambda: BEFORE).execute()
    before = store.offers
    scorer = FakeScorer(calls, {"b": [_error(code)]})
    scorer.model = "otro modelo"

    with pytest.raises(DomainError):
        _use_case(calls, *offers, scorer=scorer, store=store).execute()

    assert _requested(scorer) == ["a", "b"]
    assert store.offers == before
    assert len(store.saves) == 1


def test_no_offers_saves_nothing() -> None:
    calls: list[str] = []
    store = FakeStore()

    _use_case(calls, store=store).execute()

    assert store.saves == []


def test_unscored_offer_keeps_stored_score() -> None:
    calls: list[str] = []
    store = FakeStore()
    _use_case(calls, _offer("a"), store=store).execute()
    score = store.by_id()["a"].score
    failing = FakeScorer(
        calls, {"a": [_error("score.malformed"), _error("score.malformed")]}
    )
    failing.model = "otro modelo"

    result = _use_case(calls, _offer("a"), scorer=failing, store=store).execute()

    assert _ids(result.unscored) == ["a"]
    stored = store.by_id()["a"]
    assert stored.status is OfferStatus.SEEN
    assert stored.score == score

    # Con la huella que no coincide se vuelve a pedir la nota.
    scorer = FakeScorer(calls)
    scorer.model = "otro modelo"
    _use_case(calls, _offer("a"), scorer=scorer, store=store).execute()

    assert _requested(scorer) == ["a"]


class ActingScorer(FakeScorer):
    """Antes de puntuar la oferta `during` llama a `act`: la ejecución está a medias."""

    def __init__(self, during: str, act: Callable[[], object]) -> None:
        super().__init__([])
        self._during = during
        self._act = act

    def score_aspects(
        self,
        *,
        offer: Offer,
        profile: Profile,
        criteria: Criteria,
        similar: Sequence[SimilarOffer] = (),
    ) -> tuple[AspectScore, ...]:
        if offer.offer_id == self._during:
            self._act()
        return super().score_aspects(
            offer=offer, profile=profile, criteria=criteria, similar=similar
        )


def _stored_a(store: OfferStore) -> TrackedOffer:
    return next(
        item for item in store.load_tracked_offers() if item.identity.offer_id == "a"
    )


def _store_with_a(tmp_path: Path, mark: str | None) -> SqliteOfferStore:
    """Almacén real con «a» guardada en una ejecución anterior."""
    store = SqliteOfferStore(tmp_path / "offers.sqlite3")
    _use_case([], _offer("a"), store=store, today=lambda: BEFORE).execute()
    if mark:
        MarkOffer(store=store, memory=FakeOfferMemory()).execute(
            offer_id="a", mark=mark
        )
    return store


@pytest.mark.parametrize(
    ("before", "during", "status"),
    [
        (None, "applied", OfferStatus.SCORED),
        ("applied", "not_interested", OfferStatus.REJECTED),
    ],
    ids=["put", "changed"],
)
def test_mark_changed_during_run_is_kept(
    tmp_path: Path, before: str | None, during: str, status: OfferStatus
) -> None:
    store = _store_with_a(tmp_path, before)
    # «b» es nueva: se puntúa después de leer las guardadas y antes de guardar.
    scorer = ActingScorer(
        "b",
        lambda: MarkOffer(store=store, memory=FakeOfferMemory()).execute(
            offer_id="a", mark=during
        ),
    )

    _use_case([], _offer("a"), _offer("b"), scorer=scorer, store=store).execute()

    assert _requested(scorer) == ["b"]
    stored = _stored_a(store)
    assert stored.mark is OfferMark(during)
    # El estado es el que decidió la ejecución con la marca que leyó (CB-01).
    assert (stored.status, stored.last_seen) == (status, TODAY)


def test_mark_removed_during_run_is_kept(tmp_path: Path) -> None:
    store = _store_with_a(tmp_path, "applied")
    scorer = ActingScorer(
        "b",
        lambda: UnmarkOffer(store=store, memory=FakeOfferMemory()).execute(
            offer_id="a"
        ),
    )

    result = _use_case(
        [], _offer("a"), _offer("b"), scorer=scorer, store=store
    ).execute()

    assert _requested(scorer) == ["b"]
    # La ejecución en curso decide con la marca que leyó al empezar (CB-01).
    assert _ids(result.rejected) == ["a"]
    stored = _stored_a(store)
    assert stored.mark is None
    assert (stored.status, stored.last_seen) == (OfferStatus.REJECTED, TODAY)


def _sim(offer_id: str, mark: OfferMark = OfferMark.APPLIED) -> SimilarOffer:
    return SimilarOffer(
        offer_id=offer_id,
        mark=mark,
        title=f"Puesto {offer_id}",
        company=f"Empresa {offer_id}",
    )


def _marked(offer_id: str, mark: OfferMark) -> MarkedOffer:
    """Lo que la memoria guarda de `_offer(offer_id)` marcada."""
    return MarkedOffer(
        offer_id=offer_id,
        title=f"Puesto {offer_id}",
        company=f"Empresa {offer_id}",
        location=None,
        description=f"Descripción {offer_id}",
        mark=mark,
    )


def test_syncs_memory_before_scoring() -> None:
    # Escenario 4
    calls: list[str] = []
    store = FakeStore()
    _use_case([], _offer("a"), _offer("c"), store=store, today=lambda: BEFORE).execute()
    MarkOffer(store=store, memory=FakeOfferMemory()).execute(
        offer_id="a", mark="applied"
    )
    memory = FakeOfferMemory(
        calls,
        entries=(
            _marked("a", OfferMark.NOT_INTERESTED),
            _marked("z", OfferMark.APPLIED),
        ),
    )

    _use_case(
        calls, _offer("a"), _offer("c"), _offer("b"), store=store, memory=memory
    ).execute()

    assert memory.entries == {"a": _marked("a", OfferMark.APPLIED)}
    assert calls.index("memory remember a") < calls.index("score b")
    assert calls.index("memory forget z") < calls.index("score b")


def test_passes_at_most_three_similar() -> None:
    # Escenario 5
    calls: list[str] = []
    scorer = FakeScorer(calls)
    similar = (_sim("a"), _sim("x1"), _sim("x2"), _sim("x3"), _sim("x4"))
    memory = FakeOfferMemory(calls, similar=similar)

    result = _use_case(calls, _offer("a"), scorer=scorer, memory=memory).execute()

    # La propia oferta («a») no cuenta como parecida.
    assert scorer.similar_requests == [(_sim("x1"), _sim("x2"), _sim("x3"))]
    assert memory.limits == [SIMILAR_OFFERS_LIMIT]
    assert result.memory_available is True


def test_new_similar_offer_rescores() -> None:
    # Escenario 7 y escenario 8 con la misma memoria
    calls: list[str] = []
    store = FakeStore()
    first = FakeScorer(calls)
    _use_case(
        [], _offer("a"), scorer=first, store=store, today=lambda: BEFORE
    ).execute()
    assert _requested(first) == ["a"]

    changed = FakeScorer(calls)
    memory = FakeOfferMemory(calls, similar=(_sim("x"),))
    _use_case(calls, _offer("a"), scorer=changed, store=store, memory=memory).execute()
    assert _requested(changed) == ["a"]
    assert changed.similar_requests == [(_sim("x"),)]

    unchanged = FakeScorer(calls)
    _use_case(
        calls, _offer("a"), scorer=unchanged, store=store, memory=memory
    ).execute()
    assert _requested(unchanged) == []


def test_scores_without_memory_when_unreachable() -> None:
    # Escenario 9
    calls: list[str] = []
    scorer = FakeScorer(calls)
    memory = FakeOfferMemory(calls, error=_error("memory.unreachable"))
    store = FakeStore()

    result = _use_case(
        calls, _offer("a"), scorer=scorer, store=store, memory=memory
    ).execute()

    assert result.memory_available is False
    assert _ids(result.best) == ["a"]
    assert scorer.similar_requests == [()]
    assert memory.searched == []
    assert store.by_id()["a"].status is OfferStatus.SCORED


def test_memory_failure_midway_continues_without_memory() -> None:
    # CB-01
    calls: list[str] = []
    scorer = FakeScorer(calls)
    memory = FakeOfferMemory(
        calls,
        similar=(_sim("x"),),
        similar_errors={"b": _error("memory.unreachable")},
    )

    result = _use_case(
        calls, _offer("a"), _offer("b"), _offer("c"), scorer=scorer, memory=memory
    ).execute()

    assert memory.searched == ["a", "b"]
    assert scorer.similar_requests == [(_sim("x"),), (), ()]
    assert result.memory_available is False
    assert sorted(_ids(result.best)) == ["a", "b", "c"]


def test_other_memory_error_is_raised() -> None:
    # CB-07: solo la memoria que no responde se tolera; el resto sube sin guardar.
    error = _error("store.malformed")
    store = FakeStore()
    memory = FakeOfferMemory(similar_errors={"a": error})

    with pytest.raises(DomainError) as raised:
        _use_case([], _offer("a"), store=store, memory=memory).execute()

    assert raised.value is error
    assert store.saves == []
