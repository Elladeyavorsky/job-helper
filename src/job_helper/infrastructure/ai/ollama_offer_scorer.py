"""Puntúa los aspectos de una oferta con un modelo local de Ollama."""

import re
from collections.abc import Sequence
from urllib.parse import urlsplit

import httpx
import ollama
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_ollama import ChatOllama
from langsmith import tracing_context
from pydantic import ValidationError

from job_helper.domain import (
    AspectScore,
    Criteria,
    DomainError,
    Offer,
    Profile,
    RubricAspect,
    SimilarOffer,
    domain_error,
    fail,
)
from job_helper.infrastructure.ai.scoring_prompt import build_scoring_messages
from job_helper.infrastructure.ai.scoring_schema import ScoringAnswer

# Tipos de error de Pydantic con razón propia; los demás son `invalid`.
# `json_type` es un contenido que no es texto.
_REASONS = {
    "json_invalid": "malformed",
    "json_type": "malformed",
    "missing": "missing",
    "extra_forbidden": "unexpected",
}

# Tokens de contexto que se piden a Ollama para que quepan perfil y oferta.
_CONTEXT_TOKENS = 8192

# Segundos para conectar y, en lo demás, de cada espera sin recibir datos: una
# respuesta larga que sigue llegando no se corta.
_TIMEOUT = httpx.Timeout(300, connect=10)


def create_chat_model(*, model: str, base_url: str) -> ChatOllama:
    """Crea el modelo de chat sin conectarse."""
    return ChatOllama(
        model=model,
        base_url=_require_http_address(base_url),
        temperature=0,
        num_ctx=_CONTEXT_TOKENS,
        format=ScoringAnswer.model_json_schema(),
        # Ni los proxies del entorno ni una redirección sacan la petición de
        # la dirección configurada.
        client_kwargs={
            "trust_env": False,
            "follow_redirects": False,
            "timeout": _TIMEOUT,
        },
    )


class OllamaOfferScorer:
    """Implementa `OfferScorer` y traduce sus fallos a errores de dominio."""

    def __init__(
        self, *, model: str, base_url: str, chat_model: BaseChatModel | None = None
    ) -> None:
        base_url = _require_http_address(base_url)
        if chat_model is None:
            chat_model = create_chat_model(model=model, base_url=base_url)
        self._model = model
        self._base_url = base_url
        self._chat_model = chat_model

    @property
    def model(self) -> str:
        """Modelo que puntúa."""
        return self._model

    def score_aspects(
        self,
        *,
        offer: Offer,
        profile: Profile,
        criteria: Criteria,
        similar: Sequence[SimilarOffer] = (),
    ) -> tuple[AspectScore, ...]:
        content = self._ask(
            offer=offer, profile=profile, criteria=criteria, similar=similar
        )
        try:
            answer = ScoringAnswer.model_validate_json(content)
        except ValidationError as error:
            raise _invalid_answer(error) from error
        return tuple(
            AspectScore(
                aspect=aspect,
                score=getattr(answer, aspect.value).score,
                reason=getattr(answer, aspect.value).reason,
            )
            for aspect in RubricAspect
        )

    def _ask(
        self,
        *,
        offer: Offer,
        profile: Profile,
        criteria: Criteria,
        similar: Sequence[SimilarOffer],
    ) -> str | list:
        messages = build_scoring_messages(
            offer=offer, profile=profile, criteria=criteria, similar=similar
        )
        try:
            # El trazado de LangSmith, si el entorno lo activa, enviaría el
            # perfil y la oferta a otro servicio.
            with tracing_context(enabled=False):
                return self._chat_model.invoke(messages).content
        # El cliente de `ollama` solo convierte `httpx.ConnectError` en
        # `ConnectionError`, y no en las respuestas en streaming; los demás
        # fallos de httpx salen tal cual.
        except (ConnectionError, httpx.TransportError) as error:
            fail(
                "model",
                "unreachable",
                source=_without_credentials(self._base_url),
                cause=error,
            )
        except ollama.ResponseError as error:
            if error.status_code != 404:
                raise
            fail("model", "not_installed", source=self._model, cause=error)


def _require_http_address(base_url: str) -> str:
    """Devuelve la dirección sin espacios alrededor, o falla si no es válida.

    `langchain-ollama` descarta en silencio una dirección que no entiende y el
    cliente usa entonces `OLLAMA_HOST` o la dirección local por defecto. Con una
    ruta, Ollama responde 404 como si el modelo no estuviera instalado.
    """
    address = base_url.strip()
    try:
        parts = urlsplit(address)
        # Leer `port` falla si no es un número o pasa de 65535. Una contraseña
        # con `/`, `?` o `#` sin codificar deja su `@` fuera del host.
        valid = (
            parts.scheme in ("http", "https")
            and bool(parts.hostname)
            and parts.port != 0
            and parts.path in ("", "/")
            and "@" not in parts.query + parts.fragment
        )
    except ValueError:
        valid = False
    # Sin causa y fuera del `except`: la excepción de `urllib.parse` copia en su
    # texto trozos de la dirección, y con ellos la contraseña.
    if not valid:
        fail("model", "invalid", field="OLLAMA_BASE_URL")
    return address


def _invalid_answer(error: ValidationError) -> DomainError:
    first = error.errors()[0]
    location = first["loc"]
    # El nombre de una clave que sobra lo escribe el modelo: no va en el mensaje.
    if first["type"] == "extra_forbidden":
        location = location[:-1]
    return domain_error(
        "score",
        _REASONS.get(first["type"], "invalid"),
        field=".".join(str(part) for part in location) or None,
        cause=error,
    )


def _without_credentials(url: str) -> str:
    return re.sub(r"^([A-Za-z][\w+.-]*://)?[^/]*@", r"\1", url)
