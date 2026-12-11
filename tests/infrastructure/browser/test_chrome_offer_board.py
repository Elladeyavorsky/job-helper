"""Interfaz nueva, alternativa antigua y observación, sobre Playwright simulado."""

import asyncio
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from threading import get_ident
from typing import Self
from xml.etree import ElementTree

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from support import make_card

from job_helper.domain import CompanyTrustSignal, DomainError, Modality, SearchQuery
from job_helper.infrastructure.browser import ChromeLinkedInSession, ChromeOfferBoard
from job_helper.infrastructure.browser.chrome_profile import run_outside_event_loop
from job_helper.infrastructure.browser.linkedin_search_url import search_url
from job_helper.infrastructure.browser.linkedin_selectors import (
    ALL_FILTERS,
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
    FEED_URL,
    FILTER_PANEL,
    LOCATION_INPUT,
    LOCATION_OPTION,
    LOCATION_POPUP,
    LOCATION_POPUP_OPTION,
    LOCATION_TRIGGER,
    MODALITY_WORDS,
    OFFER_CONTAINER,
    OFFER_LINK,
    OLD_CARD_COMPANY,
    OLD_CARD_ID,
    OLD_CARD_LOCATION,
    OLD_CARD_SELECTOR,
    OLD_INTERFACE_SELECTOR,
    QUERY_SELECTOR,
    RESULTS_HEADER_SELECTOR,
    RESULTS_URL_GLOB,
    SEARCH_BASE_URL,
)

QUERY = SearchQuery(
    roles=("Backend", "Python"),
    location="Málaga",
    modality=Modality.REMOTE,
    posted_within="r86400",
)
DETAIL_URL = "https://www.linkedin.com/jobs/view/123"
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "linkedin"


class Locator:
    def __init__(self, *items: "Node") -> None:
        self.items = items

    def count(self) -> int:
        return len(self.items)

    def all(self) -> tuple["Node", ...]:
        return self.items

    def nth(self, index: int) -> "Node":
        return self.items[index] if index < len(self.items) else Node()

    @property
    def first(self) -> "Node":
        return self.nth(0)

    def locator(self, selector: str) -> "Locator":
        return Locator(
            *(node for item in self.items for node in item.locator(selector).all())
        )

    def get_by_role(self, role: str, *, name: re.Pattern) -> "Locator":
        nodes = [
            node
            for item in self.items
            for node in item.roles.get(role, ())
            if name.search(node.text)
        ]
        return Locator(*nodes)

    def or_(self, other: "Locator") -> "Locator":
        return Locator(*self.items, *other.items)


class Node:
    def __init__(
        self,
        text: str = "",
        *,
        attributes: dict[str, str] | None = None,
        on_action: Callable[[str], None] | None = None,
        visible: bool = True,
    ) -> None:
        self.text = text
        self.attributes = attributes or {}
        self.children: dict[str, Locator] = {}
        self.roles: dict[str, tuple[Node, ...]] = {}
        self.on_action = on_action
        self.visible = visible

    def inner_text(self, **kwargs: object) -> str:
        return self.text

    def get_attribute(self, name: str) -> str | None:
        return self.attributes.get(name)

    def locator(self, selector: str) -> Locator:
        return self.children.get(selector, Locator())

    def is_visible(self) -> bool:
        return self.visible

    def _action(self, action: str) -> None:
        if self.on_action is None:
            raise PlaywrightTimeoutError("control no disponible")
        self.on_action(action)

    def fill(self, text: str, **kwargs: object) -> None:
        self._action(f"fill {text}")

    def press(self, key: str, **kwargs: object) -> None:
        self._action(f"press {key}")

    def click(self, **kwargs: object) -> None:
        self._action("click")


class Frame:
    def __init__(self, url: str, visible: bool | None) -> None:
        self.url = url
        self.visible = visible

    def frame_element(self) -> Node:
        if self.visible is None:
            raise PlaywrightTimeoutError("no se pudo leer la visibilidad")
        return Node(visible=self.visible)


