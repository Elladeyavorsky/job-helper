"""La raíz de composición, siempre con rutas explícitas o sin abrir nada."""

import inspect
import os
from collections.abc import Callable
from pathlib import Path
from typing import ClassVar

import httpx
import pytest

from job_helper import composition
from job_helper.application import (
    DomainError,
    LogInToLinkedIn,
    ProfileAndCriteriaCheck,
    ReadAndSelectLinkedInOffers,
    ScoredOffers,
    SelectedAndScoredOffers,
)
from job_helper.domain import AspectScore, Offer, OfferCard, RubricAspect

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PROFILE_EXAMPLE = REPOSITORY_ROOT / "profile.example.md"
CRITERIA_EXAMPLE = REPOSITORY_ROOT / "criteria.example.yaml"
OFFERS_EXAMPLE = REPOSITORY_ROOT / "offers.example.yaml"


def test_check_loads_example_templates() -> None:
    check = composition.build_check_profile_and_criteria(
        profile_path=PROFILE_EXAMPLE, criteria_path=CRITERIA_EXAMPLE
    )

    assert check.execute() == ProfileAndCriteriaCheck(
        planned_searches=3, max_searches=3
    )


@pytest.mark.parametrize(
    ("argument", "code"),
    [
        ("profile_path", "profile.not_found"),
        ("criteria_path", "criteria.not_found"),
    ],
)
def test_check_reports_missing_file(tmp_path: Path, argument: str, code: str) -> None:
    paths = {"profile_path": PROFILE_EXAMPLE, "criteria_path": CRITERIA_EXAMPLE}
    paths[argument] = tmp_path / "no-existe"
    check = composition.build_check_profile_and_criteria(**paths)

    with pytest.raises(DomainError) as caught:
        check.execute()

    assert caught.value.code == code
    assert caught.value.kind == "NOT_FOUND"
    assert str(paths[argument]) in str(caught.value)


def test_select_offers_with_example_templates(tmp_path: Path) -> None:
    # Escenario 16
    offers = tmp_path / "offers.yaml"
    criteria = tmp_path / "criteria.yaml"
    offers.write_bytes(OFFERS_EXAMPLE.read_bytes())
    criteria.write_bytes(CRITERIA_EXAMPLE.read_bytes())

    selected = composition.build_select_offers(
        offers_path=offers, criteria_path=criteria
    ).execute()

    assert [offer.offer_id for offer in selected.accepted] == [
        "ejemplo-001",
        "ejemplo-002",
    ]
    assert selected.rejected == ()


@pytest.mark.parametrize(
    ("argument", "code"),
    [
        ("offers_path", "offer.not_found"),
        ("criteria_path", "criteria.not_found"),
    ],
)
def test_select_offers_reports_missing_file(
    tmp_path: Path, argument: str, code: str
) -> None:
    paths = {"offers_path": OFFERS_EXAMPLE, "criteria_path": CRITERIA_EXAMPLE}
    paths[argument] = tmp_path / "no-existe"
    select = composition.build_select_offers(**paths)

    with pytest.raises(DomainError) as caught:
        select.execute()

    assert caught.value.code == code
    assert caught.value.source == str(paths[argument])


@pytest.mark.parametrize(
    ("environ", "model", "base_url"),
    [
        ({}, "llama3.2", "http://localhost:11434"),
        (
            {"OLLAMA_MODEL": "", "OLLAMA_BASE_URL": ""},
            "llama3.2",
            "http://localhost:11434",
        ),
        (
            {"OLLAMA_MODEL": "   ", "OLLAMA_BASE_URL": " \t\n"},
            "llama3.2",
            "http://localhost:11434",
        ),
        (
            {"OLLAMA_MODEL": "otro", "OLLAMA_BASE_URL": "http://127.0.0.1:9999"},
            "otro",
            "http://127.0.0.1:9999",
        ),
        (
            {"OLLAMA_MODEL": " otro ", "OLLAMA_BASE_URL": " http://127.0.0.1:9999\n"},
            "otro",
            "http://127.0.0.1:9999",
        ),
    ],
)
def test_read_ollama_settings(
    environ: dict[str, str], model: str, base_url: str
) -> None:
    # Escenario 16 y CB-08
    assert composition.read_ollama_settings(environ) == composition.OllamaSettings(
        model=model, base_url=base_url
    )


def test_score_offers_uses_environment_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # RF-08
    created: list[dict[str, str]] = []
    monkeypatch.setattr(
        composition, "OllamaOfferScorer", lambda **kwargs: created.append(kwargs)
    )

    composition.build_score_offers(
        profile_path=PROFILE_EXAMPLE,
        criteria_path=CRITERIA_EXAMPLE,
        offers_path=OFFERS_EXAMPLE,
        environ={"OLLAMA_MODEL": "otro", "OLLAMA_BASE_URL": "http://127.0.0.1:9999"},
    )

    assert created == [{"model": "otro", "base_url": "http://127.0.0.1:9999"}]


