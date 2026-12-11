"""Adaptador de memoria: Mem0 con dobles, servidores de bucle local y sin red.

Ningún test sale de 127.0.0.1: un guardia bloquea cualquier conexión a otra
dirección. No hay Qdrant ni Ollama reales: los servidores que levantan los tests
son de bucle local y responden lo que cada test necesita.
"""

import http.server
import json
import logging
import os
import socket
import subprocess
import sys
import textwrap
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import ollama
import pytest
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from job_helper.domain import DomainError, MarkedOffer, Offer, OfferMark, SimilarOffer
from job_helper.infrastructure.memory import Mem0OfferMemory
from job_helper.infrastructure.memory.mem0_offer_memory import (
    EMBEDDING_DIMS,
    EMBEDDING_MODEL,
    SIMILARITY_THRESHOLD,
)

LOOPBACK = {"127.0.0.1", "::1", "localhost"}
_EMBEDDING_CLASS = (
    "job_helper.infrastructure.memory.ollama_embedding.LocalOllamaEmbedding"
)
_ALL_OK = {
    "embeddings": [[0.1] * EMBEDDING_DIMS],
    "result": {"collections": []},
    "status": "ok",
    "time": 0.0,
}


@pytest.fixture(autouse=True)
def _only_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cualquier conexión fuera de 127.0.0.1 falla el test."""
    real_connect = socket.socket.connect

    def connect(sock: socket.socket, address: Any) -> None:
        host = address[0] if isinstance(address, tuple) else str(address)
        if host not in LOOPBACK:
            raise AssertionError("el test intentó salir de localhost")
        real_connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


@pytest.fixture(autouse=True)
def _mem0_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # Si el test importa `mem0`, no debe activar telemetría ni escribir en el
    # usuario: su carpeta va a un directorio temporal.
    monkeypatch.setenv("MEM0_TELEMETRY", "False")
    monkeypatch.setenv("MEM0_DIR", str(tmp_path / "mem0-import"))


class FakeMemory:
    """Doble de `mem0.Memory`: guarda entradas en una lista y puede fallar."""

    def __init__(
        self,
        *,
        error: Exception | None = None,
        search_results: list[dict[str, Any]] | None = None,
    ) -> None:
        self.entries: list[dict[str, Any]] = []
        self.add_calls: list[dict[str, Any]] = []
        self.search_kwargs: dict[str, Any] = {}
        self.search_results = search_results or []
        self._error = error
        self._counter = 0

    def _check(self) -> None:
        if self._error is not None:
            raise self._error

    def add(self, messages: str, **kwargs: Any) -> dict[str, Any]:
        self._check()
        self._counter += 1
        entry = {
            "id": f"id-{self._counter}",
            "memory": messages,
            "metadata": kwargs.get("metadata", {}),
        }
        self.entries.append(entry)
        self.add_calls.append({"messages": messages, **kwargs})
        return {"results": [entry]}

    def get_all(self, **kwargs: Any) -> dict[str, Any]:
        self._check()
        return {"results": [dict(entry) for entry in self.entries]}

    def search(self, query: str, **kwargs: Any) -> dict[str, Any]:
        self._check()
        self.search_kwargs = {"query": query, **kwargs}
        return {"results": self.search_results}

    def delete(self, memory_id: str) -> None:
        self._check()
        self.entries = [entry for entry in self.entries if entry["id"] != memory_id]


QDRANT_URL = "http://127.0.0.1:6334"
OLLAMA_URL = "http://127.0.0.1:11434"
OFFER = Offer(
    offer_id="oferta-1",
    url="https://example.com/oferta-1",
    title="oferta-titulo",
    company="oferta-empresa",
    description="oferta-descripcion",
    location="oferta-lugar",
)


def _memory(tmp_path: Path, fake: FakeMemory) -> Mem0OfferMemory:
    return Mem0OfferMemory(
        qdrant_url=QDRANT_URL,
        ollama_base_url=OLLAMA_URL,
        data_dir=tmp_path,
        memory_factory=lambda: fake,
    )


def _marked(mark: OfferMark, offer_id: str = "oferta-1") -> MarkedOffer:
    return MarkedOffer(
        offer_id=offer_id,
        title="oferta-titulo",
        company="oferta-empresa",
        location="oferta-lugar",
        description="oferta-descripcion",
        mark=mark,
    )


def _assert_unreachable(error: DomainError, source: str) -> None:
    assert error.code == "memory.unreachable"
    assert error.kind == "UNAVAILABLE"
    assert error.source == source


def test_remember_saves_offer_text_without_inference(tmp_path: Path) -> None:
    # Escenario 1 (lado de la memoria) y RF-02: texto tal cual, sin LLM.
    fake = FakeMemory()

    _memory(tmp_path, fake).remember(_marked(OfferMark.APPLIED))

    [call] = fake.add_calls
    assert call["infer"] is False
    assert call["metadata"] == {
        "offer_id": "oferta-1",
        "mark": "applied",
        "title": "oferta-titulo",
        "company": "oferta-empresa",
    }
    for value in (
        "oferta-titulo",
        "oferta-empresa",
        "oferta-lugar",
        "oferta-descripcion",
    ):
        assert value in call["messages"]


def test_remember_replaces_same_offer(tmp_path: Path) -> None:
    # Escenario 2: una sola entrada por oferta, con la marca nueva.
    fake = FakeMemory()
    memory = _memory(tmp_path, fake)

    memory.remember(_marked(OfferMark.APPLIED))
    memory.remember(_marked(OfferMark.NOT_INTERESTED))

    assert len(fake.entries) == 1
    assert memory.remembered_marks() == {"oferta-1": OfferMark.NOT_INTERESTED}


def test_forget_deletes_offer_entries(tmp_path: Path) -> None:
    # Escenario 3: quitar la marca saca la oferta y deja las demás.
    fake = FakeMemory()
    memory = _memory(tmp_path, fake)
    memory.remember(_marked(OfferMark.APPLIED, "oferta-1"))
    memory.remember(_marked(OfferMark.NOT_INTERESTED, "oferta-2"))

    memory.forget("oferta-1")

    assert memory.remembered_marks() == {"oferta-2": OfferMark.NOT_INTERESTED}


def test_forget_without_entry_changes_nothing(tmp_path: Path) -> None:
    fake = FakeMemory()
    memory = _memory(tmp_path, fake)
    memory.remember(_marked(OfferMark.APPLIED, "oferta-2"))

    memory.forget("oferta-1")

    assert memory.remembered_marks() == {"oferta-2": OfferMark.APPLIED}


def test_find_similar_asks_one_more_than_limit_above_threshold(tmp_path: Path) -> None:
    # Escenario 5 (lado del adaptador): el tope y el umbral van a la búsqueda.
    fake = FakeMemory(
        search_results=[
            {
                "id": "id-9",
                "memory": "texto",
                "metadata": {
                    "offer_id": "parecida-1",
                    "mark": "applied",
                    "title": "parecida-titulo",
                    "company": "parecida-empresa",
                },
            }
        ]
    )

    found = _memory(tmp_path, fake).find_similar(OFFER, limit=3)

    assert fake.search_kwargs["top_k"] == 4
    assert fake.search_kwargs["threshold"] == SIMILARITY_THRESHOLD
    assert fake.search_kwargs["filters"] == {"user_id": "job-helper"}
    assert "oferta-titulo" in fake.search_kwargs["query"]
    assert found == (
        SimilarOffer(
            offer_id="parecida-1",
            mark=OfferMark.APPLIED,
            title="parecida-titulo",
            company="parecida-empresa",
        ),
    )


def test_qdrant_connection_error_is_memory_unreachable(tmp_path: Path) -> None:
    # Escenario 9 (lado del adaptador), RNF-07: el mensaje no copia la oferta.
    error = ResponseHandlingException(httpx.ConnectError("sin conexión"))
    memory = _memory(tmp_path, FakeMemory(error=error))

    with pytest.raises(DomainError) as raised:
        memory.remember(_marked(OfferMark.APPLIED))

    _assert_unreachable(raised.value, QDRANT_URL)
    assert "oferta-titulo" not in str(raised.value)
    assert "oferta-1" not in str(raised.value)


def test_unreadable_qdrant_response_is_not_translated(tmp_path: Path) -> None:
    # Escenario 2, CB-01: una respuesta que no se puede leer sube con su traza.
    error = ResponseHandlingException(ValueError("respuesta mal formada"))
    memory = _memory(tmp_path, FakeMemory(error=error))

    with pytest.raises(ResponseHandlingException) as raised:
        memory.remember(_marked(OfferMark.APPLIED))

    assert raised.value is error
    assert raised.value.__traceback__ is not None


@pytest.mark.parametrize(
    "error",
    [ConnectionError("sin conexión"), httpx.ConnectError("sin conexión")],
)
def test_ollama_connection_error_is_memory_unreachable(
    tmp_path: Path, error: Exception
) -> None:
    # CB-03: Ollama no responde y la memoria queda no disponible.
    memory = _memory(tmp_path, FakeMemory(error=error))

    with pytest.raises(DomainError) as raised:
        memory.find_similar(OFFER, limit=3)

    _assert_unreachable(raised.value, EMBEDDING_MODEL)


def test_missing_embedding_model_is_memory_unreachable(tmp_path: Path) -> None:
    # CB-02: el modelo no está descargado; no es `model.not_installed`.
    error = ollama.ResponseError("model not found", 404)
    memory = _memory(tmp_path, FakeMemory(error=error))

    with pytest.raises(DomainError) as raised:
        memory.find_similar(OFFER, limit=3)

    _assert_unreachable(raised.value, EMBEDDING_MODEL)
    assert raised.value.code != "model.not_installed"


def test_other_ollama_error_is_not_translated(tmp_path: Path) -> None:
    # CB-07: solo el 404 y los fallos de conexión son memoria no disponible.
    error = ollama.ResponseError("fallo interno", 500)
    memory = _memory(tmp_path, FakeMemory(error=error))

    with pytest.raises(ollama.ResponseError):
        memory.find_similar(OFFER, limit=3)


def test_unexpected_memory_error_is_not_translated(tmp_path: Path) -> None:
    # CB-07: una respuesta inesperada sube con su traza.
    memory = _memory(tmp_path, FakeMemory(error=RuntimeError("respuesta rara")))

    with pytest.raises(RuntimeError, match="respuesta rara"):
        memory.remembered_marks()


def _closed_url() -> str:
    """Una dirección de bucle local donde no escucha nadie."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def test_unreachable_qdrant_is_memory_unreachable_with_real_mem0(
    tmp_path: Path,
) -> None:
    # Escenario 9 y RNF-04: sin Qdrant, el adaptador dice «no disponible»
    # con la librería real, sin dobles.
    qdrant = _closed_url()
    memory = Mem0OfferMemory(
        qdrant_url=qdrant,
        ollama_base_url=_closed_url(),
        data_dir=tmp_path,
    )

    with pytest.raises(DomainError) as raised:
        memory.remembered_marks()

    _assert_unreachable(raised.value, qdrant)