class Page(Node):
    def __init__(self) -> None:
        super().__init__()
        self.url = "about:blank"
        self.page_title = "LinkedIn"
        self.html = ""
        self.main_frame = Frame(self.url, True)
        self.frames = [self.main_frame]
        self.events: list[str] = []
        self.mouse = self
        self.results = [component_card("123")]
        self.snapshots: list[list[Node]] = []
        self.counter = "1 resultado"
        self.updating = False
        self.old = False
        self.modern = True
        self.timeout_for_results = False
        self.timeout_on_detail = False
        self.redirects: dict[str, str] = {}
        self.threads: set[int] = set()
        panel = Node()
        panel.roles["link"] = (self.control("submit", "Show results"),)
        self.children.update(
            {
                LOCATION_TRIGGER: Locator(self.control("location")),
                LOCATION_INPUT: Locator(self.control("typeahead")),
                LOCATION_OPTION: Locator(
                    self.control("wrong place", "Granada, España"),
                    self.control("right place", "MALAGA, Andalucía, España"),
                ),
                ALL_FILTERS: Locator(self.control("filters")),
                FILTER_PANEL: Locator(panel),
            }
        )

    def control(self, name: str, text: str = "") -> Node:
        return Node(
            text, on_action=lambda action: self.events.append(f"{name} {action}")
        )

    def goto(self, url: str, **kwargs: object) -> None:
        self.threads.add(get_ident())
        self.events.append(f"goto {url}")
        self.url = self.redirects.get(url, url)

    def title(self) -> str:
        self.threads.add(get_ident())
        return self.page_title

    def content(self) -> str:
        return self.html

    def wait_for_url(self, url: str, **kwargs: object) -> None:
        self.events.append(f"wait for {url}")
        if self.timeout_for_results:
            raise PlaywrightTimeoutError("resultados ausentes")
        self.url = "https://www.linkedin.com/jobs/search-results/?query=privada"

    def wait_for_selector(self, selector: str, **kwargs: object) -> None:
        self.events.append(f"wait for {selector}")
        if selector == DETAIL_DESCRIPTION_SELECTOR and self.timeout_on_detail:
            raise PlaywrightTimeoutError("detalle ausente")

    def get_by_text(self, pattern: re.Pattern) -> Locator:
        return Locator(Node("Actualizando tu búsqueda…", visible=self.updating))

    def wheel(self, x: int, y: int) -> None:
        self.events.append(f"wheel {x} {y}")
        if self.snapshots:
            self.results = self.snapshots.pop(0)

    def locator(self, selector: str) -> Locator:
        if selector == CARD_SELECTOR:
            return Locator(*self.results)
        if selector == QUERY_SELECTOR and self.modern:
            return Locator(self.control("query"))
        if selector == OLD_INTERFACE_SELECTOR and self.old:
            return Locator(Node())
        if selector == RESULTS_HEADER_SELECTOR:
            return Locator(Node(self.counter))
        if selector.startswith('input[type="radio"]'):
            assert "Últimas 24 horas" in selector and "Past 24 hours" in selector
            assert "+ label" in selector and "radio" in selector
            return Locator(self.control("date"))
        return super().locator(selector)

    def detail(self, *, fixture: str = "job_detail.html") -> None:
        self.html = (FIXTURES / fixture).read_text(encoding="utf-8")
        self.page_title = "Backend Developer | Aulas Inventadas | LinkedIn"
        self.children.update(
            {
                DETAIL_COMPANY_SELECTOR: Locator(Node("Aulas Inventadas")),
                DETAIL_DESCRIPTION_SELECTOR: Locator(Node("Puesto Python y SQL.")),
                DETAIL_LOCATION_SELECTOR: Locator(Node("Villaejemplo · hace 2 días")),
                DETAIL_MODALITY_SELECTOR: Locator(Node("Remoto")),
                DETAIL_CONTRACT_TYPE_SELECTOR: Locator(Node("Jornada completa")),
            }
        )


class Browser:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.chromium = self
        self.launches: list[tuple[str, str, bool]] = []
        self.pages = 0
        self.closed = False

    def __call__(self) -> "Browser":
        return self

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def launch_persistent_context(
        self, path: str, *, channel: str, headless: bool
    ) -> "Browser":
        self.launches.append((path, channel, headless))
        return self

    def new_page(self) -> Page:
        self.pages += 1
        return self.page

    def close(self) -> None:
        self.closed = True


def component_card(
    offer_id: str, *, title: str = "Backend", company: str = "Empresa"
) -> Node:
    card = Node(attributes={CARD_ID_ATTRIBUTE: f"job-card-component-ref-{offer_id}"})
    title_node = Node(f"{title} (Verified job)")
    title_node.children[CARD_TITLE_SELECTOR] = Locator(Node(title))
    card.children[CARD_PARAGRAPH_SELECTOR] = Locator(
        title_node, Node(company), Node("Málaga")
    )
    return card


