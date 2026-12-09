"""Apertura de Chrome con el perfil persistente y reconocimiento de la página de login."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from job_helper.infrastructure.browser.linkedin_selectors import (
    LINKEDIN_HOST,
    LOGIN_PATHS,
)


@contextmanager
def open_chrome_context(
    profile_path: Path, playwright_factory: Callable[[], Any]
) -> Iterator[Any]:
    """Chrome con ventana y el perfil recibido; el contexto se cierra siempre."""
    with playwright_factory() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(profile_path), channel="chrome", headless=False
        )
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
