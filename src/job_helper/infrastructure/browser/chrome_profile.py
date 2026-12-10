"""Apertura de Chrome con el perfil persistente y reconocimiento de la página de login."""

import asyncio
import os
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import Error as PlaywrightError

from job_helper.domain import fail
from job_helper.infrastructure.browser.linkedin_selectors import (
    LINKEDIN_HOST,
    LOGIN_PATHS,
)

# Entrada que Chrome deja en el perfil mientras una instancia lo usa.
PROFILE_LOCK_NAME = "SingletonLock"


def run_outside_event_loop[T](work: Callable[[], T]) -> T:
    """Ejecuta `work` en un hilo sin bucle de asyncio en marcha y devuelve su resultado.

    `sync_playwright` falla en un hilo con un bucle de asyncio en marcha, como el
    kernel de Jupyter. Sin bucle, `work` se ejecuta en el hilo que llama. Con
    bucle, se ejecuta en un hilo de trabajo propio de esta llamada; sus
    excepciones suben sin envolver. El hilo termina antes de devolver, también
    si la espera se interrumpe: la interrupción sube cuando `work` ha terminado.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return work()
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        return executor.submit(work).result()
    finally:
        executor.shutdown(wait=True)


@contextmanager
def open_chrome_context(
    profile_path: Path, playwright_factory: Callable[[], Any]
) -> Iterator[Any]:
    """Chrome con ventana y el perfil recibido; el contexto se cierra siempre.

    Si Chrome no arranca y el perfil tiene el bloqueo de otra instancia, lanza
    `browser.in_use`; cualquier otro fallo al arrancar sube sin traducir.
    """
    with playwright_factory() as playwright:
        try:
            context = playwright.chromium.launch_persistent_context(
                str(profile_path), channel="chrome", headless=False
            )
        except PlaywrightError as error:
            if os.path.lexists(profile_path / PROFILE_LOCK_NAME):
                fail("browser", "in_use", source=str(profile_path), cause=error)
            raise
        try:
            yield context
        finally:
            context.close()


def is_login_page(url: str) -> bool:
    """Si la URL es una página de login o `authwall` de LinkedIn."""
    parsed = urlparse(url)
    host = parsed.hostname or ""
    on_linkedin = host == LINKEDIN_HOST or host.endswith("." + LINKEDIN_HOST)
    return on_linkedin and parsed.path.startswith(LOGIN_PATHS)
