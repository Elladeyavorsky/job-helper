"""Portal de empleo de LinkedIn con un contexto de Chrome por lectura."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from time import sleep
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from job_helper.application import OfferBoard, OfferReader
from job_helper.domain import (
    Modality,
    Offer,
    OfferCard,
    SearchQuery,
    company_details,
    fail,
)
from job_helper.domain.text_match import normalize
from job_helper.infrastructure.browser.chrome_linkedin_session import (
    ChromeLinkedInSession,
)
from job_helper.infrastructure.browser.chrome_profile import (
    observe_linkedin_risk,
    open_chrome_context,
)
from job_helper.infrastructure.browser.linkedin_search_url import search_url
from job_helper.infrastructure.browser.linkedin_selectors import (
    ALL_FILTERS,
    CARD_COMPANY_POSITION,
    CARD_ID_ATTRIBUTE,
    CARD_ID_PATTERN,
    CARD_LOCATION_POSITION,
    CARD_PARAGRAPH_SELECTOR,
    CARD_SELECTOR,
    CARD_TITLE_POSITION,
    CARD_TITLE_SELECTOR,
    DATE_LABELS,
    DETAIL_COMPANY_SELECTOR,
    DETAIL_CONTRACT_TYPE_SELECTOR,
    DETAIL_DESCRIPTION_SELECTOR,
    DETAIL_LOCATION_SELECTOR,
    DETAIL_MODALITY_SELECTOR,
    DETAIL_TITLE_PATTERN,
    DETAIL_WAIT_MS,
    FILTER_PANEL,
    LINKEDIN_HOST,
    LOCATION_ATTEMPTS,
    LOCATION_INPUT,
    LOCATION_OPTION,
    LOCATION_POPUP,
    LOCATION_POPUP_OPTION,
    LOCATION_SEPARATOR,
    LOCATION_TRIGGER,
    MODALITY_WORDS,
    OFFER_CONTAINER,
    OFFER_LINK,
    OFFER_PATH_PATTERN,
    OFFER_URL_TEMPLATE,
    OLD_CARD_COMPANY,
    OLD_CARD_ID,
    OLD_CARD_LOCATION,
    OLD_CARD_SELECTOR,
    OLD_INTERFACE_SELECTOR,
    QUERY_SELECTOR,
    RESULTS_COUNT_PATTERN,
    RESULTS_HEADER_SELECTOR,
    RESULTS_READY_SELECTOR,
    RESULTS_URL_GLOB,
    SCROLL_PIXELS,
    SCROLL_STEPS,
    SEARCH_BASE_URL,
    SEARCH_WAIT_MS,
    SHOW_RESULTS,
    STABILITY_ATTEMPTS,
    UPDATING_TEXT,
)


class ChromeOfferBoard(OfferBoard):
    """Abre una página que comparte la comprobación de sesión y toda la lectura."""

    def __init__(
        self,
        profile_path: Path,
        *,
        session: ChromeLinkedInSession | None = None,
        playwright_factory: Callable[[], Any] = sync_playwright,
        pause: Callable[[float], None] = sleep,
    ) -> None:
        self._profile_path = profile_path
        self._session = session
        self._playwright_factory = playwright_factory
        self._pause = pause

    @contextmanager
    def open_reading(self) -> Iterator[OfferReader]:
        with open_chrome_context(
            self._profile_path, self._playwright_factory
        ) as context:
            page = context.new_page()
            session_page = (
                self._session.use_page(page) if self._session else nullcontext()
            )
            with session_page:
                yield _ChromeOfferReader(page, self._pause)


class _ChromeOfferReader:
    def __init__(self, page: Any, pause: Callable[[float], None]) -> None:
        self._page = page
        self._pause = pause

    def search(self, query: SearchQuery) -> tuple[OfferCard, ...]:
        """Busca en la interfaz y acumula las tarjetas antes y después de cada scroll."""
        try:
            self._navigate(SEARCH_BASE_URL)
            self._pause(0.5)
            observe_linkedin_risk(self._page)
            box = self._page.locator(QUERY_SELECTOR)
            if not box.count() and self._has_old_interface():
                self._navigate(search_url(query))
                self._page.wait_for_selector(
                    RESULTS_READY_SELECTOR, timeout=SEARCH_WAIT_MS
                )
                observe_linkedin_risk(self._page)
            else:
                self._fill_query(box.first, query.keywords)
                self._choose_location(query.location)
                self._choose_date(query.posted_within)
                self._wait_until_stable()
            return self._collect_cards()
        except PlaywrightError as error:
            observe_linkedin_risk(self._page)
            fail("linkedin", "search", source=LINKEDIN_HOST, cause=error)

    def _navigate(self, url: str) -> None:
        self._page.goto(url, wait_until="domcontentloaded", timeout=SEARCH_WAIT_MS)
        observe_linkedin_risk(self._page)

    def _has_old_interface(self) -> bool:
        url = urlsplit(self._page.url)
        return (
            _is_linkedin_host(url.hostname)
            and url.path.startswith("/jobs")
            and self._page.locator(OLD_INTERFACE_SELECTOR).count() > 0
        )

    def _fill_query(self, box: Any, keywords: str) -> None:
        box.fill(keywords, timeout=SEARCH_WAIT_MS)
        observe_linkedin_risk(self._page)
        box.press("Enter", timeout=SEARCH_WAIT_MS)
        self._page.wait_for_url(
            RESULTS_URL_GLOB, wait_until="domcontentloaded", timeout=SEARCH_WAIT_MS
        )
        observe_linkedin_risk(self._page)

    def _choose_location(self, location: str) -> None:
        self._page.locator(LOCATION_TRIGGER).first.click(timeout=SEARCH_WAIT_MS)
        observe_linkedin_risk(self._page)
        editor = self._page.locator(LOCATION_INPUT).first
        # LinkedIn puede abrir el desplegable con la ubicación anterior en el editor.
        editor.fill("", timeout=SEARCH_WAIT_MS)
        observe_linkedin_risk(self._page)
        editor.fill(location, timeout=SEARCH_WAIT_MS)
        expected = normalize(location)
        suggestions = self._page.locator(LOCATION_OPTION).or_(
            editor.locator(LOCATION_POPUP).locator(LOCATION_POPUP_OPTION)
        )
        for _ in range(LOCATION_ATTEMPTS):
            self._pause(0.5)
            observe_linkedin_risk(self._page)
            for option in suggestions.all():
                if normalize(option.inner_text(timeout=SEARCH_WAIT_MS)).startswith(
                    expected
                ):
                    option.click(timeout=SEARCH_WAIT_MS)
                    observe_linkedin_risk(self._page)
                    return
        fail("linkedin", "location_not_found", source=LINKEDIN_HOST)

    def _choose_date(self, posted_within: str) -> None:
        labels = DATE_LABELS.get(posted_within)
        if labels is None:
            fail("linkedin", "search", source=LINKEDIN_HOST, field="posted_within")
        self._page.locator(ALL_FILTERS).first.click(timeout=SEARCH_WAIT_MS)
        observe_linkedin_risk(self._page)
        radios = [f'input[type="radio"][aria-label="{label}"]' for label in labels]
        controls = [
            selector
            for radio in radios
            for selector in (f"{radio}:visible", f"{radio} + label:visible")
        ]
        controls.extend(f'label:text-is("{label}"):visible' for label in labels)
        self._page.locator(", ".join(controls)).first.click(timeout=SEARCH_WAIT_MS)
        observe_linkedin_risk(self._page)
        panel = self._page.locator(FILTER_PANEL)
        submit = panel.get_by_role("link", name=SHOW_RESULTS).or_(
            panel.get_by_role("button", name=SHOW_RESULTS)
        )
        submit.first.click(timeout=SEARCH_WAIT_MS)
        observe_linkedin_risk(self._page)

    def _counter(self) -> str | None:
        match = RESULTS_COUNT_PATTERN.search(_text(self._page, RESULTS_HEADER_SELECTOR))
        return match.group() if match else None

    def _wait_until_stable(self) -> None:
        previous = None
        updating = self._page.get_by_text(UPDATING_TEXT)
        for _ in range(STABILITY_ATTEMPTS):
            self._pause(1)
            observe_linkedin_risk(self._page)
            count = (
                None
                if any(item.is_visible() for item in updating.all())
                else self._counter()
            )
            if count is not None and count == previous:
                return
            previous = count
        fail("linkedin", "unstable", source=LINKEDIN_HOST)

    def _collect_cards(self) -> tuple[OfferCard, ...]:
        cards = {card.offer_id: card for card in _page_cards(self._page)}
        for _ in range(SCROLL_STEPS):
            self._page.mouse.wheel(0, SCROLL_PIXELS)
            self._pause(0.5)
            observe_linkedin_risk(self._page)
            for card in _page_cards(self._page):
                cards.setdefault(card.offer_id, card)
        if not cards and self._counter() != "0":
            fail("linkedin", "malformed", source=LINKEDIN_HOST)
        return tuple(cards.values())

    def open_offer(self, card: OfferCard) -> Offer:
        """Lee el detalle y los datos de empresa en la misma página de la sesión."""
        url = OFFER_URL_TEMPLATE.format(offer_id=card.offer_id)
        try:
            self._navigate(url)
            self._page.wait_for_selector(
                DETAIL_DESCRIPTION_SELECTOR, timeout=DETAIL_WAIT_MS
            )
            self._pause(0.5)
            observe_linkedin_risk(self._page)
            return self._read_detail(card, url)
        except PlaywrightTimeoutError as error:
            observe_linkedin_risk(self._page)
            fail("offer", "invalid", field="description", cause=error)
        except PlaywrightError:
            observe_linkedin_risk(self._page)
            raise

    def _read_detail(self, card: OfferCard, url: str) -> Offer:
        current = urlsplit(self._page.url)
        path_match = OFFER_PATH_PATTERN.fullmatch(current.path)
        if (
            not _is_linkedin_host(current.hostname)
            or not path_match
            or path_match.group(1) != card.offer_id
        ):
            fail("offer", "invalid", field="offer_id")
        title = _detail_title(self._page)
        company = _text(self._page, DETAIL_COMPANY_SELECTOR)
        description = _text(self._page, DETAIL_DESCRIPTION_SELECTOR, keep_lines=True)
        location = _text(self._page, DETAIL_LOCATION_SELECTOR).split(
            LOCATION_SEPARATOR
        )[0]
        modality = _modality(_text(self._page, DETAIL_MODALITY_SELECTOR))
        contract = _text(self._page, DETAIL_CONTRACT_TYPE_SELECTOR)
        details = company_details(self._page.content())
        observe_linkedin_risk(self._page)
        if not description:
            fail("offer", "invalid", field="description")
        return Offer(
            offer_id=card.offer_id,
            url=url,
            title=title,
            company=company,
            description=description,
            location=location.strip() or card.location,
            modality=modality,
            contract_type=contract or None,
            company_trust_signals=details.trust_signals,
            company_size=details.size,
        )


def _is_linkedin_host(host: str | None) -> bool:
    return host is not None and (
        host == LINKEDIN_HOST or host.endswith("." + LINKEDIN_HOST)
    )


def _detail_title(page: Any) -> str:
    match = DETAIL_TITLE_PATTERN.match(" ".join(page.title().split()))
    return match.group("title") if match else _text(page, "main h1")


def _modality(text: str) -> Modality | None:
    return MODALITY_WORDS.get(text.casefold())


def _page_cards(page: Any) -> list[OfferCard]:
    cards = [
        card
        for node in page.locator(CARD_SELECTOR).all()
        if (card := _component_card(node)) is not None
    ]
    if cards:
        return cards
    for node in page.locator(OLD_CARD_SELECTOR).all():
        offer_id = node.get_attribute(OLD_CARD_ID) or ""
        link = node.locator(OFFER_LINK)
        if offer_id.isdecimal() and link.count():
            card = _linked_card(offer_id, link.first, node)
            if card is not None:
                cards.append(card)
    if cards:
        return cards
    for link in page.locator(OFFER_LINK).all():
        url = urlsplit(link.get_attribute("href") or "")
        if url.netloc and not _is_linkedin_host(url.hostname):
            continue
        match = OFFER_PATH_PATTERN.fullmatch(url.path)
        container = link.locator(OFFER_CONTAINER)
        if match and container.count():
            card = _linked_card(match.group(1), link, container.first)
            if card is not None:
                cards.append(card)
    return cards


def _component_card(node: Any) -> OfferCard | None:
    match = CARD_ID_PATTERN.fullmatch(
        (node.get_attribute(CARD_ID_ATTRIBUTE) or "").strip()
    )
    if not match:
        return None
    paragraphs = node.locator(CARD_PARAGRAPH_SELECTOR)
    title_node = paragraphs.nth(CARD_TITLE_POSITION)
    title = _text(title_node, CARD_TITLE_SELECTOR) if paragraphs.count() else ""
    return _card(
        match.group(1),
        title,
        _paragraph_text(paragraphs, CARD_COMPANY_POSITION),
        _paragraph_text(paragraphs, CARD_LOCATION_POSITION),
    )


def _linked_card(offer_id: str, link: Any, node: Any) -> OfferCard | None:
    titles = link.locator(CARD_TITLE_SELECTOR)
    title = _first_line(titles.first if titles.count() else link)
    lines = [
        " ".join(line.split())
        for line in node.inner_text().splitlines()
        if line.strip()
    ]
    candidates = [line for line in lines if line != title]
    company = _text(node, OLD_CARD_COMPANY) or next(iter(candidates), "")
    location = _text(node, OLD_CARD_LOCATION) or next(
        (line for line in candidates if line != company), ""
    )
    return _card(offer_id, title, company, location)


def _card(offer_id: str, title: str, company: str, location: str) -> OfferCard | None:
    if not title or not company:
        return None
    return OfferCard(
        offer_id=offer_id,
        url=OFFER_URL_TEMPLATE.format(offer_id=offer_id),
        title=title,
        company=company,
        location=location or None,
    )


def _first_line(node: Any) -> str:
    return next(
        (
            " ".join(line.split())
            for line in node.inner_text().splitlines()
            if line.strip()
        ),
        "",
    )


def _paragraph_text(paragraphs: Any, position: int) -> str:
    return (
        _first_line(paragraphs.nth(position)) if paragraphs.count() > position else ""
    )


def _text(root: Any, selector: str, *, keep_lines: bool = False) -> str:
    locator = root.locator(selector)
    if not locator.count():
        return ""
    text = locator.first.inner_text()
    if keep_lines:
        return "\n".join(" ".join(line.split()) for line in text.splitlines()).strip()
    return " ".join(text.split())
