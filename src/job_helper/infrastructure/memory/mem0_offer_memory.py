"""Memoria de ofertas marcadas con Mem0, Qdrant y los embeddings de Ollama."""

import logging
import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Protocol

import httpx
import ollama
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException

from job_helper.domain import MarkedOffer, Offer, OfferMark, SimilarOffer, fail

# Modelo de embeddings de Ollama y el tamaño de sus vectores. Fijos: no se
# configuran.
EMBEDDING_MODEL = "nomic-embed-text"
EMBEDDING_DIMS = 768

# Similitud de coseno mínima para que una oferta recordada cuente como parecida.
SIMILARITY_THRESHOLD = 0.7

# Colección de Qdrant y usuario de Mem0 de esta memoria.
_COLLECTION = "job_helper_offers"
_USER_ID = "job-helper"

# Tope de entradas que se leen al listar la memoria entera.
_LIST_LIMIT = 10_000

# Segundos de espera de cada petición a Qdrant.
_QDRANT_TIMEOUT = 10

# Clase del embedder que sustituye al `ollama` de Mem0 mientras se crea.
_EMBEDDER_CLASS = (
    "job_helper.infrastructure.memory.ollama_embedding.LocalOllamaEmbedding"
)

# Mem0 puede seguir usando los embeddings de Ollama sin estos extras de BM25.
_OPTIONAL_NOTICES = {
    "mem0.utils.spacy_models": (
        "Failed to load spaCy lemma model: spaCy is not installed. "
        "Install it with: pip install mem0ai[nlp]"
    ),
    "mem0.vector_stores.qdrant": (
        "fastembed not installed - BM25 keyword search disabled. "
        'Install it with: pip install "mem0ai[extras]"'
    ),
}


def _show_mem0_log(record: logging.LogRecord) -> bool:
    return (
        record.levelno != logging.WARNING
        or record.getMessage() != _OPTIONAL_NOTICES.get(record.name)
    )


class _Memory(Protocol):
    """Lo que se usa de `mem0.Memory`."""

    def add(self, messages: str, **kwargs: Any) -> Any: ...

    def get_all(self, **kwargs: Any) -> Any: ...

    def search(self, query: str, **kwargs: Any) -> Any: ...

    def delete(self, memory_id: str) -> Any: ...


