"""Caso de uso ReadLinkedInOffers con criterios, portal y registro en memoria."""

from collections.abc import Callable, Sequence
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta

import pytest

from job_helper.application import (
    ActivityLog,
    CriteriaSource,
    DomainError,
    LinkedInReading,
    OfferBoard,
    OfferStore,
    ReadLinkedInOffers,
)
from job_helper.domain import (
    ActivityEntry,
    ActivityEvent,
    Criteria,
    Exclusions,
    Limits,
    Modality,
    ModelGuidance,
    Offer,
    OfferCard,
    OfferIdentity,
    OfferMark,
    OfferStatus,
    Preferences,
    Rubric,
    SalaryPreference,
    ScoringRules,
    Search,
    SearchQuery,
    TrackedOffer,
    domain_error,
)

NOW = datetime(2026, 3, 10, 12, 30, 5)
YESTERDAY = NOW - timedelta(days=1)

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


A, B, C, D, E = (_url(name) for name in "abcde")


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


def _criteria(*, roles: tuple[str, ...] = ("rol",), **limits: int) -> Criteria:
    search = replace(CRITERIA.searches[0], roles=roles)
    return replace(
        CRITERIA, searches=(search,), limits=replace(CRITERIA.limits, **limits)
    )


def _opened(url: str, at: datetime = NOW) -> ActivityEntry:
    return ActivityEntry(at=at, event=ActivityEvent.OFFER_OPENED, url=url)


class FakeCriteriaSource(CriteriaSource):
    def __init__(self, criteria: Criteria, error: DomainError | None = None) -> None:
        self._criteria = criteria
        self._error = error

    def load_criteria(self) -> Criteria:
        if self._error:
            raise self._error
        return self._criteria


class FakeOfferStore(OfferStore):
    def __init__(
        self,
        offers: tuple[TrackedOffer, ...] = (),
        error: DomainError | None = None,
    ) -> None:
        self._offers = offers
        self._error = error

    def load_tracked_offers(self) -> tuple[TrackedOffer, ...]:
        if self._error:
            raise self._error
        return self._offers

    def save_tracked_offers(self, offers: Sequence[TrackedOffer]) -> None:
        raise AssertionError("ReadLinkedInOffers no guarda ofertas")

    def save_offer_mark(self, key: int, mark: OfferMark | None) -> None:
        raise AssertionError("ReadLinkedInOffers no guarda marcas")


class FakeActivityLog(ActivityLog):
    def __init__(
        self,
        entries: tuple[ActivityEntry, ...] = (),
        error: DomainError | None = None,
    ) -> None:
        self.entries = list(entries)
        self.loads = 0
        self._previous = len(entries)
        self._error = error

    def load_entries(self) -> tuple[ActivityEntry, ...]:
        self.loads += 1
        if self._error:
            raise self._error
        return tuple(self.entries)

    def append_entry(self, entry: ActivityEntry) -> None:
        self.entries.append(entry)

    def lines(self) -> list[str]:
        """Los eventos añadidos, sin la hora."""
        return [
            " ".join(filter(None, (entry.event, entry.url, entry.reason)))
            for entry in self.entries[self._previous :]
        ]


class FakeOfferBoard(OfferBoard):
    """Portal guionizado.

    `results` son las URL de cada búsqueda por su rol; `failures`, lo que se lanza
    en la llamada de ese número, contando desde 1.
    """

    def __init__(
        self,
        results: dict[str, tuple[str | OfferCard, ...]] | None = None,
        failures: dict[int, BaseException] | None = None,
        on_call: Callable[[], None] = lambda: None,
    ) -> None:
        self.calls: list[str] = []
        self.queries: list[SearchQuery] = []
        self._results = results or {}
        self._failures = failures or {}
        self._on_call = on_call

    def search(self, query: SearchQuery) -> tuple[OfferCard, ...]:
        self.queries.append(query)
        self._call(f"search {query.role}")
        return tuple(
            item if isinstance(item, OfferCard) else _card(item)
            for item in self._results.get(query.role, ())
        )

    def open_offer(self, url: str) -> Offer:
        self._call(f"open {url}")
        return _offer(url)

    def _call(self, call: str) -> None:
        self.calls.append(call)
        self._on_call()
        if len(self.calls) in self._failures:
            raise self._failures[len(self.calls)]