def _capture_config(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, qdrant_url: str, ollama_url: str
) -> dict[str, Any]:
    """Configuración que el adaptador pasa a `mem0.Memory.from_config`."""
    import mem0

    captured: dict[str, Any] = {}

    def fake_from_config(config: dict[str, Any]) -> FakeMemory:
        captured.update(config)
        return FakeMemory()

    monkeypatch.setattr(mem0.Memory, "from_config", staticmethod(fake_from_config))
    Mem0OfferMemory(
        qdrant_url=qdrant_url, ollama_base_url=ollama_url, data_dir=tmp_path
    ).remembered_marks()
    return captured


def test_config_is_local_and_keeps_files_in_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # RNF-01, RNF-03 y RF-02: modelo fijo, sin LLM de inferencia y en data/.
    from mem0.utils.factory import EmbedderFactory

    original = EmbedderFactory.provider_to_class["ollama"]
    seen: dict[str, Any] = {}

    import mem0

    def fake_from_config(config: dict[str, Any]) -> FakeMemory:
        seen["embedder_class"] = EmbedderFactory.provider_to_class["ollama"]
        seen["telemetry"] = os.environ["MEM0_TELEMETRY"]
        seen["mem0_dir"] = os.environ["MEM0_DIR"]
        seen["config"] = config
        return FakeMemory()

    monkeypatch.setattr(mem0.Memory, "from_config", staticmethod(fake_from_config))
    Mem0OfferMemory(
        qdrant_url=QDRANT_URL, ollama_base_url=OLLAMA_URL, data_dir=tmp_path
    ).remembered_marks()

    config = seen["config"]
    assert seen["telemetry"] == "False"
    assert seen["mem0_dir"] == str(tmp_path)
    assert seen["embedder_class"] == _EMBEDDING_CLASS
    assert EmbedderFactory.provider_to_class["ollama"] == original
    assert (
        config["embedder"]["config"]["model"] == EMBEDDING_MODEL == "nomic-embed-text"
    )
    assert config["embedder"]["config"]["embedding_dims"] == EMBEDDING_DIMS == 768
    assert config["embedder"]["config"]["ollama_base_url"] == OLLAMA_URL
    assert config["llm"]["provider"] == "ollama"
    assert config["llm"]["config"]["ollama_base_url"] == OLLAMA_URL
    assert config["history_db_path"] == ":memory:"
    assert isinstance(config["vector_store"]["config"]["client"], QdrantClient)


