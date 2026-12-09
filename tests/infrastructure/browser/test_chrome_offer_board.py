"""Adaptador ChromeOfferBoard con un navegador simulado; ni Chrome ni LinkedIn."""

import time
from pathlib import Path
from typing import Any

import pytest

from job_helper.domain import DomainError, Kind, Modality, OfferCard, SearchQuery
from job_helper.infrastructure.browser import ChromeLinkedInSession, ChromeOfferBoard
from job_helper.infrastructure.browser.linkedin_search_url import search_url
from job_helper.infrastructure.browser.linkedin_selectors import (
    CAPTCHA_SELECTOR,
    CARD_ID_ATTRIBUTES,
    CARD_SELECTOR,
    COMPANY_SELECTOR,
    LOCATION_SELECTOR,
    TITLE_SELECTOR,
)

QUERY = SearchQuery(
    role="ingeniero de datos",
    location="Madrid, España",
    modality=Modality.REMOTE,
    posted_within="r86400",
)
SEARCH = search_url(QUERY)
LOGIN_REDIRECTS = [
    "https://www.linkedin.com/login",
    "https://www.linkedin.com/uas/login?session_redirect=x",
    "https://www.linkedin.com/authwall?trk=x",
]


class FakeText:
    def __init__(self, text: str) -> None:
        self._text = text

    def inner_text(self) -> str:
        return self._text


class FakeLocator:
    """Localizador simulado con `count`, `all` y `first`, como en Playwright."""

    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def count(self) -> int:
        return len(self._items)

    def all(self) -> list[Any]:
        return list(self._items)

    @property
    def first(self) -> Any:
        return self._items[0]


class FakeCard:
    """Tarjeta simulada: atributos y textos indexados por selector."""

    def __init__(self, attributes: dict[str, str], texts: dict[str, str]) -> None:
        self._attributes = attributes
        self._texts = texts

    def get_attribute(self, name: str) -> str | None:
        return self._attributes.get(name)

    def locator(self, selector: str) -> FakeLocator:
        if selector not in self._texts:
            return FakeLocator([])
        return FakeLocator([FakeText(self._texts[selector])])


class FakePage:
    """Página simulada: `goto` fija la URL final y registra cada llamada."""

    def __init__(
        self,
        *,
        cards: list[FakeCard] | None = None,
        captcha: bool = False,
        redirect_to: str | None = None,
        goto_error: Exception | None = None,
    ) -> None:
        self._cards = cards or []
        self._captcha = captcha
        self._redirect_to = redirect_to
        self._goto_error = goto_error
        self.url = "about:blank"
        self.calls: list[tuple[str, str]] = []

    def goto(self, url: str) -> None:
        self.calls.append(("goto", url))
        if self._goto_error is not None:
            raise self._goto_error
        self.url = self._redirect_to or url

    def locator(self, selector: str) -> FakeLocator:
        self.calls.append(("locator", selector))
        if selector == CAPTCHA_SELECTOR:
            return FakeLocator([object()] if self._captcha else [])
        if selector == CARD_SELECTOR:
            return FakeLocator(self._cards)
        raise AssertionError(f"selector no previsto: {selector}")


class FakeContext:
    def __init__(self, page: FakePage) -> None:
        self.page = page
        self.closed = False

    def new_page(self) -> FakePage:
        return self.page

    def close(self) -> None:
        self.closed = True


class FakePlaywright:
    def __init__(self, context: FakeContext, launch_error: Exception | None) -> None:
        self.context = context
        self.launch_error = launch_error
        self.launches: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.chromium = self

    def launch_persistent_context(self, *args: Any, **kwargs: Any) -> FakeContext:
        self.launches.append((args, kwargs))
        if self.launch_error is not None:
            raise self.launch_error
        return self.context


class FakeBrowser:
    """Hace de `sync_playwright()`: el context manager entrega un FakePlaywright."""

    def __init__(
        self, context: FakeContext, *, launch_error: Exception | None = None
    ) -> None:
        self.playwright = FakePlaywright(context, launch_error)
        self.exited = False

    def __call__(self) -> "FakeBrowser":
        return self

    def __enter__(self) -> FakePlaywright:
        return self.playwright

    def __exit__(self, *exc_info: object) -> None:
        self.exited = True


def _card(
    *,
    job_id: str | None = "4001",
    title: str | None = "Ingeniero de datos",
    company: str | None = "Acme",
    location: str | None = "Madrid, España",
) -> FakeCard:
    attributes = {} if job_id is None else {CARD_ID_ATTRIBUTES[0]: job_id}
    texts = {
        selector: value
        for selector, value in (
            (TITLE_SELECTOR, title),
            (COMPANY_SELECTOR, company),
            (LOCATION_SELECTOR, location),
        )
        if value is not None
    }
    return FakeCard(attributes, texts)