def _use_case(
    board: FakeOfferBoard,
    log: FakeActivityLog,
    criteria: Criteria = CRITERIA,
    store: FakeOfferStore | None = None,
) -> ReadLinkedInOffers:
    return ReadLinkedInOffers(
        criteria=FakeCriteriaSource(criteria),
        board=board,
        offers=store or FakeOfferStore(),
        activity_log=log,
        now=lambda: NOW,
    )


def _reading(
    *urls: str, searches: int, offers_opened: int, stop: str | None = None
) -> LinkedInReading:
    return LinkedInReading(
        offers=tuple(_offer(url) for url in urls),
        searches=searches,
        offers_opened=offers_opened,
        stop=stop,
    )


def test_searches_each_query_in_order_and_opens_its_results() -> None:
    # RF-02
    criteria = replace(
        CRITERIA,
        searches=(
            Search(
                roles=("uno", "dos"),
                locations=("aquí", "allí"),
                modality=Modality.REMOTE,
                posted_within="r86400",
            ),
            replace(CRITERIA.searches[0], roles=("tres",)),
        ),
    )
    board = FakeOfferBoard({"uno": (B, A), "tres": (C,)})
    log = FakeActivityLog()

    result = _use_case(board, log, criteria).execute()

    assert tuple(board.queries) == criteria.search_queries()
    assert board.calls == [
        "search uno",
        f"open {B}",
        f"open {A}",
        # La segunda búsqueda de «uno» repite resultados: no se abren otra vez.
        "search uno",
        "search dos",
        "search dos",
        "search tres",
        f"open {C}",
    ]
    assert result == _reading(B, A, C, searches=5, offers_opened=3)
    assert log.lines() == [
        "start",
        "search",
        f"offer_opened {B}",
        f"offer_opened {A}",
        "search",
        "search",
        "search",
        "search",
        f"offer_opened {C}",
        "end",
    ]


def test_each_event_is_recorded_before_its_attempt() -> None:
    # RF-07: se escribe cuando ocurre, no al final.
    log = FakeActivityLog()
    seen: list[list[str]] = []
    board = FakeOfferBoard({"rol": (A,)}, on_call=lambda: seen.append(log.lines()))

    _use_case(board, log).execute()

    assert seen == [
        ["start", "search"],
        ["start", "search", f"offer_opened {A}"],
    ]


def test_each_entry_takes_the_time_of_the_clock() -> None:
    log = FakeActivityLog()
    ticks = (NOW + timedelta(seconds=tick) for tick in range(100))
    use_case = ReadLinkedInOffers(
        criteria=FakeCriteriaSource(CRITERIA),
        board=FakeOfferBoard({"rol": (A,)}),
        offers=FakeOfferStore(),
        activity_log=log,
        now=lambda: next(ticks),
    )

    use_case.execute()

    times = [entry.at for entry in log.entries]
    assert len(times) == 4
    assert times == sorted(set(times))


def test_result_is_immutable() -> None:
    result = _use_case(FakeOfferBoard(), FakeActivityLog()).execute()

    with pytest.raises(FrozenInstanceError):
        result.stop = "captcha"


def test_stops_at_run_offer_limit() -> None:
    # Escenario 1
    board = FakeOfferBoard({"rol": (A, B, C, D, E)})
    log = FakeActivityLog()

    result = _use_case(board, log, _criteria(max_offers_opened=2)).execute()

    assert board.calls == ["search rol", f"open {A}", f"open {B}"]
    assert result == _reading(
        A, B, searches=1, offers_opened=2, stop="max_offers_opened"
    )
    assert type(result.stop) is str
    assert log.lines() == [
        "start",
        "search",
        f"offer_opened {A}",
        f"offer_opened {B}",
        "stop max_offers_opened",
        "end",
    ]


def test_run_offer_limit_does_not_prevent_the_next_search() -> None:
    # RF-05: el tope solo para cuando impide el siguiente intento.
    board = FakeOfferBoard({"uno": (A,), "dos": (B,), "tres": (C,)})
    criteria = _criteria(roles=("uno", "dos", "tres"), max_offers_opened=1)

    result = _use_case(board, FakeActivityLog(), criteria).execute()

    assert board.calls == ["search uno", f"open {A}", "search dos"]
    assert result == _reading(A, searches=2, offers_opened=1, stop="max_offers_opened")


