"""Adaptador ChromeLinkedInSession con un navegador simulado; ni Chrome ni LinkedIn."""

import asyncio
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError

from job_helper.domain import DomainError, Kind
from job_helper.infrastructure.browser import ChromeLinkedInSession

FEED = "https://www.linkedin.com/feed/"
LOGIN = "https://www.linkedin.com/login"


class FakePage:
    """Página simulada: `goto` cambia la URL según la redirección configurada."""

    def __init__(self, redirects: dict[str, str]) -> None:
        self._redirects = redirects
        self.url = "about:blank"
        self.visited: list[str] = []

    def goto(self, url: str) -> None:
        self.visited.append(url)
        self.url = self._redirects.get(url, url)


class FakeContext:
    def __init__(
        self, redirects: dict[str, str], *, fail_on: str | None = None
    ) -> None:
        self._redirects = redirects
        self._fail_on = fail_on
        self.pages: list[FakePage] = []
        self.waits: list[tuple[str, Any]] = []
        self.closed = False

    def new_page(self) -> FakePage:
        page = FakePage(self._redirects)
        if self._fail_on is not None:
            fail_on = self._fail_on

            def goto_or_fail(url: str, _page: FakePage = page) -> None:
                _page.visited.append(url)
                raise TimeoutError(fail_on)

            page.goto = goto_or_fail  # type: ignore[method-assign]
        self.pages.append(page)
        return page

    def wait_for_event(self, event: str, *, timeout: float | None = None) -> None:
        self.waits.append((event, timeout))

    def close(self) -> None:
        self.closed = True


class FakePlaywright:
    def __init__(self, context: FakeContext) -> None:
        self.context = context
        self.launches: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.chromium = self

    def launch_persistent_context(self, *args: Any, **kwargs: Any) -> FakeContext:
        self.launches.append((args, kwargs))
        return self.context


class FakeBrowser:
    """Hace de `sync_playwright()`: el context manager entrega un FakePlaywright."""

    def __init__(self, context: FakeContext) -> None:
        self.playwright = FakePlaywright(context)
        self.exited = False

    def __call__(self) -> "FakeBrowser":
        return self

    def __enter__(self) -> FakePlaywright:
        return self.playwright

    def __exit__(self, *exc_info: object) -> None:
        self.exited = True


class LoopSensitiveBrowser(FakeBrowser):
    """Como `sync_playwright()`: falla si el hilo que lo abre tiene un bucle en marcha."""

    def __enter__(self) -> FakePlaywright:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return super().__enter__()
        raise PlaywrightError(
            "It looks like you are using Playwright Sync API inside the asyncio loop."
        )


def _session(
    tmp_path: Path, context: FakeContext
) -> tuple[ChromeLinkedInSession, FakeBrowser, Path]:
    browser = FakeBrowser(context)
    profile = tmp_path / "chrome-profile"
    session = ChromeLinkedInSession(profile, playwright_factory=browser)
    return session, browser, profile


def test_check_passes_when_feed_loads(tmp_path: Path) -> None:
    context = FakeContext({})
    session, browser, _ = _session(tmp_path, context)

    session.check()

    assert context.pages[0].visited == [FEED]
    assert context.closed
    assert browser.exited


@pytest.mark.parametrize(
    "redirect",
    [
        LOGIN,
        "https://www.linkedin.com/uas/login?session_redirect=x",
        "https://www.linkedin.com/authwall?trk=x",
    ],
)
def test_check_raises_session_error_on_login_redirect(
    tmp_path: Path, redirect: str
) -> None:
    context = FakeContext({FEED: redirect})
    session, _, _ = _session(tmp_path, context)

    with pytest.raises(DomainError) as raised:
        session.check()

    error = raised.value
    assert error.code == "linkedin.session"
    assert error.kind is Kind.UNAVAILABLE
    assert context.pages[0].visited == [FEED]
    assert LOGIN not in context.pages[0].visited
    assert context.closed