def _board(
    tmp_path: Path, page: FakePage, *, launch_error: Exception | None = None
) -> tuple[ChromeOfferBoard, FakeContext, FakeBrowser]:
    context = FakeContext(page)
    browser = FakeBrowser(context, launch_error=launch_error)
    board = ChromeOfferBoard(tmp_path / "chrome-profile", playwright_factory=browser)
    return board, context, browser


def _gotos(page: FakePage) -> list[str]:
    return [arg for name, arg in page.calls if name == "goto"]


def test_search_returns_cards_in_page_order(tmp_path: Path) -> None:
    page = FakePage(
        cards=[
            _card(job_id="4001", title="Ingeniero de datos", location="Madrid"),
            _card(job_id="4002", title="Analista", company="Beta", location="Sevilla"),
        ]
    )
    board, _, _ = _board(tmp_path, page)

    cards = board.search(QUERY)

    assert cards == (
        OfferCard(
            offer_id="4001",
            url="https://www.linkedin.com/jobs/view/4001/",
            title="Ingeniero de datos",
            company="Acme",
            location="Madrid",
        ),
        OfferCard(
            offer_id="4002",
            url="https://www.linkedin.com/jobs/view/4002/",
            title="Analista",
            company="Beta",
            location="Sevilla",
        ),
    )


def test_search_skips_cards_without_id_title_or_company(tmp_path: Path) -> None:
    page = FakePage(
        cards=[
            _card(job_id="4001", title=None),
            _card(job_id=None),
            _card(job_id="4003", location=None),
        ]
    )
    board, _, _ = _board(tmp_path, page)

    cards = board.search(QUERY)

    assert cards == (
        OfferCard(
            offer_id="4003",
            url="https://www.linkedin.com/jobs/view/4003/",
            title="Ingeniero de datos",
            company="Acme",
            location=None,
        ),
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"job_id": "   "},
        {"title": "   "},
        {"company": " \n "},
    ],
)
def test_search_skips_card_with_blank_field(
    tmp_path: Path, changes: dict[str, str]
) -> None:
    # CB-01: un campo obligatorio solo con espacios no llega a `OfferCard`.
    page = FakePage(cards=[_card(**changes), _card(job_id="4002")])
    board, _, _ = _board(tmp_path, page)

    cards = board.search(QUERY)

    assert [card.offer_id for card in cards] == ["4002"]


def test_search_collapses_inner_spaces_in_card_text(tmp_path: Path) -> None:
    page = FakePage(
        cards=[_card(title="  Ingeniero \n de   datos ", location=" Madrid,\n España ")]
    )
    board, _, _ = _board(tmp_path, page)

    (card,) = board.search(QUERY)

    assert card.title == "Ingeniero de datos"
    assert card.location == "Madrid, España"


def test_search_without_cards_returns_empty(tmp_path: Path) -> None:
    board, _, _ = _board(tmp_path, FakePage(cards=[]))

    assert board.search(QUERY) == ()


def test_search_drops_repeated_offer_ids_keeping_page_order(tmp_path: Path) -> None:
    # Escenario 1 y CB-01: el `div` interior repite el id de su `li` con otro texto.
    page = FakePage(
        cards=[
            _card(job_id="4001", title="Ingeniero de datos", location="Madrid"),
            _card(job_id="4002", title="Analista", company="Beta", location="Sevilla"),
            _card(job_id="4001", title="Otro texto", location="Valencia"),
            _card(
                job_id="4003", title="Arquitecta", company="Gamma", location="Bilbao"
            ),
        ]
    )
    board, _, _ = _board(tmp_path, page)

    cards = board.search(QUERY)

    assert [card.offer_id for card in cards] == ["4001", "4002", "4003"]
    assert cards[0].title == "Ingeniero de datos"
    assert cards[0].location == "Madrid"


def test_search_keeps_complete_card_after_incomplete_one_with_same_id(
    tmp_path: Path,
) -> None:
    # Escenario 2 y RF-02: la tarjeta incompleta no marca el id como visto.
    page = FakePage(
        cards=[
            _card(job_id="4001", company=None),
            _card(job_id="4001", title="Ingeniero de datos", company="Acme"),
        ]
    )
    board, _, _ = _board(tmp_path, page)

    cards = board.search(QUERY)

    assert cards == (
        OfferCard(
            offer_id="4001",
            url="https://www.linkedin.com/jobs/view/4001/",
            title="Ingeniero de datos",
            company="Acme",
            location="Madrid, España",
        ),
    )


