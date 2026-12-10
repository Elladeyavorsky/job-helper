"""Embeddings de Mem0 con un cliente de Ollama que no sale de su dirección.

Se importa solo después de fijar el entorno de Mem0 (`MEM0_TELEMETRY` y
`MEM0_DIR`): importar `mem0` lee ese entorno.
"""

import httpx
import ollama
from mem0.configs.embeddings.base import BaseEmbedderConfig
from mem0.embeddings.base import EmbeddingBase
from mem0.embeddings.ollama import OllamaEmbedding

# Segundos para conectar y, en lo demás, de cada espera sin recibir datos.
_TIMEOUT = httpx.Timeout(60, connect=10)


class LocalOllamaEmbedding(OllamaEmbedding):
    """El embedder `ollama` de Mem0 sin descargas ni proxies del entorno.

    El de Mem0 descarga el modelo al crearse si no está, y su cliente usa los
    proxies del entorno y sigue redirecciones. Este no descarga nada: un modelo
    que falta falla al calcular el embedding.
    """

    def __init__(self, config: BaseEmbedderConfig | None = None) -> None:
        # Se salta el constructor de `OllamaEmbedding`, que lista y descarga.
        EmbeddingBase.__init__(self, config)
        self.client = ollama.Client(
            host=self.config.ollama_base_url,
            trust_env=False,
            follow_redirects=False,
            timeout=_TIMEOUT,
        )
