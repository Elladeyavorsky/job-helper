"""Dependencias declaradas y contrato de fronteras en pyproject.toml."""

import re
import tomllib
from pathlib import Path

import pytest

PYPROJECT = tomllib.loads(
    (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
)


def _names(requirements: list[str]) -> set[str]:
    return {re.match(r"[A-Za-z0-9_.-]+", item).group().lower() for item in requirements}


def test_pyyaml_is_runtime_dependency() -> None:
    assert "pyyaml" in _names(PYPROJECT["project"]["dependencies"])
    assert "pyyaml" not in _names(PYPROJECT["dependency-groups"]["dev"])


@pytest.mark.parametrize("name", ["ollama", "httpx"])
def test_memory_clients_are_runtime_dependencies(name: str) -> None:
    assert name in _names(PYPROJECT["project"]["dependencies"])
    assert name not in _names(PYPROJECT["dependency-groups"]["dev"])


def test_scoring_packages_are_absent_from_dependencies() -> None:
    names = _names(
        PYPROJECT["project"]["dependencies"] + PYPROJECT["dependency-groups"]["dev"]
    )
    assert names.isdisjoint({"langchain-core", "langchain-ollama", "langsmith"})


def test_python_dotenv_is_runtime_dependency() -> None:
    # Escenario 12 y RNF-01
    assert "python-dotenv" in _names(PYPROJECT["project"]["dependencies"])
    assert "python-dotenv" not in _names(PYPROJECT["dependency-groups"]["dev"])


def test_package_does_not_import_dotenv() -> None:
    # RNF-01: solo el notebook lee `.env`.
    package = Path(__file__).resolve().parents[1] / "src" / "job_helper"
    pattern = re.compile(r"^\s*(from|import)\s+dotenv\b", re.MULTILINE)

    assert [
        path.name
        for path in package.rglob("*.py")
        if pattern.search(path.read_text(encoding="utf-8"))
    ] == []


def test_contract_keeps_ollama_in_memory_adapter() -> None:
    # Escenario 18 y RNF-01
    [contract] = [
        contract
        for contract in PYPROJECT["tool"]["importlinter"]["contracts"]
        if "ollama" in contract.get("forbidden_modules", ())
    ]

    assert contract["type"] == "forbidden"
    assert contract["source_modules"] == ["job_helper"]
    assert {
        entry for entry in contract["ignore_imports"] if entry.endswith(" -> ollama")
    } == {
        "job_helper.infrastructure.memory -> ollama",
        "job_helper.infrastructure.memory.** -> ollama",
    }


def test_contract_forbids_langchain_imports() -> None:
    contracts = PYPROJECT["tool"]["importlinter"]["contracts"]
    assert any(
        contract["type"] == "forbidden"
        and contract["source_modules"] == ["job_helper"]
        and {"langchain", "langchain_core", "langchain_ollama", "langsmith"}
        <= set(contract.get("forbidden_modules", ()))
        and not contract.get("ignore_imports")
        for contract in contracts
    )


def test_contract_keeps_memory_libraries_in_memory_adapter() -> None:
    # Escenario 12 y RNF-05
    [contract] = [
        contract
        for contract in PYPROJECT["tool"]["importlinter"]["contracts"]
        if {"mem0", "qdrant_client"} <= set(contract.get("forbidden_modules", ()))
    ]

    assert contract["type"] == "forbidden"
    assert contract["source_modules"] == ["job_helper"]
    assert set(contract["forbidden_modules"]) == {"mem0", "qdrant_client"}
    assert set(contract["ignore_imports"]) == {
        "job_helper.infrastructure.memory -> mem0",
        "job_helper.infrastructure.memory -> qdrant_client",
        "job_helper.infrastructure.memory.** -> mem0",
        "job_helper.infrastructure.memory.** -> qdrant_client",
    }


def test_memory_libraries_are_runtime_dependencies() -> None:
    # RF-02 y RNF-06: Mem0 y el cliente de Qdrant son dependencias de ejecución.
    for name in ("mem0ai", "qdrant-client"):
        assert name in _names(PYPROJECT["project"]["dependencies"])
        assert name not in _names(PYPROJECT["dependency-groups"]["dev"])


def test_contract_keeps_libraries_out_of_inner_layers() -> None:
    contracts = PYPROJECT["tool"]["importlinter"]["contracts"]

    assert any(
        contract["type"] == "forbidden"
        and set(contract["source_modules"])
        == {"job_helper.domain", "job_helper.application"}
        and set(contract["forbidden_modules"]) == {"yaml", "pydantic", "sqlite3"}
        for contract in contracts
    )


def test_only_storage_imports_sqlite3() -> None:
    # RNF-02
    package = Path(__file__).resolve().parents[1] / "src" / "job_helper"
    pattern = re.compile(r"^\s*(from|import)\s+sqlite3\b", re.MULTILINE)

    assert [
        path.relative_to(package).as_posix()
        for path in package.rglob("*.py")
        if pattern.search(path.read_text(encoding="utf-8"))
    ] == ["infrastructure/storage/sqlite_offer_store.py"]