def linked_card() -> tuple[Node, Node]:
    document = ElementTree.parse(FIXTURES / "job_results_legacy.html")
    item = document.find(f".//li[@{OLD_CARD_ID}]")
    assert item is not None
    link, company, location = item
    card = Node(f"{link.text}\n{company.text}\n{location.text}", attributes=item.attrib)
    anchor = Node(link.text, attributes=link.attrib)
    anchor.children[OFFER_CONTAINER] = Locator(card)
    card.children = {
        OFFER_LINK: Locator(anchor),
        OLD_CARD_COMPANY: Locator(Node(company.text)),
        OLD_CARD_LOCATION: Locator(Node(location.text)),
    }
    return card, anchor


def board_for(page: Page, path: Path) -> ChromeOfferBoard:
    return ChromeOfferBoard(
        path, playwright_factory=Browser(page), pause=lambda _: None
    )


def test_interface_order_and_collects_each_scrolled_snapshot(tmp_path: Path) -> None:
    page = Page()
    page.snapshots = [
        [component_card("123"), component_card("124")],
        [component_card("125")],
        [component_card("126")],
    ]
    with board_for(page, tmp_path).open_reading() as reader:
        cards = reader.search(QUERY)

    assert [card.offer_id for card in cards] == ["123", "124", "125", "126"]
    assert cards[0].title == "Backend" and cards[0].url == DETAIL_URL
    assert page.events == [
        f"goto {SEARCH_BASE_URL}",
        "query fill Backend OR Python remote",
        "query press Enter",
        f"wait for {RESULTS_URL_GLOB}",
        "location click",
        "typeahead fill ",
        "typeahead fill Málaga",
        "right place click",
        "filters click",
        "date click",
        "submit click",
        "wheel 0 800",
        "wheel 0 800",
        "wheel 0 800",
    ]


@pytest.mark.parametrize("tier", ["componentkey", "legacy", "link"])
def test_card_cascade(tmp_path: Path, tier: str) -> None:
    page = Page()
    modern = ElementTree.parse(FIXTURES / "job_results_modern.html")
    modern_card = modern.find(".//div[@role='button']")
    assert modern_card is not None
    title, company, location = modern_card.findall("p")
    page.results = [
        component_card(
            modern_card.attrib[CARD_ID_ATTRIBUTE].rsplit("-", 1)[-1],
            title="".join(title.itertext()),
            company="".join(company.itertext()),
        )
    ]
    assert location.text == "Málaga"
    card, anchor = linked_card()
    page.children[OLD_CARD_SELECTOR] = Locator(card) if tier != "link" else Locator()
    page.children[OFFER_LINK] = Locator(anchor)
    if tier != "componentkey":
        page.results = [component_card("123", company="")]
    with board_for(page, tmp_path).open_reading() as reader:
        (found,) = reader.search(QUERY)

    assert (found.title, found.company, found.location, found.url) == (
        "Backend",
        "Empresa",
        "Málaga",
        DETAIL_URL,
    )


def test_legacy_fallback_requires_the_positive_marker(tmp_path: Path) -> None:
    page = Page()
    page.modern, page.old = False, True
    page.results = []
    page.children[OLD_CARD_SELECTOR] = Locator(linked_card()[0])
    with board_for(page, tmp_path).open_reading() as reader:
        (card,) = reader.search(QUERY)

    assert card.url == DETAIL_URL
    assert [event for event in page.events if event.startswith("goto ")] == [
        f"goto {SEARCH_BASE_URL}",
        f"goto {search_url(QUERY)}",
    ]


@pytest.mark.parametrize("reason", ["timeout", "unknown", "other-host", "other-path"])
def test_no_fallback_after_timeout_or_unrecognized_page(
    tmp_path: Path, reason: str
) -> None:
    page = Page()
    page.modern = reason == "timeout"
    page.old = reason != "unknown"
    page.timeout_for_results = reason == "timeout"
    if reason == "other-host":
        page.redirects[SEARCH_BASE_URL] = "https://example.com/jobs/search/"
    if reason == "other-path":
        page.redirects[SEARCH_BASE_URL] = "https://www.linkedin.com/feed/"
    with (
        board_for(page, tmp_path).open_reading() as reader,
        pytest.raises(DomainError, match="linkedin.search"),
    ):
        reader.search(QUERY)
    assert f"goto {search_url(QUERY)}" not in page.events