def test_daily_limit_reached_before_start() -> None:
    # Escenario 3
    board = FakeOfferBoard({"rol": (C,)})
    log = FakeActivityLog((_opened(A), _opened(B)))

    result = _use_case(board, log, _criteria(max_offers_opened_per_day=2)).execute()

    assert board.calls == []
    assert result == _reading(
        searches=0, offers_opened=0, stop="max_offers_opened_per_day"
    )
    assert log.lines() == ["start", "stop max_offers_opened_per_day", "end"]


def test_stops_at_daily_limit_mid_run() -> None:
    # Escenario 4
    board = FakeOfferBoard({"rol": (B, C, D)})
    log = FakeActivityLog((_opened(A),))
    criteria = _criteria(max_offers_opened=10, max_offers_opened_per_day=3)

    result = _use_case(board, log, criteria).execute()

    assert board.calls == ["search rol", f"open {B}", f"open {C}"]
    assert result == _reading(
        B, C, searches=1, offers_opened=2, stop="max_offers_opened_per_day"
    )
    assert log.lines()[-2:] == ["stop max_offers_opened_per_day", "end"]


def test_daily_limit_prevents_the_next_search() -> None:
    # RF-04
    board = FakeOfferBoard({"uno": (A,), "dos": (B,)})
    criteria = _criteria(roles=("uno", "dos"), max_offers_opened_per_day=1)

    result = _use_case(board, FakeActivityLog(), criteria).execute()

    assert board.calls == ["search uno", f"open {A}"]
    assert result == _reading(
        A, searches=1, offers_opened=1, stop="max_offers_opened_per_day"
    )


def test_daily_limit_wins_over_run_limit() -> None:
    # RF-05
    board = FakeOfferBoard({"rol": (A, B)})
    criteria = _criteria(max_offers_opened=1, max_offers_opened_per_day=1)

    result = _use_case(board, FakeActivityLog(), criteria).execute()

    assert result.stop == "max_offers_opened_per_day"


def test_previous_days_do_not_count() -> None:
    # Escenario 5
    board = FakeOfferBoard({"rol": (A, B)})
    log = FakeActivityLog(tuple(_opened(url, YESTERDAY) for url in (A, B, C)))

    result = _use_case(board, log, _criteria(max_offers_opened_per_day=2)).execute()

    # Una URL abierta ayer se puede abrir hoy.
    assert board.calls == ["search rol", f"open {A}", f"open {B}"]
    assert result == _reading(A, B, searches=1, offers_opened=2)


def test_failed_attempt_is_logged_and_counts() -> None:
    # Escenario 6
    error = RuntimeError("fallo")
    log = FakeActivityLog()
    criteria = _criteria(max_offers_opened_per_day=1)
    failing = FakeOfferBoard({"rol": (A,)}, failures={2: error})

    with pytest.raises(RuntimeError) as raised:
        _use_case(failing, log, criteria).execute()

    assert raised.value is error
    assert f"offer_opened {A}" in log.lines()

    board = FakeOfferBoard({"rol": (A,)})
    result = _use_case(board, log, criteria).execute()

    assert board.calls == []
    assert result.stop == "max_offers_opened_per_day"


def test_captcha_stops_at_once() -> None:
    # Escenario 7 y CB-04
    board = FakeOfferBoard(
        {"uno": (A, B, C, D), "dos": (E,)},
        failures={4: domain_error("linkedin", "captcha")},
    )
    log = FakeActivityLog()

    result = _use_case(board, log, _criteria(roles=("uno", "dos"))).execute()

    assert board.calls == ["search uno", f"open {A}", f"open {B}", f"open {C}"]
    # La tercera no está en lo leído, pero su intento cuenta.
    assert result == _reading(A, B, searches=1, offers_opened=3, stop="captcha")
    assert log.lines() == [
        "start",
        "search",
        f"offer_opened {A}",
        f"offer_opened {B}",
        f"offer_opened {C}",
        "stop captcha",
        "end",
    ]


