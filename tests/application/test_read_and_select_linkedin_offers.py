"""Caso de uso ReadAndSelectLinkedInOffers con sesión, portal, registro y puntuador en memoria."""

from collections.abc import Sequence
from datetime import date, datetime

import pytest

from job_helper.application import (
    ActivityLog,
    CriteriaSource,
    DomainError,
    LinkedInSelection,
    LinkedInSession,
    OfferBoard,
    OfferMemory,
    OfferScorer,
    OfferStore,
    ProfileSource,
    ReadAndSelectLinkedInOffers,
    ReadLinkedInOffers,
    SelectAndScoreOffers,
    SelectedAndScoredOffers,
)
from job_helper.domain import (
    ActivityEntry,
    AspectScore,
    Criteria,
    Exclusions,
    Limits,
    MarkedOffer,
    Modality,
    ModelGuidance,
    Offer,
    OfferCard,
    OfferMark,
    Preferences,
    Profile,
    Rubric,
    RubricAspect,
    SalaryPreference,
    ScoringRules,
    Search,
    SearchQuery,
    SimilarOffer,
    StopReason,
    TrackedOffer,
    domain_error,
)

NOW = datetime(2026, 3, 10, 12, 30, 5)
TODAY = date(2026, 3, 10)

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
        max_searches=10,
        max_offers_opened=10,
        max_offers_opened_per_day=100,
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
        title_words=(),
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


def _url(name: str) -> str:
    return f"https://example.com/jobs/{name}"


A, B = _url("a"), _url("b")


def _offer(url: str) -> Offer:
    return Offer(
        offer_id=url,
        url=url,
        title="Puesto",
        company="Empresa",
        description="Descripción",
    )


def _card(url: str) -> OfferCard:
    return OfferCard(offer_id=url, url=url, title="Puesto", company="Empresa")


class RecordingSession(LinkedInSession):
    """Sesión que anota cada comprobación en el registro compartido."""

    def __init__(self, calls: list[str], error: DomainError | None = None) -> None:
        self._calls = calls
        self._error = error

    def log_in(self) -> None:
        raise AssertionError("el caso de uso no inicia sesión")

    def check(self) -> None:
        self._calls.append("check")
        if self._error:
            raise self._error


class FakeOfferBoard(OfferBoard):
    """Portal guionizado: tarjetas por rol y fallos por número de llamada."""

    def __init__(
        self,
        cards: tuple[OfferCard, ...] = (),
        failures: dict[int, DomainError] | None = None,
        events: list[str] | None = None,
    ) -> None:
        self._cards = cards
        self._failures = failures or {}
        self._events = events
        self.calls: list[str] = []

    def search(self, query: SearchQuery) -> tuple[OfferCard, ...]:
        self._call(f"search {query.role}")
        return self._cards

    def open_offer(self, url: str) -> Offer:
        self._call(f"open {url}")
        return _offer(url)

    def _call(self, call: str) -> None:
        self.calls.append(call)
        if self._events is not None:
            self._events.append(call)
        if len(self.calls) in self._failures:
            raise self._failures[len(self.calls)]


class FakeActivityLog(ActivityLog):
    def __init__(self) -> None:
        self.entries: list[ActivityEntry] = []

    def load_entries(self) -> tuple[ActivityEntry, ...]:
        return tuple(self.entries)

    def append_entry(self, entry: ActivityEntry) -> None:
        self.entries.append(entry)


class FakeCriteriaSource(CriteriaSource):
    def load_criteria(self) -> Criteria:
        return CRITERIA


class FakeProfileSource(ProfileSource):
    """Origen de perfil en memoria; con `error`, la carga falla."""

    def __init__(self, error: DomainError | None = None) -> None:
        self._error = error

    def load_profile(self) -> Profile:
        if self._error:
            raise self._error
        return PROFILE


class FakeOfferStore(OfferStore):
    """Almacén en memoria que anota cada escritura."""

    def __init__(self) -> None:
        self.saved: list[Sequence[TrackedOffer]] = []

    def load_tracked_offers(self) -> tuple[TrackedOffer, ...]:
        return ()

    def save_tracked_offers(self, offers: Sequence[TrackedOffer]) -> None:
        self.saved.append(tuple(offers))

    def save_offer_mark(self, key: int, mark: OfferMark | None) -> None:
        raise AssertionError("la selección no cambia marcas")


class FakeOfferMemory(OfferMemory):
    """Memoria vacía: no recuerda nada y no encuentra parecidas."""

    def remembered_marks(self) -> dict[str, OfferMark]:
        return {}

    def remember(self, offer: MarkedOffer) -> None:
        pass

    def forget(self, offer_id: str) -> None:
        pass

    def find_similar(self, offer: Offer, *, limit: int) -> tuple[SimilarOffer, ...]:
        return ()


class FixedScorer(OfferScorer):
    """Puntúa todas las ofertas igual y anota en qué orden llegan."""

    model = "modelo-de-prueba"

    def __init__(self) -> None:
        self.scored: list[str] = []

    def score_aspects(
        self,
        *,
        offer: Offer,
        profile: Profile,
        criteria: Criteria,
        similar: Sequence[SimilarOffer] = (),
    ) -> tuple[AspectScore, ...]:
        self.scored.append(offer.offer_id)
        return tuple(
            AspectScore(aspect=aspect, score=90, reason="motivo")
            for aspect in RubricAspect
        )