def test_check_does_not_treat_a_checkpoint_as_a_session_error(tmp_path: Path) -> None:
    # CB-02: el captcha y la verificación quedan para los pasos de lectura.
    context = FakeContext({FEED: "https://www.linkedin.com/checkpoint/challenge"})
    session, _, _ = _session(tmp_path, context)

    session.check()

    assert context.closed


def test_check_lets_playwright_errors_through(tmp_path: Path) -> None:
    # CB-03: un fallo de red o de tiempo de espera no se confunde con una sesión caída.
    context = FakeContext({}, fail_on=FEED)
    session, _, _ = _session(tmp_path, context)

    with pytest.raises(TimeoutError):
        session.check()

    assert context.closed


def test_launches_installed_chrome_with_window_and_profile(tmp_path: Path) -> None:
    context = FakeContext({})
    session, browser, profile = _session(tmp_path, context)

    session.check()
    session.log_in()

    assert len(browser.playwright.launches) == 2
    for args, kwargs in browser.playwright.launches:
        assert args == (str(profile),)
        assert kwargs == {"channel": "chrome", "headless": False}


def test_log_in_opens_login_and_waits_for_close(tmp_path: Path) -> None:
    context = FakeContext({})
    session, browser, _ = _session(tmp_path, context)

    session.log_in()

    assert context.pages[0].visited == [LOGIN]
    assert context.waits == [("close", 0)]
    assert context.closed
    assert browser.exited


def test_log_in_does_not_read_the_page(tmp_path: Path) -> None:
    # Escenario 4: la página simulada solo define `goto`; cualquier lectura de campos fallaría.
    context = FakeContext({})
    session, _, _ = _session(tmp_path, context)

    session.log_in()

    assert set(vars(context.pages[0])) == {"_redirects", "url", "visited"}


def test_closes_the_browser_when_check_fails(tmp_path: Path) -> None:
    # CB-06: el navegador se cierra aunque la comprobación lance un error.
    context = FakeContext({FEED: LOGIN})
    session, browser, _ = _session(tmp_path, context)

    with pytest.raises(DomainError):
        session.check()

    assert context.closed
    assert browser.exited


def test_profile_directory_is_kept(tmp_path: Path) -> None:
    profile = tmp_path / "chrome-profile"
    profile.mkdir()
    (profile / "Cookies").write_text("dato", encoding="utf-8")
    context = FakeContext({FEED: LOGIN})
    browser = FakeBrowser(context)
    session = ChromeLinkedInSession(profile, playwright_factory=browser)

    with pytest.raises(DomainError):
        session.check()
    session.log_in()

    assert (profile / "Cookies").read_text(encoding="utf-8") == "dato"


def test_check_and_log_in_work_inside_an_event_loop(tmp_path: Path) -> None:
    # Escenario 1: con un bucle en marcha, check y log_in terminan igual que fuera.
    context = FakeContext({})
    browser = LoopSensitiveBrowser(context)
    session = ChromeLinkedInSession(
        tmp_path / "chrome-profile", playwright_factory=browser
    )

    async def call_inside_loop() -> None:
        session.check()
        session.log_in()

    asyncio.run(call_inside_loop())

    assert context.pages[0].visited == [FEED]
    assert context.pages[1].visited == [LOGIN]
    assert context.waits == [("close", 0)]
    assert len(browser.playwright.launches) == 2
    assert context.closed
    assert browser.exited


def test_check_raises_session_error_inside_an_event_loop(tmp_path: Path) -> None:
    # Escenario 2: el DomainError de la comprobación sube con su código con bucle en marcha.
    context = FakeContext({FEED: LOGIN})
    browser = LoopSensitiveBrowser(context)
    session = ChromeLinkedInSession(
        tmp_path / "chrome-profile", playwright_factory=browser
    )

    async def call_inside_loop() -> None:
        session.check()

    with pytest.raises(DomainError) as raised:
        asyncio.run(call_inside_loop())

    assert raised.value.code == "linkedin.session"
    assert raised.value.kind is Kind.UNAVAILABLE
    assert context.closed
    assert browser.exited
