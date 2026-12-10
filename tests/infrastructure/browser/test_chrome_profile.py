"""Apertura de Chrome con el perfil: bloqueo de otra instancia; ni Chrome ni LinkedIn."""

import asyncio
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError

from job_helper.domain import DomainError, Kind, fail
from job_helper.infrastructure.browser.chrome_profile import (
    PROFILE_LOCK_NAME,
    open_chrome_context,
    run_outside_event_loop,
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


def _running_loop_in_this_thread() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def test_run_outside_event_loop_runs_in_the_caller_thread_without_loop() -> None:
    # Escenario 3: sin bucle en marcha, `work` corre en el hilo que llama.
    caller = threading.get_ident()
    seen: list[int] = []

    def work() -> str:
        seen.append(threading.get_ident())
        return "resultado"

    assert run_outside_event_loop(work) == "resultado"
    assert seen == [caller]


def test_run_outside_event_loop_runs_work_without_loop_in_its_thread() -> None:
    # Escenario 3: el hilo que llama no tiene bucle y `work` tampoco lo tiene.
    assert not _running_loop_in_this_thread()
    flags: list[bool] = []

    run_outside_event_loop(lambda: flags.append(_running_loop_in_this_thread()))

    assert flags == [False]


def test_run_outside_event_loop_raises_the_work_error() -> None:
    # Escenario 2: con un bucle en marcha, el error de `work` sube sin envolver.
    launch_error = PlaywrightError("Chrome no arrancó")

    def work() -> None:
        fail("browser", "in_use", source="perfil", cause=launch_error)

    async def call_inside_loop() -> None:
        run_outside_event_loop(work)

    with pytest.raises(DomainError) as raised:
        asyncio.run(call_inside_loop())

    error = raised.value
    assert error.code == "browser.in_use"
    assert error.kind is Kind.CONFLICT
    assert error.source == "perfil"
    assert error.__cause__ is launch_error


def test_run_outside_event_loop_lets_playwright_errors_through() -> None:
    # Escenario 2: un error de Playwright sube tal cual, también con bucle en marcha.
    playwright_error = PlaywrightError("fallo de red")

    def work() -> None:
        raise playwright_error

    async def call_inside_loop() -> None:
        run_outside_event_loop(work)

    with pytest.raises(PlaywrightError) as raised:
        asyncio.run(call_inside_loop())

    assert raised.value is playwright_error


def test_run_outside_event_loop_returns_the_result_inside_a_loop() -> None:
    # Escenario 1: con bucle en marcha, `work` no lo ve y su resultado llega igual.
    flags: list[bool] = []

    def work() -> int:
        flags.append(_running_loop_in_this_thread())
        return 7

    async def call_inside_loop() -> int:
        return run_outside_event_loop(work)

    assert asyncio.run(call_inside_loop()) == 7
    assert flags == [False]


def test_run_outside_event_loop_waits_for_work_before_returning() -> None:
    # CB-01 y RNF-02: el hilo de trabajo termina antes de devolver.
    workers: list[threading.Thread] = []

    def work() -> None:
        workers.append(threading.current_thread())

    async def call_inside_loop() -> None:
        run_outside_event_loop(work)
        assert not workers[0].is_alive()

    asyncio.run(call_inside_loop())
    assert len(workers) == 1