def _use_case(
    *,
    session_calls: list[str],
    board: FakeOfferBoard,
    log: FakeActivityLog,
    scorer: FixedScorer,
    store: FakeOfferStore,
    session_error: DomainError | None = None,
    profile_error: DomainError | None = None,
) -> ReadAndSelectLinkedInOffers:
    read = ReadLinkedInOffers(
        criteria=FakeCriteriaSource(),
        board=board,
        offers=store,
        activity_log=log,
        now=lambda: NOW,
    )

    def select(offers) -> SelectAndScoreOffers:
        return SelectAndScoreOffers(
            profiles=FakeProfileSource(),
            criteria=FakeCriteriaSource(),
            offers=offers,
            scorer=scorer,
            store=store,
            memory=FakeOfferMemory(),
            today=lambda: TODAY,
        )

    return ReadAndSelectLinkedInOffers(
        profiles=FakeProfileSource(profile_error),
        session=RecordingSession(session_calls, session_error),
        read_offers=read,
        select_offers=select,
    )


def test_checks_session_then_reads_and_selects() -> None:
    # Escenario 1
    events: list[str] = []
    board = FakeOfferBoard(cards=(_card(A), _card(B)), events=events)
    log = FakeActivityLog()
    scorer = FixedScorer()
    store = FakeOfferStore()

    result = _use_case(
        session_calls=events,
        board=board,
        log=log,
        scorer=scorer,
        store=store,
    ).execute()

    # La sesión se comprueba una vez, antes de la primera búsqueda.
    assert events == [
        "check",
        "search rol",
        f"open {A}",
        f"open {B}",
    ]
    # Las ofertas llegan a la selección en el orden de la lectura.
    assert scorer.scored == [A, B]
    assert isinstance(result, LinkedInSelection)
    assert isinstance(result.selection, SelectedAndScoredOffers)
    assert [offer.offer_id for offer in result.selection.best] == [A, B]
    assert result.selection.left_out == ()
    assert result.selection.rejected == ()
    assert result.selection.unscored == ()
    assert result.searches == 1
    assert result.offers_opened == 2
    assert result.offers_read == 2
    assert result.stop is None


def test_without_session_reads_nothing() -> None:
    # Escenario 2
    session_calls: list[str] = []
    board = FakeOfferBoard(cards=(_card(A),), events=session_calls)
    log = FakeActivityLog()
    scorer = FixedScorer()
    store = FakeOfferStore()
    error = domain_error("linkedin", "session")

    with pytest.raises(DomainError) as caught:
        _use_case(
            session_calls=session_calls,
            board=board,
            log=log,
            scorer=scorer,
            store=store,
            session_error=error,
        ).execute()

    assert caught.value.code == "linkedin.session"
    assert board.calls == []
    assert log.entries == []
    assert store.saved == []
    assert scorer.scored == []


def test_stopped_reading_selects_what_was_read() -> None:
    # Escenario 3: el captcha llega al abrir la segunda oferta.
    session_calls: list[str] = []
    board = FakeOfferBoard(
        cards=(_card(A), _card(B)),
        failures={3: domain_error("linkedin", "captcha")},
        events=session_calls,
    )
    log = FakeActivityLog()
    scorer = FixedScorer()
    store = FakeOfferStore()

    result = _use_case(
        session_calls=session_calls,
        board=board,
        log=log,
        scorer=scorer,
        store=store,
    ).execute()

    assert scorer.scored == [A]
    assert [offer.offer_id for offer in result.selection.best] == [A]
    assert result.stop == StopReason.CAPTCHA.value
    assert result.offers_read == 1
    # El intento de abrir B cuenta: se anotó antes de la llamada que falló.
    assert result.offers_opened == 2
    assert result.searches == 1


def test_empty_reading_selects_nothing() -> None:
    # Escenario 4
    session_calls: list[str] = []
    board = FakeOfferBoard(cards=(), events=session_calls)
    log = FakeActivityLog()
    scorer = FixedScorer()
    store = FakeOfferStore()

    result = _use_case(
        session_calls=session_calls,
        board=board,
        log=log,
        scorer=scorer,
        store=store,
    ).execute()

    assert result.selection == SelectedAndScoredOffers(
        best=(),
        left_out=(),
        rejected=(),
        unscored=(),
        memory_available=True,
    )
    assert scorer.scored == []
    assert result.searches == 1
    assert result.offers_opened == 0
    assert result.offers_read == 0
    assert result.stop is None


def test_profile_error_opens_nothing() -> None:
    # Escenario 4
    calls: list[str] = []
    board = FakeOfferBoard(cards=(_card(A),), events=calls)
    log = FakeActivityLog()
    scorer = FixedScorer()
    store = FakeOfferStore()
    error = domain_error("profile", "missing")

    with pytest.raises(DomainError) as caught:
        _use_case(
            session_calls=calls,
            board=board,
            log=log,
            scorer=scorer,
            store=store,
            profile_error=error,
        ).execute()

    assert caught.value.code == "profile.missing"
    assert calls == []
    assert board.calls == []
    assert log.entries == []
    assert store.saved == []
    assert scorer.scored == []