def test_search_navigates_once_and_does_not_scroll_or_paginate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden_sleep(seconds: float) -> None:
        raise AssertionError("search no debe esperar de forma artificial")

    monkeypatch.setattr(time, "sleep", forbidden_sleep)
    page = FakePage(cards=[_card(job_id="4001"), _card(job_id="4002")])
    board, _, _ = _board(tmp_path, page)

    board.search(QUERY)

    # La página simulada solo define `goto` y `locator`: cualquier scroll o
    # clic en paginación fallaría con AttributeError.
    assert _gotos(page) == [SEARCH]
    assert page.calls == [
        ("goto", SEARCH),
        ("locator", CAPTCHA_SELECTOR),
        ("locator", CARD_SELECTOR),
    ]


@pytest.mark.parametrize("redirect", LOGIN_REDIRECTS)
def test_search_without_session_fails_with_linkedin_session(
    tmp_path: Path, redirect: str
) -> None:
    page = FakePage(cards=[_card()], redirect_to=redirect)
    board, context, _ = _board(tmp_path, page)

    with pytest.raises(DomainError) as raised:
        board.search(QUERY)

    error = raised.value
    assert error.code == "linkedin.session"
    assert error.kind is Kind.UNAVAILABLE
    assert error.source == "linkedin.com"
    assert ("locator", CARD_SELECTOR) not in page.calls
    assert context.closed


def test_search_fails_on_captcha(tmp_path: Path) -> None:
    page = FakePage(cards=[_card()], captcha=True)
    board, context, _ = _board(tmp_path, page)

    with pytest.raises(DomainError) as raised:
        board.search(QUERY)

    error = raised.value
    assert error.code == "linkedin.captcha"
    assert error.kind is Kind.UNAVAILABLE
    assert error.source == "linkedin.com"
    assert _gotos(page) == [SEARCH]
    assert ("locator", CARD_SELECTOR) not in page.calls
    # RNF-04: el mensaje no lleva la búsqueda ni el texto de la página.
    assert QUERY.role not in str(error)
    assert SEARCH not in str(error)
    assert context.closed


def test_search_fails_on_verification(tmp_path: Path) -> None:
    checkpoint = "https://www.linkedin.com/checkpoint/challenge/abc"
    page = FakePage(cards=[_card()], redirect_to=checkpoint)
    board, context, _ = _board(tmp_path, page)

    with pytest.raises(DomainError) as raised:
        board.search(QUERY)

    error = raised.value
    assert error.code == "linkedin.verification"
    assert error.kind is Kind.UNAVAILABLE
    assert error.source == "linkedin.com"
    assert _gotos(page) == [SEARCH]
    assert ("locator", CARD_SELECTOR) not in page.calls
    assert context.closed


def test_search_closes_context_on_success_and_on_error(tmp_path: Path) -> None:
    board, context, browser = _board(tmp_path, FakePage(cards=[_card()]))
    board.search(QUERY)
    assert context.closed
    assert browser.exited

    board, context, browser = _board(tmp_path, FakePage(redirect_to=LOGIN_REDIRECTS[0]))
    with pytest.raises(DomainError):
        board.search(QUERY)
    assert context.closed
    assert browser.exited


def test_search_lets_navigation_errors_through(tmp_path: Path) -> None:
    # CB-06: un tiempo agotado no es de dominio; sube tal cual y cierra el contexto.
    page = FakePage(cards=[_card()], goto_error=TimeoutError("navigation timeout"))
    board, context, browser = _board(tmp_path, page)

    with pytest.raises(TimeoutError):
        board.search(QUERY)

    assert context.closed
    assert browser.exited


def test_search_lets_launch_errors_through(tmp_path: Path) -> None:
    # CB-06: Chrome ya abierto con el perfil sube tal cual.
    launch_error = RuntimeError("Chrome ya abierto")
    board, _, browser = _board(tmp_path, FakePage(), launch_error=launch_error)

    with pytest.raises(RuntimeError) as raised:
        board.search(QUERY)

    assert raised.value is launch_error
    assert browser.exited


def test_search_uses_the_same_chrome_profile_as_the_session(tmp_path: Path) -> None:
    profile = tmp_path / "chrome-profile"
    board_browser = FakeBrowser(FakeContext(FakePage(cards=[_card()])))
    session_browser = FakeBrowser(FakeContext(FakePage()))

    ChromeOfferBoard(profile, playwright_factory=board_browser).search(QUERY)
    ChromeLinkedInSession(profile, playwright_factory=session_browser).check()

    board_args, board_kwargs = board_browser.playwright.launches[0]
    session_args, session_kwargs = session_browser.playwright.launches[0]
    assert board_args == session_args == (str(profile),)
    assert board_kwargs == session_kwargs == {"channel": "chrome", "headless": False}


def test_open_offer_is_not_implemented(tmp_path: Path) -> None:
    board, _, browser = _board(tmp_path, FakePage())

    with pytest.raises(NotImplementedError):
        board.open_offer("https://www.linkedin.com/jobs/view/4001/")

    assert browser.playwright.launches == []