def test_verification_stops_at_once() -> None:
    # Escenario 8
    board = FakeOfferBoard(
        {"uno": (A,), "tres": (B,)},
        failures={3: domain_error("linkedin", "verification")},
    )
    log = FakeActivityLog()
    criteria = _criteria(roles=("uno", "dos", "tres"))

    result = _use_case(board, log, criteria).execute()

    assert board.calls == ["search uno", f"open {A}", "search dos"]
    assert result == _reading(A, searches=2, offers_opened=1, stop="verification")
    assert log.lines()[-3:] == ["search", "stop verification", "end"]


@pytest.mark.parametrize("failing_call", [1, 2], ids=["search", "open"])
def test_manual_interruption_is_logged(failing_call: int) -> None:
    # Escenario 9
    interruption = KeyboardInterrupt()
    board = FakeOfferBoard({"rol": (A, B)}, failures={failing_call: interruption})
    log = FakeActivityLog()

    with pytest.raises(KeyboardInterrupt) as raised:
        _use_case(board, log).execute()

    assert raised.value is interruption
    assert len(board.calls) == failing_call
    assert log.lines()[-2:] == ["stop interrupted", "end"]


def test_malformed_log_stops_before_start() -> None:
    # Escenario 12 y CB-05
    error = domain_error("activity", "malformed", source="registro", field="1")
    log = FakeActivityLog(error=error)
    board = FakeOfferBoard({"rol": (A,)})

    with pytest.raises(DomainError) as raised:
        _use_case(board, log).execute()

    assert raised.value is error
    assert board.calls == []
    assert log.lines() == []


def test_url_opened_in_the_run_is_not_opened_again() -> None:
    # CB-01
    variant = f"{A}/"
    board = FakeOfferBoard({"uno": (A, A), "dos": (A, variant)})
    log = FakeActivityLog()
    criteria = _criteria(roles=("uno", "dos"), max_offers_opened=2)

    result = _use_case(board, log, criteria).execute()

    assert board.calls == [
        "search uno",
        f"open {A}",
        "search dos",
        f"open {variant}",
    ]
    assert result == _reading(A, variant, searches=2, offers_opened=2)
    assert log.lines().count(f"offer_opened {A}") == 1


def test_search_without_results_counts_and_reading_goes_on() -> None:
    # CB-02
    board = FakeOfferBoard({"dos": (A,)})
    log = FakeActivityLog()

    result = _use_case(board, log, _criteria(roles=("uno", "dos"))).execute()

    assert board.calls == ["search uno", "search dos", f"open {A}"]
    assert result == _reading(A, searches=2, offers_opened=1)


@pytest.mark.parametrize(
    "limits",
    [
        {"max_searches": 1},
        {"max_offers_opened": 2},
        {"max_offers_opened_per_day": 2},
    ],
)
def test_ending_exactly_at_a_limit_is_not_a_stop(limits: dict[str, int]) -> None:
    # CB-03: la URL repetida no es un intento pendiente.
    board = FakeOfferBoard({"rol": (A, B, A)})
    log = FakeActivityLog()

    result = _use_case(board, log, _criteria(**limits)).execute()

    assert result == _reading(A, B, searches=1, offers_opened=2)
    assert log.lines() == [
        "start",
        "search",
        f"offer_opened {A}",
        f"offer_opened {B}",
        "end",
    ]


def test_criteria_error_leaves_the_log_untouched() -> None:
    # CB-05
    error = domain_error("criteria", "missing", source="criterios", field="limits")
    log = FakeActivityLog()
    board = FakeOfferBoard()
    use_case = ReadLinkedInOffers(
        criteria=FakeCriteriaSource(CRITERIA, error),
        board=board,
        offers=FakeOfferStore(),
        activity_log=log,
        now=lambda: NOW,
    )

    with pytest.raises(DomainError) as raised:
        use_case.execute()

    assert raised.value is error
    assert (log.loads, log.lines(), board.calls) == (0, [], [])


@pytest.mark.parametrize("url", [f"{A} otra", f"{A}\n"])
def test_url_that_does_not_fit_in_a_line_is_an_error(url: str) -> None:
    # CB-06
    board = FakeOfferBoard({"rol": (url, B)})
    log = FakeActivityLog()

    with pytest.raises(DomainError) as raised:
        _use_case(board, log).execute()

    assert (raised.value.code, raised.value.field) == ("activity.invalid", "url")
    assert board.calls == ["search rol"]
    assert log.lines() == ["start", "search", "stop error", "end"]


