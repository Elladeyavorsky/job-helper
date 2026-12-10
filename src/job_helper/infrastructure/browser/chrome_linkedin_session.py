"""Sesión de LinkedIn en Google Chrome con un perfil persistente."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from job_helper.application import LinkedInSession
from job_helper.domain import fail
from job_helper.infrastructure.browser.chrome_profile import (
    is_login_page,
    open_chrome_context,
    run_outside_event_loop,
)
from job_helper.infrastructure.browser.linkedin_selectors import LINKEDIN_HOST

_LOGIN_URL = "https://www.linkedin.com/login"
_FEED_URL = "https://www.linkedin.com/feed/"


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
        run_outside_event_loop(self._log_in)

    def check(self) -> None:
        run_outside_event_loop(self._check)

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
            page.goto(_FEED_URL)
            if is_login_page(page.url):
                fail("linkedin", "session", source=LINKEDIN_HOST)
