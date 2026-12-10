"""Apertura de Chrome con el perfil: bloqueo de otra instancia; ni Chrome ni LinkedIn."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError

from job_helper.domain import DomainError, Kind
from job_helper.infrastructure.browser.chrome_profile import (
    PROFILE_LOCK_NAME,
    open_chrome_context,
)


class FakeContext:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FailingPlaywright:
    """Hace de `sync_playwright()`: Chrome no arranca y lanza `error`."""

    def __init__(self, error: BaseException) -> None:
        self.error = error
        self.launches: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.chromium = self

    def launch_persistent_context(self, *args: Any, **kwargs: Any) -> FakeContext:
        self.launches.append((args, kwargs))
        raise self.error


class SucceedingPlaywright(FailingPlaywright):
    def __init__(self) -> None:
        super().__init__(error=PlaywrightError("no debería usarse"))
        self.context = FakeContext()

    def launch_persistent_context(self, *args: Any, **kwargs: Any) -> FakeContext:
        self.launches.append((args, kwargs))
        return self.context


def factory_for(playwright: FailingPlaywright) -> Any:
    @contextmanager
    def sync_playwright() -> Iterator[FailingPlaywright]:
        yield playwright

    return sync_playwright


@pytest.mark.parametrize("lock_kind", ["file", "dangling_symlink"])
def test_locked_profile_raises_in_use(tmp_path: Path, lock_kind: str) -> None:
    # El bloqueo de Chrome puede ser un enlace simbólico que apunta a nada.
    profile = tmp_path / "perfil"
    profile.mkdir()
    lock = profile / PROFILE_LOCK_NAME
    if lock_kind == "file":
        lock.write_text("PID-no-visible")
    else:
        lock.symlink_to(tmp_path / "inexistente")
    launch_error = PlaywrightError("Chrome no arrancó")
    playwright = FailingPlaywright(launch_error)

    with (
        pytest.raises(DomainError) as raised,
        open_chrome_context(profile, factory_for(playwright)),
    ):
        pass

    error = raised.value
    assert error.code == "browser.in_use"
    assert error.kind is Kind.CONFLICT
    assert error.source == str(profile)
    assert error.__cause__ is launch_error
    assert str(profile) in str(error)
    assert "PID-no-visible" not in str(error)
    assert len(playwright.launches) == 1


def test_launch_error_without_lock_is_not_translated(tmp_path: Path) -> None:
    profile = tmp_path / "perfil"
    profile.mkdir()
    launch_error = PlaywrightError("Chrome no está instalado")
    playwright = FailingPlaywright(launch_error)

    with (
        pytest.raises(PlaywrightError) as raised,
        open_chrome_context(profile, factory_for(playwright)),
    ):
        pass

    assert raised.value is launch_error
    assert not isinstance(raised.value, DomainError)


def test_successful_launch_ignores_the_lock_and_closes_the_context(
    tmp_path: Path,
) -> None:
    # CB-04: un bloqueo que quedó de un Chrome cerrado mal no cambia nada si Chrome arranca.
    profile = tmp_path / "perfil"
    profile.mkdir()
    (profile / PROFILE_LOCK_NAME).write_text("restos")
    playwright = SucceedingPlaywright()

    with open_chrome_context(profile, factory_for(playwright)) as context:
        assert context is playwright.context
        assert not playwright.context.closed

    assert playwright.context.closed
    args, kwargs = playwright.launches[0]
    assert args == (str(profile),)
    assert kwargs == {"channel": "chrome", "headless": False}