def test_missing_optional_bm25_libraries_do_not_warn_when_marking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import mem0

    spacy = logging.getLogger("mem0.utils.spacy_models")
    qdrant = logging.getLogger("mem0.vector_stores.qdrant")

    class MemoryWithNotices(FakeMemory):
        def add(self, messages: str, **kwargs: Any) -> dict[str, Any]:
            spacy.warning(
                "Failed to load spaCy lemma model: spaCy is not installed. "
                "Install it with: pip install mem0ai[nlp]"
            )
            qdrant.warning(
                "fastembed not installed - BM25 keyword search disabled. "
                'Install it with: pip install "mem0ai[extras]"'
            )
            qdrant.warning("Aviso de prueba sobre la conexión a Qdrant")
            return super().add(messages, **kwargs)

    fake = MemoryWithNotices()
    monkeypatch.setattr(mem0.Memory, "from_config", staticmethod(lambda _config: fake))
    memory = Mem0OfferMemory(
        qdrant_url=QDRANT_URL, ollama_base_url=OLLAMA_URL, data_dir=tmp_path
    )
    with caplog.at_level(logging.WARNING):
        memory.remember(
            MarkedOffer(
                offer_id=OFFER.offer_id,
                title=OFFER.title,
                company=OFFER.company,
                location=OFFER.location,
                description=OFFER.description,
                mark=OfferMark.NOT_INTERESTED,
            )
        )

    assert memory.remembered_marks() == {OFFER.offer_id: OfferMark.NOT_INTERESTED}
    assert caplog.messages == ["Aviso de prueba sobre la conexión a Qdrant"]


