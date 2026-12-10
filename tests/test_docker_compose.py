"""`docker-compose.yml`: un único servicio, Qdrant, solo en este ordenador."""

import re
from pathlib import Path

import yaml

from job_helper import composition

COMPOSE = Path(__file__).resolve().parents[1] / "docker-compose.yml"


def _compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def _service() -> dict:
    services = _compose()["services"]
    assert list(services) == ["qdrant"]
    return services["qdrant"]


def test_compose_runs_only_local_qdrant() -> None:
    # Escenario 11 y RF-11
    compose = _compose()
    service = _service()

    assert compose["name"] == "job-helper"
    assert service["container_name"] == "job-helper-qdrant"

    # Etiqueta exacta de versión; el digest, si lo hay, va detrás.
    assert re.fullmatch(
        r"qdrant/qdrant:v\d+\.\d+\.\d+(@sha256:[0-9a-f]{64})?", service["image"]
    )
    # El 6334 del ordenador no choca con el Qdrant de otro proyecto en el 6333.
    assert service["ports"] == ["127.0.0.1:6334:6333"]
    assert service["volumes"] == ["./data/qdrant:/qdrant/storage"]
    assert service["environment"]["QDRANT__TELEMETRY_DISABLED"] == "true"


def test_published_port_matches_qdrant_url() -> None:
    # Escenario 11 y RF-11: la raíz de composición usa el puerto publicado.
    host_ip, host_port, _ = _service()["ports"][0].split(":")

    assert host_ip == "127.0.0.1"
    assert composition.QDRANT_URL == f"http://{host_ip}:{host_port}"
