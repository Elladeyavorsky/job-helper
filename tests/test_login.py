"""Comando `job_helper.login` con un caso de uso simulado; ni Chrome ni LinkedIn."""

import ast
from pathlib import Path

import pytest

from job_helper import login
from job_helper.application import DomainError
from job_helper.domain import fail

LOGIN_PATH = Path(login.__file__)


class FakeLogIn:
    def __init__(self, error: Exception | None = None) -> None:
        self._error = error
        self.calls = 0

    def execute(self) -> None:
        self.calls += 1
        if self._error is not None:
            raise self._error


def use_case_with(monkeypatch: pytest.MonkeyPatch, use_case: FakeLogIn) -> None:
    monkeypatch.setattr(login, "build_log_in_to_linkedin", lambda: use_case)


def test_main_returns_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Escenario 6
    use_case = FakeLogIn()
    use_case_with(monkeypatch, use_case)

    assert login.main() == 0
    assert use_case.calls == 1
    assert capsys.readouterr().err == ""


def test_main_reports_domain_error_without_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Escenario 6 y RF-06
    with pytest.raises(DomainError) as caught:
        fail("linkedin", "session", source="linkedin.com")
    expected = str(caught.value)
    use_case_with(monkeypatch, FakeLogIn(error=caught.value))

    code = login.main()

    captured = capsys.readouterr()
    assert code != 0
    assert captured.err.strip() == expected
    assert "Traceback" not in captured.err
    assert "linkedin.session" in captured.err


def test_main_lets_technical_errors_through(monkeypatch: pytest.MonkeyPatch) -> None:
    # RNF-05: un fallo técnico no se traduce a DomainError.
    use_case_with(monkeypatch, FakeLogIn(error=RuntimeError("Chrome no instalado")))

    with pytest.raises(RuntimeError, match="Chrome no instalado"):
        login.main()


def test_login_imports_only_application_and_composition() -> None:
    # RNF-04
    tree = ast.parse(LOGIN_PATH.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module)

    project_modules = {name for name in modules if name.split(".")[0] == "job_helper"}

    assert project_modules == {"job_helper.application", "job_helper.composition"}
