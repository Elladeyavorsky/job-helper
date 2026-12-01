"""El paquete job_helper, sus capas y sus adaptadores se importan."""

import importlib

import pytest


@pytest.mark.parametrize(
    "module_name",
    [
        "job_helper",
        "job_helper.application",
        "job_helper.domain",
        "job_helper.infrastructure",
        "job_helper.infrastructure.browser",
        "job_helper.infrastructure.ai",
        "job_helper.infrastructure.storage",
        "job_helper.composition",
    ],
)
def test_module_imports(module_name: str) -> None:
    importlib.import_module(module_name)