@pytest.mark.parametrize("failing_call", [1, 2], ids=["search", "open"])
@pytest.mark.parametrize(
    "error",
    [RuntimeError("fallo"), domain_error("linkedin", "session", source="linkedin.com")],
    ids=["other", "domain"],
)
def test_other_board_error_is_logged_and_raised(
    error: Exception, failing_call: int
) -> None:
    # RF-09 y CB-07
    board = FakeOfferBoard({"rol": (A, B)}, failures={failing_call: error})
    log = FakeActivityLog()

    with pytest.raises(type(error)) as raised:
        _use_case(board, log).execute()

    assert raised.value is error
    assert len(board.calls) == failing_call
    assert log.lines()[-2:] == ["stop error", "end"]


@pytest.mark.parametrize(
    ("limits", "stop"),
    [
        (
            {"max_offers_opened": 1, "max_offers_opened_per_day": 5},
            "max_offers_opened",
        ),
        (
            {"max_offers_opened": 5, "max_offers_opened_per_day": 1},
            "max_offers_opened_per_day",
        ),
    ],
)
def test_run_and_daily_limits_are_independent(
    limits: dict[str, int], stop: str
) -> None:
    # CB-10
    board = FakeOfferBoard({"rol": (A, B)})

    result = _use_case(board, FakeActivityLog(), _criteria(**limits)).execute()

    assert result == _reading(A, searches=1, offers_opened=1, stop=stop)


def _titled(url: str, title: str, *, location: str | None = None) -> OfferCard:
    return OfferCard(
        offer_id=url,
        url=url,
        title=title,
        company="Empresa",
        location=location,
    )


def _with_title_words(criteria: Criteria, *words: str) -> Criteria:
    return replace(criteria, exclusions=replace(criteria.exclusions, title_words=words))


def _tracked(identity: OfferIdentity) -> TrackedOffer:
    return TrackedOffer(
        key=1,
        identity=identity,
        status=OfferStatus.SEEN,
        mark=None,
        first_seen=NOW.date(),
        last_seen=NOW.date(),
        score=None,
    )


def test_card_with_excluded_title_word_is_not_opened() -> None:
    # Escenario 11
    board = FakeOfferBoard({"rol": (_titled(A, "senior developer"),)})
    log = FakeActivityLog()
    criteria = _with_title_words(_criteria(), "Senior")

    result = _use_case(board, log, criteria).execute()

    assert board.calls == ["search rol"]
    assert result == _reading(searches=1, offers_opened=0)
    assert log.lines() == ["start", "search", "end"]


def test_saved_offer_card_is_not_opened() -> None:
    # Escenario 12
    saved = _tracked(
        OfferIdentity(
            offer_id=A,
            url="https://example.com/jobs/otra",
            title="Otro puesto",
            company="Otra empresa",
            location=None,
        )
    )
    board = FakeOfferBoard({"rol": (A,)})
    log = FakeActivityLog()
    criteria = _criteria(max_offers_opened_per_day=1)

    result = _use_case(board, log, criteria, FakeOfferStore((saved,))).execute()

    assert board.calls == ["search rol"]
    assert result == _reading(searches=1, offers_opened=0)
    assert "offer_opened" not in " ".join(log.lines())


def test_discarded_cards_do_not_spend_max_offers_opened() -> None:
    # Escenario 13
    board = FakeOfferBoard({"rol": (_titled(A, "Senior dev"), B, C)})
    log = FakeActivityLog()
    criteria = _with_title_words(_criteria(max_offers_opened=1), "Senior")

    result = _use_case(board, log, criteria).execute()

    assert board.calls == ["search rol", f"open {B}"]
    assert result == _reading(B, searches=1, offers_opened=1, stop="max_offers_opened")
    assert log.lines() == [
        "start",
        "search",
        f"offer_opened {B}",
        "stop max_offers_opened",
        "end",
    ]