class Mem0OfferMemory:
    """Implementa `OfferMemory` y traduce sus fallos de conexión a errores de dominio.

    No conecta con Qdrant ni con Ollama hasta la primera llamada.
    """

    def __init__(
        self,
        *,
        qdrant_url: str,
        ollama_base_url: str,
        data_dir: Path,
        memory_factory: Callable[[], _Memory] | None = None,
    ) -> None:
        self._qdrant_url = qdrant_url
        self._ollama_base_url = ollama_base_url
        self._data_dir = data_dir
        self._memory_factory = memory_factory or self._create_memory
        self._memory: _Memory | None = None

    def remembered_marks(self) -> Mapping[str, OfferMark]:
        with self._translated_failures():
            entries = self._entries()
        return {
            entry["metadata"]["offer_id"]: OfferMark(entry["metadata"]["mark"])
            for entry in entries
        }

    def remember(self, offer: MarkedOffer) -> None:
        with self._translated_failures():
            self._delete_entries(offer.offer_id)
            self._loaded().add(
                _offer_text(
                    title=offer.title,
                    company=offer.company,
                    location=offer.location,
                    description=offer.description,
                ),
                user_id=_USER_ID,
                metadata={
                    "offer_id": offer.offer_id,
                    "mark": offer.mark.value,
                    "title": offer.title,
                    "company": offer.company,
                },
                infer=False,
            )

    def forget(self, offer_id: str) -> None:
        with self._translated_failures():
            self._delete_entries(offer_id)

    def find_similar(self, offer: Offer, *, limit: int) -> tuple[SimilarOffer, ...]:
        with self._translated_failures():
            found = self._loaded().search(
                _offer_text(
                    title=offer.title,
                    company=offer.company,
                    location=offer.location,
                    description=offer.description,
                ),
                # Uno más por si la propia oferta está recordada.
                top_k=limit + 1,
                filters={"user_id": _USER_ID},
                threshold=SIMILARITY_THRESHOLD,
            )
        return tuple(
            SimilarOffer(
                offer_id=entry["metadata"]["offer_id"],
                mark=OfferMark(entry["metadata"]["mark"]),
                title=entry["metadata"]["title"],
                company=entry["metadata"]["company"],
            )
            for entry in found["results"]
        )

    def _entries(self) -> list[dict[str, Any]]:
        listed = self._loaded().get_all(
            filters={"user_id": _USER_ID}, top_k=_LIST_LIMIT
        )
        return listed["results"]

    def _delete_entries(self, offer_id: str) -> None:
        for entry in self._entries():
            if entry["metadata"]["offer_id"] == offer_id:
                self._loaded().delete(entry["id"])

    def _loaded(self) -> _Memory:
        if self._memory is None:
            self._memory = self._memory_factory()
        return self._memory

    def _create_memory(self) -> _Memory:
        mem0_dir = self._data_dir
        # `mem0` lee estas variables al importarse: sin telemetría y con sus
        # ficheros dentro de `data/`, no en la carpeta de usuario.
        os.environ["MEM0_TELEMETRY"] = "False"
        os.environ["MEM0_DIR"] = str(mem0_dir)
        mem0_dir.mkdir(parents=True, exist_ok=True)

        for logger_name in _OPTIONAL_NOTICES:
            logging.getLogger(logger_name).addFilter(_show_mem0_log)

        from mem0 import Memory
        from mem0.utils.factory import EmbedderFactory

        client = QdrantClient(
            url=self._qdrant_url,
            timeout=_QDRANT_TIMEOUT,
            check_compatibility=False,
            # Ni los proxies del entorno ni una redirección sacan la petición
            # de la dirección configurada.
            trust_env=False,
            follow_redirects=False,
        )
        config = {
            "vector_store": {
                "provider": "qdrant",
                "config": {
                    "collection_name": _COLLECTION,
                    "embedding_model_dims": EMBEDDING_DIMS,
                    "client": client,
                },
            },
            "embedder": {
                "provider": "ollama",
                "config": {
                    "model": EMBEDDING_MODEL,
                    "embedding_dims": EMBEDDING_DIMS,
                    "ollama_base_url": self._ollama_base_url,
                },
            },
            # Mem0 crea un LLM aunque no infiera; con `ollama` no pide claves de
            # OpenAI. Nunca se llama: todo se guarda con `infer=False`.
            "llm": {
                "provider": "ollama",
                "config": {"ollama_base_url": self._ollama_base_url},
            },
            # Con `infer=False` nadie lee el historial de Mem0: en memoria, el
            # texto de las ofertas no queda en disco.
            "history_db_path": ":memory:",
        }
        providers = EmbedderFactory.provider_to_class
        original = providers["ollama"]
        providers["ollama"] = _EMBEDDER_CLASS
        try:
            return Memory.from_config(config)
        finally:
            providers["ollama"] = original

    @contextmanager
    def _translated_failures(self) -> Iterator[None]:
        try:
            yield
        # `qdrant_client` envuelve en esta excepción los fallos de conexión y
        # otros. Solo se traducen los de transporte de httpx; el resto sube sin
        # traducir.
        except ResponseHandlingException as error:
            if not isinstance(error.source, httpx.TransportError):
                raise
            fail("memory", "unreachable", source=self._qdrant_url, cause=error)
        # El cliente de `ollama` solo convierte `httpx.ConnectError` en
        # `ConnectionError`; los demás fallos de httpx salen tal cual.
        except (ConnectionError, httpx.TransportError) as error:
            fail("memory", "unreachable", source=EMBEDDING_MODEL, cause=error)
        except ollama.ResponseError as error:
            # 404: el modelo de embeddings no está descargado.
            if error.status_code != 404:
                raise
            fail("memory", "unreachable", source=EMBEDDING_MODEL, cause=error)


def _offer_text(
    *, title: str, company: str, location: str | None, description: str | None
) -> str:
    """Texto que se guarda y con el que se busca: sin los datos que faltan."""
    return "\n".join(part for part in (title, company, location, description) if part)