def test_mem0_telemetry_is_off_in_a_fresh_process(tmp_path: Path) -> None:
    # RNF-01 y RNF-03 en un proceso nuevo: la telemetría de Mem0 nace apagada
    # y sus ficheros van a data/, no a la carpeta del usuario.
    home = tmp_path / "home"
    data = tmp_path / "data"
    home.mkdir()
    script = textwrap.dedent(
        """
        import os, sys
        from pathlib import Path
        from job_helper.domain import DomainError
        from job_helper.infrastructure.memory import Mem0OfferMemory

        memory = Mem0OfferMemory(
            qdrant_url=sys.argv[2], ollama_base_url=sys.argv[3], data_dir=Path(sys.argv[1])
        )
        try:
            memory.remembered_marks()
        except DomainError:
            pass
        import mem0.memory.telemetry as telemetry
        print(telemetry.MEM0_TELEMETRY)
        print(os.environ["MEM0_DIR"])
        """
    )
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"MEM0_TELEMETRY", "MEM0_DIR"}
    }
    env["HOME"] = str(home)

    result = subprocess.run(
        [sys.executable, "-c", script, str(data), _closed_url(), _closed_url()],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert result.returncode == 0, result.stderr[-2000:]
    telemetry_flag, mem0_dir = result.stdout.split()
    assert telemetry_flag == "False"
    assert mem0_dir == str(data)
    assert not (home / ".mem0").exists()


class _Server:
    """Servidor HTTP de bucle local que apunta todo lo que recibe."""

    def __init__(
        self, respond: Callable[[str], tuple[int, dict[str, str], bytes]]
    ) -> None:
        self.hits: list[str] = []
        hits = self.hits

        class Handler(http.server.BaseHTTPRequestHandler):
            def _serve(self) -> None:
                hits.append(self.path)
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                status, headers, body = respond(self.path)
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = _serve
            do_POST = _serve

            def log_message(self, *args: Any) -> None:
                return

        self._httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._httpd.server_port}"
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