def test_score_offers_without_offers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Escenario 17 y CB-01
    def no_network(self: object, request: httpx.Request) -> httpx.Response:
        raise AssertionError("no debe llamar al modelo")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", no_network)
    profile = tmp_path / "profile.md"
    criteria = tmp_path / "criteria.yaml"
    offers = tmp_path / "offers.yaml"
    profile.write_bytes(PROFILE_EXAMPLE.read_bytes())
    criteria.write_bytes(CRITERIA_EXAMPLE.read_bytes())
    offers.write_text("[]\n", encoding="utf-8")

    scored = composition.build_score_offers(
        profile_path=profile,
        criteria_path=criteria,
        offers_path=offers,
        environ={},
    ).execute()

    assert scored == ScoredOffers(best=(), unscored=())


def test_select_and_score_offers_uses_environment_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Escenario 10 y RF-07
    created: list[dict[str, str]] = []
    monkeypatch.setattr(
        composition, "OllamaOfferScorer", lambda **kwargs: created.append(kwargs)
    )

    composition.build_select_and_score_offers(
        profile_path=PROFILE_EXAMPLE,
        criteria_path=CRITERIA_EXAMPLE,
        offers_path=OFFERS_EXAMPLE,
        database_path=tmp_path / "offers.sqlite3",
        environ={"OLLAMA_MODEL": "otro", "OLLAMA_BASE_URL": "http://127.0.0.1:9999"},
    )

    assert created == [{"model": "otro", "base_url": "http://127.0.0.1:9999"}]


def test_select_and_score_offers_without_offers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Escenario 10 y CB-01
    def no_network(self: object, request: httpx.Request) -> httpx.Response:
        raise AssertionError("no debe llamar al modelo")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", no_network)
    profile = tmp_path / "profile.md"
    criteria = tmp_path / "criteria.yaml"
    offers = tmp_path / "offers.yaml"
    profile.write_bytes(PROFILE_EXAMPLE.read_bytes())
    criteria.write_bytes(CRITERIA_EXAMPLE.read_bytes())
    offers.write_text("[]\n", encoding="utf-8")

    result = composition.build_select_and_score_offers(
        profile_path=profile,
        criteria_path=criteria,
        offers_path=offers,
        database_path=tmp_path / "data" / "offers.sqlite3",
        environ={"OLLAMA_MODEL": "otro", "OLLAMA_BASE_URL": "http://127.0.0.1:9999"},
    ).execute()

    assert result == SelectedAndScoredOffers(
        best=(), left_out=(), rejected=(), unscored=()
    )
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize(
    "build",
    [
        composition.build_select_and_score_offers,
        composition.build_mark_offer,
        composition.build_unmark_offer,
    ],
)
def test_database_builders(tmp_path: Path, build: Callable[..., object]) -> None:
    # RF-01 y RNF-05: construir no toca el disco.
    default = inspect.signature(build).parameters["database_path"].default

    build(database_path=tmp_path / "data" / "offers.sqlite3")

    assert default == composition.DATABASE_PATH
    assert composition.DATABASE_PATH == REPOSITORY_ROOT / "data" / "offers.sqlite3"
    assert not (tmp_path / "data").exists()


def test_activity_log_path() -> None:
    # RF-11 y escenario 14
    assert composition.ACTIVITY_LOG_PATH == (
        REPOSITORY_ROOT / "data" / "linkedin_activity.log"
    )
    assert composition.ACTIVITY_LOG_PATH.parent == composition.DATABASE_PATH.parent


class FixedScorer:
    """Puntúa siempre igual y anota las ofertas que recibe."""

    def __init__(self, *, model: str, calls: list[str]) -> None:
        self.model = model
        self._calls = calls

    def score_aspects(self, *, offer: Offer, **_: object) -> tuple[AspectScore, ...]:
        self._calls.append(offer.offer_id)
        return tuple(
            AspectScore(aspect=aspect, score=90, reason="motivo")
            for aspect in RubricAspect
        )


