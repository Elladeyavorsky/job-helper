"""Sesión de LinkedIn en Google Chrome con un perfil persistente."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from job_helper.application import LinkedInSession
from job_helper.domain import fail
from job_helper.infrastructure.browser.chrome_profile import (
    is_login_page,
    observe_linkedin_risk,
    open_chrome_context,
    run_outside_event_loop,
)
from job_helper.infrastructure.browser.linkedin_selectors import FEED_URL, LINKEDIN_HOST

_LOGIN_URL = "https://www.linkedin.com/login"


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
        self._reading_page: ContextVar[Any] = ContextVar("reading_page", default=None)

    def log_in(self) -> None:
        run_outside_event_loop(self._log_in)

    def check(self) -> None:
        page = self._reading_page.get()
        if page is None:
            run_outside_event_loop(self._check)
        else:
            try:
                page.goto(FEED_URL, wait_until="domcontentloaded")
            finally:
                observe_linkedin_risk(page)

    @contextmanager
    def use_page(self, page: Any) -> Iterator[None]:
        """Durante la lectura, la sesión se comprueba en la página del tablero."""
        token = self._reading_page.set(page)
        try:
            yield
        finally:
            self._reading_page.reset(token)

    def _log_in(self) -> None:
        with open_chrome_context(
            self._profile_path, self._playwright_factory
        ) as context:
            page = context.new_page()
            page.goto(_LOGIN_URL)
            context.wait_for_event("close", timeout=0)

    def _check(self) -> None:
        with open_chrome_context(
            self._profile_path, self._playwright_factory
        ) as context:
            page = context.new_page()
            page.goto(FEED_URL)
            if is_login_page(page.url):
                fail("linkedin", "session", source=LINKEDIN_HOST)
