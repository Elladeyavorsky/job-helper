"""Adaptador de Ollama con un modelo de chat falso o con el transporte cortado.

Ningún test abre una conexión: los que usan `ChatOllama` sustituyen el
transporte de httpx.
"""

import json
from collections.abc import Callable
from typing import Any

import httpx
import ollama
import pytest
from langchain_core.language_models.fake_chat_models import (
    FakeListChatModel,
    FakeMessagesListChatModel,
)
from langchain_core.messages import AIMessage
from langsmith import tracing_context
from langsmith.utils import tracing_is_enabled

from job_helper.application import OfferScorer
from job_helper.domain import (
    AspectScore,
    Criteria,
    DomainError,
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
)
from job_helper.infrastructure.ai import OllamaOfferScorer
from job_helper.infrastructure.ai.ollama_offer_scorer import create_chat_model
from job_helper.infrastructure.ai.scoring_schema import ScoringAnswer

MODEL = "modelo-de-prueba"
BASE_URL = "http://ollama.invalid:11434"
SECRET = "texto-que-no-debe-copiarse"

PROFILE = Profile(
    summary=SECRET,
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
OFFER = Offer(
    offer_id="oferta-1",
    url="https://example.com/oferta-1",
    title="título",
    company="empresa",
    description=SECRET,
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


def _answer() -> dict[str, Any]:
    return {
        aspect.value: {"score": index * 20, "reason": f"motivo de {aspect.value}"}
        for index, aspect in enumerate(RubricAspect)
    }


def _with(aspect: str, key: str, value: object) -> str:
    answer = _answer()
    answer[aspect][key] = value
    return json.dumps(answer)


def _without(aspect: str) -> str:
    answer = _answer()
    del answer[aspect]
    return json.dumps(answer)


def _score(scorer: OfferScorer) -> tuple[AspectScore, ...]:
    return scorer.score_aspects(offer=OFFER, profile=PROFILE, criteria=CRITERIA)


def _scorer(chat_model: Any = None, *, base_url: str = BASE_URL) -> OllamaOfferScorer:
    return OllamaOfferScorer(model=MODEL, base_url=base_url, chat_model=chat_model)


class FailingChatModel(FakeListChatModel):
    """Lanza `error` en vez de responder."""

    error: Exception

    def _call(self, *args: Any, **kwargs: Any) -> str:
        raise self.error


class TracingProbeChatModel(FakeListChatModel):
    """Anota si el trazado de LangSmith está activo durante la llamada."""

    seen: list[object]

    def _call(self, *args: Any, **kwargs: Any) -> str:
        self.seen.append(tracing_is_enabled())
        return super()._call(*args, **kwargs)


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[httpx.Request]]:
    """Sustituye la red por `respond` y devuelve las peticiones recibidas."""

    def install(
        respond: Callable[[httpx.Request], httpx.Response] | None = None,
    ) -> list[httpx.Request]:
        requests: list[httpx.Request] = []

        def handle(self: object, request: httpx.Request) -> httpx.Response:
            requests.append(request)
            if respond is None:
                raise httpx.ConnectError("sin red", request=request)
            return respond(request)

        monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
        return requests

    return install


def test_valid_answer() -> None:
    # Escenario 11
    aspects = _score(_scorer(FakeListChatModel(responses=[json.dumps(_answer())])))

    assert aspects == tuple(
        AspectScore(aspect=aspect, score=index * 20, reason=f"motivo de {aspect.value}")
        for index, aspect in enumerate(RubricAspect)
    )


@pytest.mark.parametrize(
    ("content", "code", "field"),
    [
        ("no es JSON", "score.malformed", None),
        ("", "score.malformed", None),
        (f"Aquí va: {json.dumps(_answer())}", "score.malformed", None),
        (f"```json\n{json.dumps(_answer())}\n```", "score.malformed", None),
        (_without("salary"), "score.missing", "salary"),
        (
            json.dumps({**_answer(), "extra": {"score": 1, "reason": "x"}}),
            "score.unexpected",
            None,
        ),
        (_with("salary", "extra", 1), "score.unexpected", "salary"),
        (_with("role_fit", "score", 101), "score.invalid", "role_fit.score"),
        (_with("role_fit", "score", -1), "score.invalid", "role_fit.score"),
        (_with("role_fit", "score", 85.0), "score.invalid", "role_fit.score"),
        (_with("role_fit", "score", 85.5), "score.invalid", "role_fit.score"),
        (_with("role_fit", "score", "85"), "score.invalid", "role_fit.score"),
        (_with("role_fit", "score", True), "score.invalid", "role_fit.score"),
        (_with("role_fit", "score", None), "score.invalid", "role_fit.score"),
        (_with("seniority", "reason", ""), "score.invalid", "seniority.reason"),
        (_with("seniority", "reason", "  \n"), "score.invalid", "seniority.reason"),
        ("[]", "score.invalid", None),
    ],
)
def test_invalid_answer(content: str, code: str, field: str | None) -> None:
    # Escenario 12 y CB-05
    with pytest.raises(DomainError) as caught:
        _score(_scorer(FakeListChatModel(responses=[content])))

    assert caught.value.code == code
    assert caught.value.field == field
    assert caught.value.__cause__ is not None


def test_content_that_is_not_text_is_malformed() -> None:
    chat_model = FakeMessagesListChatModel(
        responses=[AIMessage(content=[{"type": "text", "text": "{}"}])]
    )

    with pytest.raises(DomainError) as caught:
        _score(_scorer(chat_model))

    assert caught.value.code == "score.malformed"
    assert caught.value.__cause__ is not None


@pytest.mark.parametrize(
    "content",
    [
        f"{SECRET} sin JSON",
        _with("role_fit", "score", SECRET),
        json.dumps({**_answer(), SECRET: 1}),
        _with("salary", SECRET, 1),
    ],
)
def test_error_does_not_copy_answer(content: str) -> None:
    # RNF-05
    with pytest.raises(DomainError) as caught:
        _score(_scorer(FakeListChatModel(responses=[content])))

    assert SECRET not in str(caught.value)
    assert SECRET not in (caught.value.field or "")


@pytest.mark.parametrize(
    "error",
    [
        ConnectionError("sin conexión"),
        httpx.ConnectError("sin conexión"),
        httpx.ConnectTimeout("sin conexión"),
    ],
)
def test_unreachable(error: Exception) -> None:
    # Escenario 13
    with pytest.raises(DomainError) as caught:
        _score(_scorer(FailingChatModel(responses=[], error=error)))

    assert caught.value.code == "model.unreachable"
    assert caught.value.source == BASE_URL
    assert BASE_URL in str(caught.value)
    assert SECRET not in str(caught.value)
    assert caught.value.__cause__ is error


def test_unreachable_hides_credentials() -> None:
    scorer = _scorer(
        FailingChatModel(responses=[], error=ConnectionError()),
        base_url="http://usuario:clave@ollama.invalid:11434",
    )

    with pytest.raises(DomainError) as caught:
        _score(scorer)

    assert caught.value.source == BASE_URL
    assert "clave" not in str(caught.value)


def test_model_not_installed() -> None:
    # Escenario 13
    error = ollama.ResponseError("model not found", 404)

    with pytest.raises(DomainError) as caught:
        _score(_scorer(FailingChatModel(responses=[], error=error)))

    assert caught.value.code == "model.not_installed"
    assert caught.value.source == MODEL
    assert MODEL in str(caught.value)
    assert caught.value.__cause__ is error


@pytest.mark.parametrize(
    "error", [ollama.ResponseError("fallo interno", 500), RuntimeError("otro")]
)
def test_other_error_is_not_translated(error: Exception) -> None:
    # Escenario 13 y CB-07
    with pytest.raises(type(error)) as caught:
        _score(_scorer(FailingChatModel(responses=[], error=error)))

    assert caught.value is error


def test_create_chat_model() -> None:
    # Escenario 15 y RNF-06
    chat_model = create_chat_model(model=MODEL, base_url=BASE_URL)

    assert chat_model.model == MODEL
    assert chat_model.base_url == BASE_URL
    assert chat_model.temperature == 0
    assert chat_model.format == ScoringAnswer.model_json_schema()


def test_schema_requires_every_aspect() -> None:
    schema = ScoringAnswer.model_json_schema()

    assert list(ScoringAnswer.model_fields) == [aspect.value for aspect in RubricAspect]
    assert set(schema["required"]) == {aspect.value for aspect in RubricAspect}
    assert schema["additionalProperties"] is False


def test_request_goes_only_to_configured_address(transport) -> None:
    # RNF-04 y RNF-06, con el cliente real
    requests = transport()

    with pytest.raises(DomainError) as caught:
        _score(_scorer())

    assert caught.value.code == "model.unreachable"
    assert caught.value.__cause__ is not None
    assert [str(request.url) for request in requests] == [f"{BASE_URL}/api/chat"]
    body = json.loads(requests[0].content)
    assert body["model"] == MODEL
    assert body["options"]["temperature"] == 0
    assert body["format"] == ScoringAnswer.model_json_schema()


def test_missing_model_with_real_client(transport) -> None:
    transport(lambda request: httpx.Response(404, json={"error": "not found"}))

    with pytest.raises(DomainError) as caught:
        _score(_scorer())

    assert caught.value.code == "model.not_installed"
    assert isinstance(caught.value.__cause__, ollama.ResponseError)


def test_redirect_is_not_followed(transport) -> None:
    # RNF-04
    requests = transport(
        lambda request: httpx.Response(
            307, headers={"location": "http://otro.invalid/api/chat"}
        )
    )

    with pytest.raises(ollama.ResponseError):
        _score(_scorer())

    assert [request.url.host for request in requests] == ["ollama.invalid"]


def test_environment_proxies_are_ignored() -> None:
    # RNF-04
    chat_model = create_chat_model(model=MODEL, base_url=BASE_URL)

    assert chat_model.client_kwargs["trust_env"] is False


def test_langsmith_tracing_is_off_during_the_call() -> None:
    # RNF-04
    chat_model = TracingProbeChatModel(responses=[json.dumps(_answer())], seen=[])

    with tracing_context(enabled=True):
        _score(_scorer(chat_model))

    assert chat_model.seen == [False]


@pytest.mark.parametrize(
    "base_url",
    [
        "ollama.invalid",
        "ftp://ollama.invalid:11434",
        "http://ollama.invalid:puerto",
    ],
)
def test_never_talks_to_another_address(
    transport, monkeypatch: pytest.MonkeyPatch, base_url: str
) -> None:
    # RNF-04: vale rechazar la dirección o usarla, pero no cambiarla por otra.
    monkeypatch.setenv("OLLAMA_HOST", "http://otro.invalid:11434")
    requests = transport()

    try:
        _score(_scorer(base_url=base_url))
    except DomainError:
        pass

    assert {request.url.host for request in requests} <= {"ollama.invalid"}


@pytest.mark.parametrize(
    "base_url",
    [
        "ollama.invalid",
        "ollama.invalid:11434",
        "//ollama.invalid:11434",
        "ftp://ollama.invalid:11434",
        "http://",
        "http://:11434",
        "http://ollama.invalid:puerto",
        "http://ollama.invalid:0",
        "http://ollama.invalid:65536",
        "http://[::1",
    ],
)
@pytest.mark.parametrize(
    "create",
    [
        lambda url: _scorer(base_url=url),
        lambda url: _scorer(FakeListChatModel(responses=[]), base_url=url),
        lambda url: create_chat_model(model=MODEL, base_url=url),
    ],
    ids=["scorer", "scorer-with-chat-model", "chat-model"],
)
def test_invalid_base_url_is_rejected(
    transport,
    monkeypatch: pytest.MonkeyPatch,
    create: Callable[[str], object],
    base_url: str,
) -> None:
    # Escenario 21 y RF-11
    monkeypatch.setenv("OLLAMA_HOST", "http://otro.invalid:11434")
    requests = transport()

    with pytest.raises(DomainError) as caught:
        create(base_url)

    assert caught.value.code == "model.invalid"
    assert caught.value.field == "OLLAMA_BASE_URL"
    assert caught.value.source is None
    assert base_url not in str(caught.value)
    assert requests == []


@pytest.mark.parametrize(
    "base_url",
    [
        "http://ollama.invalid",
        "http://ollama.invalid:1",
        "http://ollama.invalid:65535",
        "https://ollama.invalid",
        "https://ollama.invalid:11434",
        "http://usuario:clave@ollama.invalid:11434",
        "  http://ollama.invalid:11434 \n",
    ],
)
def test_valid_base_url_is_accepted(
    transport, monkeypatch: pytest.MonkeyPatch, base_url: str
) -> None:
    # Escenario 21, CB-08 y CB-09, con el cliente real
    monkeypatch.setenv("OLLAMA_HOST", "http://otro.invalid:11434")
    requests = transport()

    assert create_chat_model(model=MODEL, base_url=base_url).base_url == (
        base_url.strip()
    )
    with pytest.raises(DomainError) as caught:
        _score(_scorer(base_url=base_url))

    assert caught.value.code == "model.unreachable"
    assert "clave" not in str(caught.value)
    assert [request.url.host for request in requests] == ["ollama.invalid"]
