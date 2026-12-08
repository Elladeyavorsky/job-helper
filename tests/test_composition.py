"""La raíz de composición, siempre con rutas explícitas o sin abrir nada."""

import inspect
import os
from pathlib import Path

import httpx
import pytest

from job_helper import composition
from job_helper.application import (
    DomainError,
    ProfileAndCriteriaCheck,
    ScoredOffers,
    SelectedAndScoredOffers,
)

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
    monkeypatch: pytest.MonkeyPatch,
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
        environ={"OLLAMA_MODEL": "otro", "OLLAMA_BASE_URL": "http://127.0.0.1:9999"},
    ).execute()

    assert result == SelectedAndScoredOffers(
        best=(), left_out=(), rejected=(), unscored=()
    )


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