def test_marks_and_scores_persist_between_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Escenarios 1, 4 y 5 con los ficheros de ejemplo y la base de datos real.
    calls: list[str] = []
    monkeypatch.setattr(
        composition,
        "OllamaOfferScorer",
        lambda *, model, base_url: FixedScorer(model=model, calls=calls),
    )
    database = tmp_path / "data" / "offers.sqlite3"

    def run() -> SelectedAndScoredOffers:
        return composition.build_select_and_score_offers(
            profile_path=PROFILE_EXAMPLE,
            criteria_path=CRITERIA_EXAMPLE,
            offers_path=OFFERS_EXAMPLE,
            database_path=database,
            environ={},
        ).execute()

    first = run()
    assert calls == ["ejemplo-001", "ejemplo-002"]
    assert run() == first
    assert len(calls) == 2

    marked = composition.build_mark_offer(database_path=database).execute(
        offer_id="ejemplo-001", mark="applied"
    )
    assert marked.mark == "applied"
    rejected = run().rejected
    assert [offer.offer_id for offer in rejected] == ["ejemplo-001"]

    unmarked = composition.build_unmark_offer(database_path=database).execute(
        offer_id="ejemplo-001"
    )
    assert unmarked.mark is None
    assert run() == first
    assert len(calls) == 2


def test_select_and_score_offers_default_paths() -> None:
    # RF-07
    parameters = inspect.signature(composition.build_select_and_score_offers).parameters

    assert parameters["profile_path"].default == REPOSITORY_ROOT / "profile.md"
    assert parameters["criteria_path"].default == REPOSITORY_ROOT / "criteria.yaml"
    assert parameters["offers_path"].default == REPOSITORY_ROOT / "offers.yaml"
    assert parameters["environ"].default is os.environ
    assert composition.ENV_PATH == REPOSITORY_ROOT / ".env"


def test_default_paths() -> None:
    parameters = inspect.signature(
        composition.build_check_profile_and_criteria
    ).parameters

    assert parameters["profile_path"].default == REPOSITORY_ROOT / "profile.md"
    assert parameters["criteria_path"].default == REPOSITORY_ROOT / "criteria.yaml"

    parameters = inspect.signature(composition.build_select_offers).parameters

    assert parameters["offers_path"].default == REPOSITORY_ROOT / "offers.yaml"
    assert parameters["criteria_path"].default == REPOSITORY_ROOT / "criteria.yaml"

    parameters = inspect.signature(composition.build_score_offers).parameters

    assert parameters["profile_path"].default == REPOSITORY_ROOT / "profile.md"
    assert parameters["criteria_path"].default == REPOSITORY_ROOT / "criteria.yaml"
    assert parameters["offers_path"].default == REPOSITORY_ROOT / "offers.yaml"
    assert parameters["environ"].default is os.environ


def test_chrome_profile_path_and_login_builder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Escenario 7 y RF-02
    created: ClassVar[list[Path]] = []

    class RecordingSession:
        def __init__(self, profile_path: Path) -> None:
            created.append(profile_path)

        def log_in(self) -> None:
            pass

        def check(self) -> None:
            pass

    monkeypatch.setattr(composition, "ChromeLinkedInSession", RecordingSession)
    parameters = inspect.signature(composition.build_log_in_to_linkedin).parameters

    assert composition.CHROME_PROFILE_PATH == (
        REPOSITORY_ROOT / "data" / "chrome-profile"
    )
    assert parameters["profile_path"].default == composition.CHROME_PROFILE_PATH

    profile = tmp_path / "chrome-profile"
    use_case = composition.build_log_in_to_linkedin(profile_path=profile)

    assert isinstance(use_case, LogInToLinkedIn)
    assert created == [profile]
    assert not profile.exists()

    composition.build_log_in_to_linkedin()

    assert created[-1] == composition.CHROME_PROFILE_PATH


class RecordingChromeSession:
    """Sesión de LinkedIn que solo anota la ruta del perfil con la que se creó."""

    created: ClassVar[list[Path]] = []

    def __init__(self, profile_path: Path) -> None:
        RecordingChromeSession.created.append(profile_path)

    def log_in(self) -> None:
        raise AssertionError("la lectura no inicia sesión")

    def check(self) -> None:
        pass


class RecordingChromeOfferBoard:
    """Portal que anota la ruta del perfil y devuelve una tarjeta con una oferta."""

    created: ClassVar[list[Path]] = []

    def __init__(self, profile_path: Path) -> None:
        RecordingChromeOfferBoard.created.append(profile_path)

    def search(self, query: object) -> tuple[OfferCard, ...]:
        return (
            OfferCard(
                offer_id="https://example.com/jobs/1",
                url="https://example.com/jobs/1",
                title="Ingeniero de datos",
                company="Empresa",
            ),
        )

    def open_offer(self, url: str) -> Offer:
        return Offer(
            offer_id=url,
            url=url,
            title="Ingeniero de datos",
            company="Empresa",
            description="Descripción",
        )


