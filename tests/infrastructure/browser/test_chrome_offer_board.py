"""Adaptador ChromeOfferBoard con un navegador simulado; ni Chrome ni LinkedIn."""

import asyncio
import re
import time
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from job_helper.domain import (
    DomainError,
    Kind,
    Modality,
    Offer,
    OfferCard,
    SearchQuery,
)
from job_helper.infrastructure.browser import ChromeLinkedInSession, ChromeOfferBoard
from job_helper.infrastructure.browser.linkedin_search_url import search_url
from job_helper.infrastructure.browser.linkedin_selectors import (
    CAPTCHA_SELECTOR,
    CARD_ID_ATTRIBUTE,
    CARD_PARAGRAPH_SELECTOR,
    CARD_SELECTOR,
    CARD_TITLE_SELECTOR,
    DETAIL_COMPANY_SELECTOR,
    DETAIL_CONTRACT_TYPE_SELECTOR,
    DETAIL_DESCRIPTION_SELECTOR,
    DETAIL_LOCATION_SELECTOR,
    DETAIL_MODALITY_SELECTOR,
    DETAIL_WAIT_MS,
    MODALITY_LABEL_PATTERN,
    MODALITY_WORDS,
    RESULTS_HEADER_SELECTOR,
    RESULTS_READY_SELECTOR,
    SEARCH_WAIT_MS,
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
CHECKPOINT = "https://www.linkedin.com/checkpoint/challenge/abc"
DETAIL_URL = "https://www.linkedin.com/jobs/view/4001/"
PAGE_TITLE = "page-title"
DETAIL_SELECTORS = (
    DETAIL_COMPANY_SELECTOR,
    DETAIL_LOCATION_SELECTOR,
    DETAIL_MODALITY_SELECTOR,
    DETAIL_CONTRACT_TYPE_SELECTOR,
    DETAIL_DESCRIPTION_SELECTOR,
)
REQUIRED_TEXTS = {
    PAGE_TITLE: "Ingeniero de datos | Acme | LinkedIn",
    DETAIL_COMPANY_SELECTOR: "Acme",
    DETAIL_DESCRIPTION_SELECTOR: "Buscamos perfil con experiencia.",
}
FULL_TEXTS = {
    **REQUIRED_TEXTS,
    DETAIL_LOCATION_SELECTOR: "Madrid, España · Hace 1 semana · Más de 100 solicitudes",
    DETAIL_MODALITY_SELECTOR: "Remoto",
    DETAIL_CONTRACT_TYPE_SELECTOR: "Jornada completa",
}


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

    def nth(self, index: int) -> Any:
        return self._items[index]


class FakeParagraph:
    """Párrafo de la tarjeta: su texto visible y sus `span` indexados por selector."""

    def __init__(self, text: str, spans: dict[str, str] | None = None) -> None:
        self._text = text
        self._spans = spans or {}

    def inner_text(self) -> str:
        return self._text

    def locator(self, selector: str) -> FakeLocator:
        if selector not in self._spans:
            return FakeLocator([])
        return FakeLocator([FakeText(self._spans[selector])])


class FakeCard:
    """Tarjeta simulada: su `componentkey` y sus párrafos, en orden de página."""

    def __init__(
        self, attributes: dict[str, str], paragraphs: list[FakeParagraph]
    ) -> None:
        self._attributes = attributes
        self._paragraphs = paragraphs

    def get_attribute(self, name: str) -> str | None:
        return self._attributes.get(name)

    def locator(self, selector: str) -> FakeLocator:
        if selector != CARD_PARAGRAPH_SELECTOR:
            return FakeLocator([])
        return FakeLocator(self._paragraphs)


class FakePage:
    """Página simulada: `goto` fija la URL final y registra cada llamada."""

    def __init__(
        self,
        *,
        cards: list[FakeCard] | None = None,
        captcha: bool = False,
        redirect_to: str | None = None,
        goto_error: Exception | None = None,
        texts: dict[str, str] | None = None,
        render_timeout: bool = False,
        header: str | None = None,
    ) -> None:
        self._render_timeout = render_timeout
        self._header = header
        self._cards = cards or []
        self._captcha = captcha
        self._redirect_to = redirect_to
        self._goto_error = goto_error
        self._texts = texts or {}
        self.url = "about:blank"
        self.calls: list[tuple[str, str]] = []

    def goto(self, url: str) -> None:
        self.calls.append(("goto", url))
        if self._goto_error is not None:
            raise self._goto_error
        self.url = self._redirect_to or url

    def title(self) -> str:
        self.calls.append(("title", ""))
        return self._texts.get(PAGE_TITLE, "")

    def wait_for_selector(self, selector: str, *, timeout: int) -> None:
        self.calls.append(("wait", f"{selector}:{timeout}"))
        if self._render_timeout:
            raise PlaywrightTimeoutError("not rendered")

    def locator(self, selector: str) -> FakeLocator:
        self.calls.append(("locator", selector))
        if selector == CAPTCHA_SELECTOR:
            return FakeLocator([object()] if self._captcha else [])
        if selector == CARD_SELECTOR:
            return FakeLocator(self._cards)
        if selector == RESULTS_HEADER_SELECTOR:
            return FakeLocator([] if self._header is None else [FakeText(self._header)])
        if selector in self._texts:
            return FakeLocator([FakeText(self._texts[selector])])
        if selector in DETAIL_SELECTORS:
            return FakeLocator([])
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


def _card(
    *,
    job_id: str | None = "4001",
    title: str | None = "Ingeniero de datos",
    company: str | None = "Acme",
    location: str | None = "Madrid, España",
) -> FakeCard:
    # Tarjeta nueva: el título va en el primer párrafo, en su `span` visible, y el
    # sufijo « (Verified job)» queda en el texto del párrafo, fuera de ese `span`.
    # La empresa y el lugar van en el segundo y tercer párrafo.
    attributes = (
        {}
        if job_id is None
        else {CARD_ID_ATTRIBUTE: f"job-card-component-ref-{job_id}"}
    )
    paragraphs = [
        FakeParagraph(
            "" if title is None else f"{title} (Verified job)",
            {} if title is None else {CARD_TITLE_SELECTOR: title},
        )
    ]
    if company is not None:
        paragraphs.append(FakeParagraph(company))
        if location is not None:
            paragraphs.append(FakeParagraph(location))
    return FakeCard(attributes, paragraphs)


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


def test_search_title_drops_verified_suffix(tmp_path: Path) -> None:
    # Escenario 1 y RF-03: el título sale del `span` visible, sin « (Verified job)».
    board, _, _ = _board(tmp_path, FakePage(cards=[_card(title="Ingeniero de datos")]))

    (card,) = board.search(QUERY)

    assert card.title == "Ingeniero de datos"


def test_search_skips_card_with_non_numeric_component_key(tmp_path: Path) -> None:
    # Escenario 2 y RF-02: el componentkey debe acabar en un número.
    page = FakePage(cards=[_card(job_id="4001a"), _card(job_id="4002")])
    board, _, _ = _board(tmp_path, page)

    cards = board.search(QUERY)

    assert [card.offer_id for card in cards] == ["4002"]


def test_search_card_without_location_has_none(tmp_path: Path) -> None:
    # Escenario 3 y RF-03: una tarjeta sin tercer párrafo sale con el lugar None.
    page = FakePage(cards=[_card(job_id="4001", location=None)])
    board, _, _ = _board(tmp_path, page)

    assert board.search(QUERY) == (
        OfferCard(
            offer_id="4001",
            url="https://www.linkedin.com/jobs/view/4001/",
            title="Ingeniero de datos",
            company="Acme",
            location=None,
        ),
    )


def test_search_collapses_inner_spaces_in_card_text(tmp_path: Path) -> None:
    page = FakePage(
        cards=[_card(title="  Ingeniero \n de   datos ", location=" Madrid,\n España ")]
    )
    board, _, _ = _board(tmp_path, page)

    (card,) = board.search(QUERY)

    assert card.title == "Ingeniero de datos"
    assert card.location == "Madrid, España"


def test_search_without_results_returns_empty(tmp_path: Path) -> None:
    # Escenario 6 y RF-07: la cabecera dice 0 resultados y no hay tarjetas.
    page = FakePage(cards=[], header="0 resultados")
    board, _, _ = _board(tmp_path, page)

    assert board.search(QUERY) == ()


def test_search_drops_repeated_offer_ids_keeping_page_order(tmp_path: Path) -> None:
    # Escenario 1 y CB-03: la tarjeta repetida con el mismo id no entra dos veces.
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

    # Escenario 4: navega una vez, hace las comprobaciones, espera a las tarjetas o
    # la cabecera con el tiempo máximo y después lee. La página simulada no define
    # scroll ni clic en paginación: cualquiera fallaría con AttributeError.
    assert _gotos(page) == [SEARCH]
    assert page.calls == [
        ("goto", SEARCH),
        ("locator", CAPTCHA_SELECTOR),
        ("wait", f"{RESULTS_READY_SELECTOR}:{SEARCH_WAIT_MS}"),
        ("locator", CARD_SELECTOR),
    ]


def test_search_continues_when_results_wait_times_out(tmp_path: Path) -> None:
    # Escenario 5 y RF-05: la espera agotada no lanza error. Sin tarjetas, RF-07
    # decide con la cabecera: 0 resultados devuelve la tupla vacía.
    page = FakePage(render_timeout=True, header="0 resultados")
    board, context, _ = _board(tmp_path, page)

    assert board.search(QUERY) == ()

    assert ("wait", f"{RESULTS_READY_SELECTOR}:{SEARCH_WAIT_MS}") in page.calls
    assert context.closed


@pytest.mark.parametrize(
    ("header", "cards"),
    [
        # Escenario 7: la cabecera dice que hay resultados y ninguna tarjeta es completa.
        ("25 resultados", [_card(company=None)]),
        ("25 resultados", []),
        # CB-05: «99+» cuenta como 99, así que tampoco es una búsqueda vacía.
        ("99+ resultados", []),
        # Escenario 7: la cabecera no tiene número, o la página no tiene cabecera.
        ("Resultados de búsqueda", []),
        (None, []),
    ],
)
def test_search_fails_when_results_have_no_readable_cards(
    tmp_path: Path, header: str | None, cards: list[FakeCard]
) -> None:
    page = FakePage(cards=cards, header=header)
    board, context, _ = _board(tmp_path, page)

    with pytest.raises(DomainError) as raised:
        board.search(QUERY)

    error = raised.value
    assert error.code == "linkedin.malformed"
    assert error.kind is Kind.VALIDATION
    assert error.source == "linkedin.com"
    assert error.field is None
    # RNF-04: el mensaje no copia la cabecera ni la URL.
    assert SEARCH not in str(error)
    if header is not None:
        assert header not in str(error)
    assert context.closed


def test_search_fails_when_wait_times_out_without_results_header(
    tmp_path: Path,
) -> None:
    # Escenario 5 y 7: la espera agota su tiempo y la página no tiene tarjetas ni
    # cabecera; la espera no lanza error, y RF-07 falla.
    page = FakePage(render_timeout=True)
    board, context, _ = _board(tmp_path, page)

    with pytest.raises(DomainError) as raised:
        board.search(QUERY)

    assert raised.value.code == "linkedin.malformed"
    assert context.closed


def test_search_reads_cards_after_wait_times_out(tmp_path: Path) -> None:
    # Escenario 5: la espera agota su tiempo, pero las tarjetas ya están en la página.
    page = FakePage(cards=[_card(job_id="4001")], render_timeout=True)
    board, _, _ = _board(tmp_path, page)

    cards = board.search(QUERY)

    assert [card.offer_id for card in cards] == ["4001"]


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


def test_open_offer_returns_offer_with_all_published_data(tmp_path: Path) -> None:
    # CB-03: el texto se normaliza (espacios y saltos), sin quitar palabras.
    texts = {
        **FULL_TEXTS,
        PAGE_TITLE: "(3) Ingeniero \n de   datos | Acme | LinkedIn",
        DETAIL_DESCRIPTION_SELECTOR: "Experiencia  con\nSQL y Python.",
    }
    page = FakePage(texts=texts)
    board, context, _ = _board(tmp_path, page)

    offer = board.open_offer(DETAIL_URL)

    assert offer == Offer(
        offer_id="4001",
        url=DETAIL_URL,
        title="Ingeniero de datos",
        company="Acme",
        description="Experiencia con SQL y Python.",
        location="Madrid, España",
        modality=Modality.REMOTE,
        contract_type="Jornada completa",
    )
    # RF-08: una sola navegación, y espera a que la página pinte la descripción.
    assert _gotos(page) == [DETAIL_URL]
    assert ("wait", f"{DETAIL_DESCRIPTION_SELECTOR}:{DETAIL_WAIT_MS}") in page.calls
    assert context.closed


def test_open_offer_leaves_unpublished_fields_empty(tmp_path: Path) -> None:
    # CB-02: un campo opcional solo con espacios cuenta como no publicado.
    texts = {
        **REQUIRED_TEXTS,
        DETAIL_LOCATION_SELECTOR: "   ",
        DETAIL_CONTRACT_TYPE_SELECTOR: " \n ",
    }
    board, _, _ = _board(tmp_path, FakePage(texts=texts))

    offer = board.open_offer(DETAIL_URL)

    assert offer == Offer(
        offer_id="4001",
        url=DETAIL_URL,
        title="Ingeniero de datos",
        company="Acme",
        description="Buscamos perfil con experiencia.",
    )
    assert offer.location is None
    assert offer.modality is None
    assert offer.seniority is None
    assert offer.contract_type is None
    assert offer.sector is None
    assert offer.salary_min is None
    assert offer.salary_max is None
    assert offer.required_languages == ()


@pytest.mark.parametrize(
    ("published", "expected"),
    [
        ("Remote", Modality.REMOTE),
        ("Remoto", Modality.REMOTE),
        ("Hybrid", Modality.HYBRID),
        ("Híbrido", Modality.HYBRID),
        ("Hibrido", Modality.HYBRID),
        ("Presencial", Modality.ONSITE),
        ("On-site", Modality.ONSITE),
        ("Onsite", Modality.ONSITE),
        ("Semipresencial", None),
        ("Híbrido (2 días remoto)", None),
        ("Flexible", None),
        ("", None),
    ],
)
def test_open_offer_maps_modality(
    tmp_path: Path, published: str, expected: Modality | None
) -> None:
    texts = {**REQUIRED_TEXTS, DETAIL_MODALITY_SELECTOR: published}
    board, _, _ = _board(tmp_path, FakePage(texts=texts))

    offer = board.open_offer(DETAIL_URL)

    assert offer.modality is expected


@pytest.mark.parametrize("word", list(MODALITY_WORDS))
@pytest.mark.parametrize(
    "case", [str.lower, str.upper], ids=["minusculas", "mayusculas"]
)
def test_modality_selector_matches_every_modality_word(word: str, case: Any) -> None:
    # Escenario 3 y RF-06: la expresión sale de MODALITY_WORDS y cubre cada palabra.
    assert MODALITY_LABEL_PATTERN in DETAIL_MODALITY_SELECTOR
    assert re.fullmatch(MODALITY_LABEL_PATTERN, case(word), re.IGNORECASE)


@pytest.mark.parametrize(
    "phrase",
    [
        "Trabajo remoto",  # Escenario 4: frase que contiene una palabra
        "remote-first",  # CB-01: el guion no hace de etiqueta
        "Semipresencial",  # Escenario 4: palabra dentro de otra
    ],
)
def test_modality_selector_ignores_phrases(phrase: str) -> None:
    # Escenario 4 y RF-07: solo la etiqueta entera coincide.
    assert re.fullmatch(MODALITY_LABEL_PATTERN, phrase, re.IGNORECASE) is None


@pytest.mark.parametrize(
    ("redirect", "captcha", "code"),
    [
        (LOGIN_REDIRECTS[0], False, "linkedin.session"),
        (CHECKPOINT, False, "linkedin.verification"),
        (None, True, "linkedin.captcha"),
    ],
)
def test_open_offer_fails_without_session_verification_or_captcha(
    tmp_path: Path, redirect: str | None, captcha: bool, code: str
) -> None:
    page = FakePage(texts=FULL_TEXTS, redirect_to=redirect, captcha=captcha)
    board, context, _ = _board(tmp_path, page)

    with pytest.raises(DomainError) as raised:
        board.open_offer(DETAIL_URL)

    error = raised.value
    assert error.code == code
    assert error.kind is Kind.UNAVAILABLE
    assert error.source == "linkedin.com"
    # Ningún campo de la oferta se lee; solo se comprueba el captcha.
    assert all(
        selector == CAPTCHA_SELECTOR
        for name, selector in page.calls
        if name == "locator"
    )
    assert context.closed


@pytest.mark.parametrize(
    ("selector", "field"),
    [
        (PAGE_TITLE, "title"),
        (DETAIL_COMPANY_SELECTOR, "company"),
        (DETAIL_DESCRIPTION_SELECTOR, "description"),
    ],
)
@pytest.mark.parametrize("value", [None, "   "], ids=["ausente", "vacio"])
def test_open_offer_fails_when_required_field_is_missing(
    tmp_path: Path, selector: str, field: str, value: str | None
) -> None:
    texts = {k: v for k, v in REQUIRED_TEXTS.items() if k != selector}
    if value is not None:
        texts[selector] = value
    board, context, _ = _board(tmp_path, FakePage(texts=texts))

    with pytest.raises(DomainError) as raised:
        board.open_offer(DETAIL_URL)

    error = raised.value
    assert error.code == "offer.invalid"
    assert error.field == field
    # RNF-02: el mensaje no lleva la URL.
    assert DETAIL_URL not in str(error)
    assert context.closed


def test_open_offer_does_not_invent_offer_after_redirect(tmp_path: Path) -> None:
    # CB-04: una redirección que no es login ni verificación, sin datos, no inventa la oferta.
    redirect = "https://www.linkedin.com/jobs/search/?keywords=ingeniero"
    page = FakePage(texts={}, redirect_to=redirect)
    board, context, _ = _board(tmp_path, page)

    with pytest.raises(DomainError) as raised:
        board.open_offer(DETAIL_URL)

    assert raised.value.code == "offer.invalid"
    assert raised.value.field == "title"
    assert context.closed


@pytest.mark.parametrize(
    ("url", "offer_id"),
    [
        (DETAIL_URL, "4001"),
        # CB-01: parámetros de consulta y texto antes del número.
        ("https://www.linkedin.com/jobs/view/titulo-4001/?x=1", "4001"),
    ],
)
def test_open_offer_extracts_offer_id_from_url(
    tmp_path: Path, url: str, offer_id: str
) -> None:
    board, _, _ = _board(tmp_path, FakePage(texts=FULL_TEXTS))

    offer = board.open_offer(url)

    assert offer.offer_id == offer_id
    assert offer.url == url


@pytest.mark.parametrize(
    "url",
    [
        "https://www.linkedin.com/jobs/search/",
        "https://www.linkedin.com/jobs/view/abc/",
    ],
)
def test_open_offer_fails_without_offer_id_in_url(tmp_path: Path, url: str) -> None:
    page = FakePage(texts=FULL_TEXTS)
    board, _, browser = _board(tmp_path, page)

    with pytest.raises(DomainError) as raised:
        board.open_offer(url)

    assert raised.value.code == "offer.invalid"
    assert raised.value.field == "offer_id"
    # El identificador se valida antes de abrir Chrome.
    assert browser.playwright.launches == []
    assert _gotos(page) == []


def test_open_offer_closes_context_when_navigation_fails(tmp_path: Path) -> None:
    page = FakePage(texts=FULL_TEXTS, goto_error=TimeoutError("navigation timeout"))
    board, context, browser = _board(tmp_path, page)

    with pytest.raises(TimeoutError):
        board.open_offer(DETAIL_URL)

    assert context.closed
    assert browser.exited


@pytest.mark.parametrize(
    ("page_title", "expected"),
    [
        ("Data | Engineer | Acme | LinkedIn", "Data | Engineer"),
        ("(12) Ingeniero | Acme | LinkedIn", "Ingeniero"),
        ("LinkedIn", None),
        ("", None),
    ],
)
def test_open_offer_reads_the_title_from_the_page_title(
    tmp_path: Path, page_title: str, expected: str | None
) -> None:
    texts = {**REQUIRED_TEXTS, PAGE_TITLE: page_title}
    board, _, _ = _board(tmp_path, FakePage(texts=texts))

    if expected is None:
        with pytest.raises(DomainError) as raised:
            board.open_offer(DETAIL_URL)
        assert raised.value.field == "title"
    else:
        assert board.open_offer(DETAIL_URL).title == expected


def test_open_offer_reads_the_location_before_the_first_separator(
    tmp_path: Path,
) -> None:
    texts = {**REQUIRED_TEXTS, DETAIL_LOCATION_SELECTOR: " · Hace 1 semana"}
    board, _, _ = _board(tmp_path, FakePage(texts=texts))

    assert board.open_offer(DETAIL_URL).location is None


def test_open_offer_fails_with_offer_invalid_when_page_never_renders(
    tmp_path: Path,
) -> None:
    # La espera agotada no sube como error de Playwright: la oferta queda inválida.
    page = FakePage(texts={}, render_timeout=True)
    board, context, _ = _board(tmp_path, page)

    with pytest.raises(DomainError) as raised:
        board.open_offer(DETAIL_URL)

    assert raised.value.code == "offer.invalid"
    assert context.closed


def test_search_and_open_offer_work_inside_an_event_loop(tmp_path: Path) -> None:
    # Escenario 1: con un bucle en marcha, search y open_offer terminan igual que fuera.
    page = FakePage(cards=[_card()], texts=FULL_TEXTS)
    context = FakeContext(page)
    browser = LoopSensitiveBrowser(context)
    board = ChromeOfferBoard(tmp_path / "chrome-profile", playwright_factory=browser)

    async def call_inside_loop() -> tuple[tuple[OfferCard, ...], Offer]:
        return board.search(QUERY), board.open_offer(DETAIL_URL)

    cards, offer = asyncio.run(call_inside_loop())

    assert [card.offer_id for card in cards] == ["4001"]
    assert offer.offer_id == "4001"
    assert offer.title == "Ingeniero de datos"
    assert _gotos(page) == [SEARCH, DETAIL_URL]
    assert context.closed
    assert browser.exited