@pytest.mark.parametrize(
    ("url", "title", "expected"),
    [
        ("https://www.linkedin.com/login?private=1#fragment", "", "session_closed"),
        ("https://www.linkedin.com/authwall?private=1", "", "session_closed"),
        ("https://www.linkedin.com/checkpoint?private=1", "", "checkpoint"),
        ("https://www.linkedin.com/jobs/search/?uc=scraping", "", "captcha"),
        (SEARCH_BASE_URL, "Unusual activity", "unusual_activity"),
        (SEARCH_BASE_URL, "Cuenta restringida", "restricted"),
    ],
)
def test_risk_stops_before_fallback(
    tmp_path: Path, url: str, title: str, expected: str
) -> None:
    page = Page()
    page.modern, page.old = False, True
    page.page_title = title
    page.redirects[SEARCH_BASE_URL] = url
    with (
        board_for(page, tmp_path).open_reading() as reader,
        pytest.raises(DomainError, match="linkedin.risk") as raised,
    ):
        reader.search(QUERY)

    assert raised.value.field == expected
    assert raised.value.source == url.split("?")[0]
    assert page.events == [f"goto {SEARCH_BASE_URL}"]


@pytest.mark.parametrize("visible", [True, False, None])
def test_challenge_frames_and_telemetry(tmp_path: Path, visible: bool | None) -> None:
    page = Page()
    telemetry = "https://www.google.com/recaptcha/enterprise/anchor"
    page.frames += [
        Frame(telemetry, True),
        Frame("https://example.com/captcha", visible),
    ]
    page.children[CAPTCHA_SELECTOR] = Locator(Node(attributes={"src": telemetry}))
    with board_for(page, tmp_path).open_reading() as reader:
        if visible is False:
            assert reader.search(QUERY)
        else:
            with pytest.raises(DomainError, match="linkedin.risk") as raised:
                reader.search(QUERY)
            assert raised.value.field == "challenge_frame"


def test_captcha_selector_in_detail_stops_before_reading(tmp_path: Path) -> None:
    page = Page()
    page.children[CAPTCHA_SELECTOR] = Locator(Node())
    with (
        board_for(page, tmp_path).open_reading() as reader,
        pytest.raises(DomainError, match="linkedin.risk") as raised,
    ):
        reader.open_offer(make_card("123"))

    assert raised.value.field == "captcha"
    assert page.events == [f"goto {DETAIL_URL}"]


def test_location_clears_the_previous_value_before_searching(tmp_path: Path) -> None:
    page = Page()
    editor_value = "Spain"
    values = []

    def edit(action: str) -> None:
        nonlocal editor_value
        typed = action.removeprefix("fill ")
        editor_value = editor_value + typed if typed else ""
        values.append(editor_value)
        page.children[LOCATION_OPTION] = (
            Locator(page.control("eu", "European Union"))
            if editor_value == "Europe"
            else Locator()
        )

    page.children[LOCATION_INPUT] = Locator(Node(on_action=edit))

    with board_for(page, tmp_path).open_reading() as reader:
        assert reader.search(replace(QUERY, location="Europe"))

    assert values == ["", "Europe"]
    assert "eu click" in page.events


def test_location_finds_visible_suggestions_without_geo_id(tmp_path: Path) -> None:
    page = Page()
    page.children[LOCATION_OPTION] = Locator()
    popup = Node()
    editor = page.children[LOCATION_INPUT].first
    editor.children[LOCATION_POPUP] = Locator(popup)
    popup.children[LOCATION_POPUP_OPTION] = Locator(
        page.control("clear", ""),
        page.control("eu", "European Union"),
        page.control("eea", "European Economic Area"),
        page.control("emea", "EMEA"),
        page.control("single market", "European Single Market"),
    )

    with board_for(page, tmp_path).open_reading() as reader:
        assert reader.search(replace(QUERY, location="Europe"))

    assert "typeahead fill Europe" in page.events
    assert "eu click" in page.events
    assert "eea click" not in page.events
    assert "clear click" not in page.events


def test_location_must_match_a_suggestion(tmp_path: Path) -> None:
    page = Page()
    page.children[LOCATION_OPTION] = Locator(page.control("wrong", "Granada"))
    with (
        board_for(page, tmp_path).open_reading() as reader,
        pytest.raises(DomainError, match="linkedin.location_not_found"),
    ):
        reader.search(QUERY)

    assert "wrong click" not in page.events
    assert "filters click" not in page.events


@pytest.mark.parametrize("updating", [False, True])
def test_absent_or_updating_counter_is_unstable(tmp_path: Path, updating: bool) -> None:
    page = Page()
    page.updating = updating
    page.counter = "1 resultado" if updating else ""
    with (
        board_for(page, tmp_path).open_reading() as reader,
        pytest.raises(DomainError, match="linkedin.unstable"),
    ):
        reader.search(QUERY)
    assert not any(event.startswith("wheel") for event in page.events)