def test_read_and_select_linkedin_offers_wiring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Escenario 7
    RecordingChromeSession.created = []
    RecordingChromeOfferBoard.created = []
    scorer_kwargs: list[dict[str, str]] = []
    calls: list[str] = []
    monkeypatch.setattr(composition, "ChromeLinkedInSession", RecordingChromeSession)
    monkeypatch.setattr(composition, "ChromeOfferBoard", RecordingChromeOfferBoard)
    monkeypatch.setattr(
        composition,
        "OllamaOfferScorer",
        lambda *, model, base_url: (
            scorer_kwargs.append({"model": model, "base_url": base_url})
            or FixedScorer(model=model, calls=calls)
        ),
    )
    chrome_profile = tmp_path / "chrome-profile"
    database = tmp_path / "data" / "offers.sqlite3"
    activity_log = tmp_path / "data" / "linkedin_activity.log"

    use_case = composition.build_read_and_select_linkedin_offers(
        profile_path=PROFILE_EXAMPLE,
        criteria_path=CRITERIA_EXAMPLE,
        database_path=database,
        activity_log_path=activity_log,
        chrome_profile_path=chrome_profile,
        environ={"OLLAMA_MODEL": "otro", "OLLAMA_BASE_URL": "http://127.0.0.1:9999"},
    )
    assert isinstance(use_case, ReadAndSelectLinkedInOffers)

    result = use_case.execute()

    assert RecordingChromeSession.created == [chrome_profile]
    assert RecordingChromeOfferBoard.created == [chrome_profile]
    assert activity_log.exists()
    assert database.exists()
    assert scorer_kwargs == [{"model": "otro", "base_url": "http://127.0.0.1:9999"}]
    assert calls == ["https://example.com/jobs/1"]
    assert result.offers_read == 1
    assert result.searches >= 1


def test_read_and_select_linkedin_offers_builder_does_not_touch_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Escenario 8 y RF-07
    RecordingChromeSession.created = []
    RecordingChromeOfferBoard.created = []
    monkeypatch.setattr(composition, "ChromeLinkedInSession", RecordingChromeSession)
    monkeypatch.setattr(composition, "ChromeOfferBoard", RecordingChromeOfferBoard)
    parameters = inspect.signature(
        composition.build_read_and_select_linkedin_offers
    ).parameters

    assert parameters["profile_path"].default == composition.PROFILE_PATH
    assert parameters["criteria_path"].default == composition.CRITERIA_PATH
    assert parameters["database_path"].default == composition.DATABASE_PATH
    assert parameters["activity_log_path"].default == composition.ACTIVITY_LOG_PATH
    assert parameters["chrome_profile_path"].default == composition.CHROME_PROFILE_PATH
    assert parameters["environ"].default is os.environ

    empty = tmp_path / "vacio"
    empty.mkdir()
    composition.build_read_and_select_linkedin_offers(
        profile_path=empty / "profile.md",
        criteria_path=CRITERIA_EXAMPLE,
        database_path=empty / "data" / "offers.sqlite3",
        activity_log_path=empty / "data" / "linkedin_activity.log",
        chrome_profile_path=empty / "chrome-profile",
        environ={},
    )

    assert list(empty.iterdir()) == []
    assert RecordingChromeSession.created == [empty / "chrome-profile"]
    assert RecordingChromeOfferBoard.created == [empty / "chrome-profile"]


def test_read_and_select_linkedin_offers_checks_profile_before_chrome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Escenario 5
    calls: list[str] = []

    class SilentChromeSession:
        def __init__(self, profile_path: Path) -> None:
            pass

        def log_in(self) -> None:
            raise AssertionError("la lectura no inicia sesión")

        def check(self) -> None:
            calls.append("check")

    class SilentChromeOfferBoard:
        def __init__(self, profile_path: Path) -> None:
            pass

        def search(self, query: object) -> tuple[OfferCard, ...]:
            calls.append("search")
            return ()

        def open_offer(self, url: str) -> Offer:
            calls.append("open")
            raise AssertionError("no debe abrirse ninguna oferta")

    monkeypatch.setattr(composition, "ChromeLinkedInSession", SilentChromeSession)
    monkeypatch.setattr(composition, "ChromeOfferBoard", SilentChromeOfferBoard)
    activity_log = tmp_path / "data" / "linkedin_activity.log"
    use_case = composition.build_read_and_select_linkedin_offers(
        profile_path=tmp_path / "profile.md",
        criteria_path=CRITERIA_EXAMPLE,
        database_path=tmp_path / "data" / "offers.sqlite3",
        activity_log_path=activity_log,
        chrome_profile_path=tmp_path / "chrome-profile",
        environ={},
    )

    with pytest.raises(DomainError) as caught:
        use_case.execute()

    assert caught.value.code == "profile.not_found"
    assert calls == []
    assert not activity_log.exists()
