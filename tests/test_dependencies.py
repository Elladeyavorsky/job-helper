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


@pytest.mark.parametrize(
    "name", ["langchain-core", "langchain-ollama", "ollama", "httpx", "langsmith"]
)
def test_langchain_and_ollama_are_runtime_dependencies(name: str) -> None:
    # Escenario 18
    assert name in _names(PYPROJECT["project"]["dependencies"])
    assert name not in _names(PYPROJECT["dependency-groups"]["dev"])


def test_contract_keeps_ollama_in_ai_adapter() -> None:
    # Escenario 18 y RNF-01
    [contract] = [
        contract
        for contract in PYPROJECT["tool"]["importlinter"]["contracts"]
        if "ollama" in contract.get("forbidden_modules", ())
    ]

    assert contract["type"] == "forbidden"
    assert contract["source_modules"] == ["job_helper"]
    assert {"langchain_core", "langchain_ollama"} <= set(contract["forbidden_modules"])
    assert {
        entry for entry in contract["ignore_imports"] if entry.endswith(" -> ollama")
    } == {
        "job_helper.infrastructure.ai -> ollama",
        "job_helper.infrastructure.ai.** -> ollama",
    }


def test_contract_keeps_libraries_out_of_inner_layers() -> None:
    contracts = PYPROJECT["tool"]["importlinter"]["contracts"]

    assert any(
        contract["type"] == "forbidden"
        and set(contract["source_modules"])
        == {"job_helper.domain", "job_helper.application"}
        and set(contract["forbidden_modules"]) == {"yaml", "pydantic"}
        for contract in contracts
    )