def test_discarded_card_after_the_cap_does_not_stop_reading() -> None:
    # Escenario 14: la parada llega en la tarjeta que habría que abrir, C.
    board = FakeOfferBoard({"rol": (B, _titled(A, "Senior dev"), C)})
    log = FakeActivityLog()
    criteria = _with_title_words(_criteria(max_offers_opened=1), "Senior")

    result = _use_case(board, log, criteria).execute()

    assert board.calls == ["search rol", f"open {B}"]
    assert result == _reading(B, searches=1, offers_opened=1, stop="max_offers_opened")
    assert log.lines().count(f"offer_opened {A}") == 0


def test_same_url_is_opened_once() -> None:
    # Escenario 15
    board = FakeOfferBoard({"rol": (A, A)})
    log = FakeActivityLog()

    result = _use_case(board, log).execute()

    assert board.calls == ["search rol", f"open {A}"]
    assert result == _reading(A, searches=1, offers_opened=1)
    assert log.lines().count(f"offer_opened {A}") == 1


def test_captcha_in_search_stops_reading_without_retry() -> None:
    # Escenario 16
    board = FakeOfferBoard(
        {"uno": (A,), "dos": (B,)},
        failures={3: domain_error("linkedin", "captcha", source="linkedin.com")},
    )
    log = FakeActivityLog()

    result = _use_case(board, log, _criteria(roles=("uno", "dos"))).execute()

    assert board.calls == ["search uno", f"open {A}", "search dos"]
    assert result == _reading(A, searches=2, offers_opened=1, stop="captcha")
    assert log.lines() == [
        "start",
        "search",
        f"offer_opened {A}",
        "search",
        "stop captcha",
        "end",
    ]


def test_unreadable_store_fails_before_logging() -> None:
    # Escenario 17
    error = domain_error("store", "malformed", source="almacén", field="1")
    board = FakeOfferBoard({"rol": (A,)})
    log = FakeActivityLog()

    with pytest.raises(DomainError) as raised:
        _use_case(board, log, store=FakeOfferStore(error=error)).execute()

    assert raised.value is error
    assert board.calls == []
    assert log.entries == []


def test_session_error_is_logged_and_raised_not_as_a_stop() -> None:
    # CB-05
    error = domain_error("linkedin", "session", source="linkedin.com")
    board = FakeOfferBoard({"rol": (A,)}, failures={1: error})
    log = FakeActivityLog()

    with pytest.raises(DomainError) as raised:
        _use_case(board, log).execute()

    assert raised.value is error
    assert board.calls == ["search rol"]
    assert log.lines() == ["start", "search", "stop error", "end"]


def test_title_word_inside_another_word_is_opened() -> None:
    # CB-02
    board = FakeOfferBoard({"rol": (_titled(A, "Seniority manager"),)})
    criteria = _with_title_words(_criteria(), "Senior")

    result = _use_case(board, FakeActivityLog(), criteria).execute()

    assert result == _reading(A, searches=1, offers_opened=1)


def test_empty_title_words_discard_nothing() -> None:
    # CB-03
    board = FakeOfferBoard({"rol": (_titled(A, "Senior"),)})

    result = _use_case(board, FakeActivityLog(), _criteria()).execute()

    assert result == _reading(A, searches=1, offers_opened=1)


def test_card_without_location_is_opened_when_only_title_and_company_match() -> None:
    # CB-04
    saved = _tracked(
        OfferIdentity(
            offer_id="otra",
            url="https://example.com/jobs/otra",
            title="Puesto",
            company="Empresa",
            location=None,
        )
    )
    board = FakeOfferBoard({"rol": (_titled(A, "Puesto"),)})

    result = _use_case(
        board, FakeActivityLog(), store=FakeOfferStore((saved,))
    ).execute()

    assert result == _reading(A, searches=1, offers_opened=1)


def _invalid() -> DomainError:
    return domain_error("offer", "invalid", field="title")


def test_invalid_offer_is_skipped_and_reading_goes_on() -> None:
    # Escenario 4
    board = FakeOfferBoard({"rol": (A, B, C)}, failures={3: _invalid()})
    log = FakeActivityLog()

    result = _use_case(board, log).execute()

    assert board.calls == ["search rol", f"open {A}", f"open {B}", f"open {C}"]
    assert result == _reading(A, C, searches=1, offers_opened=3)
    assert result.stop is None


