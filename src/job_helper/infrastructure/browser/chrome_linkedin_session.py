"""Sesión de LinkedIn en Google Chrome con un perfil persistente."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from job_helper.application import LinkedInSession
from job_helper.domain import fail

_LOGIN_URL = "https://www.linkedin.com/login"
_FEED_URL = "https://www.linkedin.com/feed/"
_LINKEDIN_HOST = "linkedin.com"
# Rutas a las que LinkedIn redirige cuando no hay sesión.
_LOGIN_PATHS = ("/login", "/uas/login", "/authwall")


class ChromeLinkedInSession(LinkedInSession):
    """Abre Chrome con ventana y el perfil recibido; no lee campos ni cookies."""

    def __init__(
        self,
        profile_path: Path,
        *,
        playwright_factory: Callable[[], Any] = sync_playwright,
    ) -> None:
        self._profile_path = profile_path
        self._playwright_factory = playwright_factory

    def log_in(self) -> None:
        with self._open() as context:
            page = context.new_page()
            page.goto(_LOGIN_URL)
            context.wait_for_event("close", timeout=0)

    def check(self) -> None:
        with self._open() as context:
            page = context.new_page()
            page.goto(_FEED_URL)
            if _is_login_page(page.url):
                fail("linkedin", "session", source=_LINKEDIN_HOST)

    @contextmanager
    def _open(self) -> Iterator[Any]:
        with self._playwright_factory() as playwright:
            context = playwright.chromium.launch_persistent_context(
                str(self._profile_path), channel="chrome", headless=False
            )
            try:
                yield context
            finally:
                context.close()


def _is_login_page(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    on_linkedin = host == _LINKEDIN_HOST or host.endswith("." + _LINKEDIN_HOST)
    return on_linkedin and parsed.path.startswith(_LOGIN_PATHS)