@pytest.mark.parametrize(
    ("count", "code"), [("0 resultados", None), ("1 resultado", "linkedin.malformed")]
)
def test_empty_results_and_unreadable_cards(
    tmp_path: Path, count: str, code: str | None
) -> None:
    page = Page()
    if code is None:
        empty = ElementTree.parse(FIXTURES / "job_results_empty.html")
        assert empty.findtext(".//div/p") == count
    page.counter = count
    page.results = []
    with board_for(page, tmp_path).open_reading() as reader:
        if code is None:
            assert reader.search(QUERY) == ()
        else:
            with pytest.raises(DomainError, match=code):
                reader.search(QUERY)


def test_detail_extracts_company_signals_and_keeps_current_detail_fields(
    tmp_path: Path,
) -> None:
    page = Page()
    page.detail()
    page.children[DETAIL_DESCRIPTION_SELECTOR] = Locator(
        Node("Requisitos\nPuesto  Python y SQL.\n\nSe ofrece trabajo remoto.")
    )
    with board_for(page, tmp_path).open_reading() as reader:
        offer = reader.open_offer(make_card("123"))

    assert offer.title == "Backend Developer"
    assert (
        offer.description
        == "Requisitos\nPuesto Python y SQL.\n\nSe ofrece trabajo remoto."
    )
    assert offer.location == "Villaejemplo"
    assert offer.modality is Modality.REMOTE
    assert offer.contract_type == "Jornada completa"
    assert offer.company_size == (51, 200)
    assert offer.company_trust_signals == (
        CompanyTrustSignal.VERIFIED_PAGE,
        CompanyTrustSignal.EMPLOYEE_COUNT,
        CompanyTrustSignal.COMPANY_AGE,
        CompanyTrustSignal.REPOST,
    )
    assert offer.salary_min is offer.salary_max is offer.seniority is None


@pytest.mark.parametrize(
    ("word", "modality"), list(MODALITY_WORDS.items()) + [("Modalidad remota", None)]
)
def test_detail_modality_uses_exact_words(
    tmp_path: Path, word: str, modality: Modality | None
) -> None:
    page = Page()
    page.detail(fixture="job_detail_no_signals.html")
    page.children[DETAIL_MODALITY_SELECTOR] = Locator(Node(word))
    page.children[DETAIL_CONTRACT_TYPE_SELECTOR] = Locator()
    page.children[DETAIL_LOCATION_SELECTOR] = Locator()
    with board_for(page, tmp_path).open_reading() as reader:
        offer = reader.open_offer(make_card("123", location=None))

    assert offer.modality is modality
    assert offer.contract_type is offer.company_size is offer.location is None
    assert offer.company_trust_signals == ()


@pytest.mark.parametrize(
    ("selector", "field"),
    [
        (DETAIL_DESCRIPTION_SELECTOR, "description"),
        (DETAIL_COMPANY_SELECTOR, "company"),
    ],
)
def test_invalid_detail_without_required_fields(
    tmp_path: Path, selector: str, field: str
) -> None:
    page = Page()
    page.detail()
    del page.children[selector]
    with (
        board_for(page, tmp_path).open_reading() as reader,
        pytest.raises(DomainError, match="offer.invalid") as raised,
    ):
        reader.open_offer(make_card("123"))
    assert raised.value.field == field


def test_detail_cannot_take_data_from_another_offer_after_redirect(
    tmp_path: Path,
) -> None:
    page = Page()
    page.detail()
    page.redirects[DETAIL_URL] = "https://www.linkedin.com/jobs/view/432"
    with (
        board_for(page, tmp_path).open_reading() as reader,
        pytest.raises(DomainError, match="offer.invalid") as raised,
    ):
        reader.open_offer(make_card("123"))
    assert raised.value.field == "offer_id"


def test_one_context_and_one_thread_for_session_search_and_details(
    tmp_path: Path,
) -> None:
    page = Page()
    browser = Browser(page)
    session = ChromeLinkedInSession(tmp_path, playwright_factory=browser)
    board = ChromeOfferBoard(
        tmp_path,
        playwright_factory=browser,
        session=session,
        pause=lambda _: None,
    )

    def read() -> None:
        with board.open_reading() as reader:
            session.check()
            (card,) = reader.search(QUERY)
            page.detail()
            assert reader.open_offer(card).offer_id == "123"

    async def from_notebook() -> None:
        run_outside_event_loop(read)
        assert page.threads != {get_ident()}

    asyncio.run(from_notebook())

    assert browser.launches == [(str(tmp_path), "chrome", False)]
    assert browser.pages == 1 and browser.closed
    assert len(page.threads) == 1
    assert page.events[:2] == [f"goto {FEED_URL}", f"goto {SEARCH_BASE_URL}"]