def _ok(_path: str) -> tuple[int, dict[str, str], bytes]:
    return 200, {}, json.dumps(_ALL_OK).encode()


@pytest.fixture
def serve() -> Iterator[Callable[..., _Server]]:
    servers: list[_Server] = []

    def start(
        respond: Callable[[str], tuple[int, dict[str, str], bytes]] = _ok,
    ) -> _Server:
        server = _Server(respond)
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.close()


@pytest.fixture
def proxy_env(
    monkeypatch: pytest.MonkeyPatch, serve: Callable[..., _Server]
) -> _Server:
    """Un proxy de bucle local que, si se usara, recibiría las peticiones."""
    proxy = serve()
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.setenv(name, proxy.url)
        monkeypatch.setenv(name.lower(), proxy.url)
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    return proxy


def test_embedding_goes_straight_to_ollama_not_through_proxy(
    proxy_env: _Server, serve: Callable[..., _Server]
) -> None:
    # RNF-02: las peticiones de embeddings no usan los proxies del entorno.
    from mem0.configs.embeddings.base import BaseEmbedderConfig

    from job_helper.infrastructure.memory.ollama_embedding import LocalOllamaEmbedding

    ollama_server = serve()
    embedder = LocalOllamaEmbedding(
        BaseEmbedderConfig(
            model=EMBEDDING_MODEL,
            embedding_dims=EMBEDDING_DIMS,
            ollama_base_url=ollama_server.url,
        )
    )

    vector = embedder.embed("texto de prueba")

    assert len(vector) == EMBEDDING_DIMS
    assert ollama_server.hits == ["/api/embed"]
    assert proxy_env.hits == []


def test_embedding_does_not_follow_redirects(
    proxy_env: _Server, serve: Callable[..., _Server]
) -> None:
    # RNF-02: una redirección no lleva el texto a otra dirección.
    from mem0.configs.embeddings.base import BaseEmbedderConfig

    from job_helper.infrastructure.memory.ollama_embedding import LocalOllamaEmbedding

    elsewhere = serve()

    def redirect(_path: str) -> tuple[int, dict[str, str], bytes]:
        return 307, {"Location": f"{elsewhere.url}/api/embed"}, b"{}"

    ollama_server = serve(redirect)
    embedder = LocalOllamaEmbedding(
        BaseEmbedderConfig(
            model=EMBEDDING_MODEL,
            embedding_dims=EMBEDDING_DIMS,
            ollama_base_url=ollama_server.url,
        )
    )

    with pytest.raises(ollama.ResponseError):
        embedder.embed("texto de prueba")

    assert ollama_server.hits == ["/api/embed"]
    assert elsewhere.hits == []
    assert proxy_env.hits == []


def test_embedding_creation_does_not_list_or_pull_model(
    serve: Callable[..., _Server],
) -> None:
    # CB-02 y RNF-01: crear el embedder no pregunta ni descarga el modelo.
    from mem0.configs.embeddings.base import BaseEmbedderConfig

    from job_helper.infrastructure.memory.ollama_embedding import LocalOllamaEmbedding

    ollama_server = serve()

    LocalOllamaEmbedding(
        BaseEmbedderConfig(
            model=EMBEDDING_MODEL,
            embedding_dims=EMBEDDING_DIMS,
            ollama_base_url=ollama_server.url,
        )
    )

    assert ollama_server.hits == []


def test_qdrant_client_ignores_proxies_and_redirects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    proxy_env: _Server,
    serve: Callable[..., _Server],
) -> None:
    # RNF-01 y RNF-02 en el cliente de Qdrant: ni proxy ni redirección.
    elsewhere = serve()

    def redirect(_path: str) -> tuple[int, dict[str, str], bytes]:
        return 307, {"Location": f"{elsewhere.url}/collections"}, b"{}"

    qdrant_server = serve(redirect)
    captured = _capture_config(
        monkeypatch, tmp_path, qdrant_url=qdrant_server.url, ollama_url=OLLAMA_URL
    )
    client = captured["vector_store"]["config"]["client"]

    with pytest.raises(UnexpectedResponse):
        client.get_collections()

    assert qdrant_server.hits
    assert elsewhere.hits == []
    assert proxy_env.hits == []