def test_skipped_offer_leaves_a_warning_right_after_its_attempt() -> None:
    # Escenario 5
    board = FakeOfferBoard({"rol": (A, B, C)}, failures={3: _invalid()})
    log = FakeActivityLog()

    _use_case(board, log).execute()

    assert log.lines() == [
        "start",
        "search",
        f"offer_opened {A}",
        f"offer_opened {B}",
        f"offer_skipped {B}",
        f"offer_opened {C}",
        "end",
    ]


def test_each_invalid_offer_leaves_its_own_warning() -> None:
    # Escenario 6
    board = FakeOfferBoard(
        {"rol": (A, B, C, D)},
        failures={2: _invalid(), 4: _invalid()},
    )
    log = FakeActivityLog()

    result = _use_case(board, log).execute()

    assert board.calls == [
        "search rol",
        f"open {A}",
        f"open {B}",
        f"open {C}",
        f"open {D}",
    ]
    assert result == _reading(B, D, searches=1, offers_opened=4)
    assert [line for line in log.lines() if line.startswith("offer_skipped")] == [
        f"offer_skipped {A}",
        f"offer_skipped {C}",
    ]


@pytest.mark.parametrize(
    ("limits", "stop"),
    [
        ({"max_offers_opened": 2}, "max_offers_opened"),
        ({"max_offers_opened_per_day": 2}, "max_offers_opened_per_day"),
    ],
)
def test_skipped_offer_counts_against_the_limits(
    limits: dict[str, int], stop: str
) -> None:
    # Escenario 7 y RF-05
    board = FakeOfferBoard({"rol": (A, B, C, D)}, failures={2: _invalid()})
    log = FakeActivityLog()

    result = _use_case(board, log, _criteria(**limits)).execute()

    assert board.calls == ["search rol", f"open {A}", f"open {B}"]
    assert result == _reading(B, searches=1, offers_opened=2, stop=stop)
    assert log.lines()[-3:] == [f"offer_opened {B}", f"stop {stop}", "end"]


@pytest.mark.parametrize(
    "error",
    [RuntimeError("fallo"), domain_error("linkedin", "session", source="linkedin.com")],
    ids=["other", "session"],
)
def test_other_open_errors_are_not_skipped(error: Exception) -> None:
    # Escenario 8
    board = FakeOfferBoard({"rol": (A, B)}, failures={2: error})
    log = FakeActivityLog()

    with pytest.raises(type(error)) as raised:
        _use_case(board, log).execute()

    assert raised.value is error
    assert log.lines() == ["start", "search", f"offer_opened {A}", "stop error", "end"]


def test_invalid_offer_from_search_is_not_skipped() -> None:
    # RF-06: solo `open_offer` salta.
    error = _invalid()
    board = FakeOfferBoard({"rol": (A,)}, failures={1: error})
    log = FakeActivityLog()

    with pytest.raises(DomainError) as raised:
        _use_case(board, log).execute()

    assert raised.value is error
    assert board.calls == ["search rol"]
    assert log.lines() == ["start", "search", "stop error", "end"]


@pytest.mark.parametrize("code", ["captcha", "verification"])
def test_board_warning_after_a_skipped_offer_keeps_what_was_read(code: str) -> None:
    # Escenario 9
    board = FakeOfferBoard(
        {"rol": (A, B, C)},
        failures={2: _invalid(), 4: domain_error("linkedin", code)},
    )
    log = FakeActivityLog()

    result = _use_case(board, log).execute()

    assert board.calls == ["search rol", f"open {A}", f"open {B}", f"open {C}"]
    assert result == _reading(B, searches=1, offers_opened=3, stop=code)
    assert log.lines() == [
        "start",
        "search",
        f"offer_opened {A}",
        f"offer_skipped {A}",
        f"offer_opened {B}",
        f"offer_opened {C}",
        f"stop {code}",
        "end",
    ]


def test_skipped_url_is_not_opened_again_in_the_run() -> None:
    # CB-04
    board = FakeOfferBoard({"uno": (B,), "dos": (B,)}, failures={2: _invalid()})
    log = FakeActivityLog()

    result = _use_case(board, log, _criteria(roles=("uno", "dos"))).execute()

    assert board.calls == ["search uno", f"open {B}", "search dos"]
    assert result == _reading(searches=2, offers_opened=1)
    assert log.lines().count(f"offer_opened {B}") == 1
