"""Portal de ofertas de LinkedIn leído con Google Chrome y un perfil persistente."""

import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from job_helper.application import OfferBoard
from job_helper.domain import Modality, Offer, OfferCard, SearchQuery, fail
from job_helper.infrastructure.browser.chrome_profile import (
    is_login_page,
    open_chrome_context,
    run_outside_event_loop,
)
from job_helper.infrastructure.browser.linkedin_search_url import search_url
from job_helper.infrastructure.browser.linkedin_selectors import (
    CAPTCHA_SELECTOR,
    CARD_ID_ATTRIBUTES,
    CARD_SELECTOR,
    COMPANY_SELECTOR,
    DETAIL_COMPANY_SELECTOR,
    DETAIL_CONTRACT_TYPE_SELECTOR,
    DETAIL_DESCRIPTION_SELECTOR,
    DETAIL_LOCATION_SELECTOR,
    DETAIL_MODALITY_SELECTOR,
    DETAIL_TITLE_PATTERN,
    DETAIL_WAIT_MS,
    LINKEDIN_HOST,
    LOCATION_SELECTOR,
    LOCATION_SEPARATOR,
    MODALITY_WORDS,
    OFFER_PATH_PATTERN,
    OFFER_URL_TEMPLATE,
    TITLE_SELECTOR,
    VERIFICATION_PATH_PARTS,
)


class ChromeOfferBoard(OfferBoard):
    """Lee la primera página de resultados de LinkedIn; cada `search` es un intento."""

    def __init__(
        self,
        profile_path: Path,
        *,
        playwright_factory: Callable[[], Any] = sync_playwright,
    ) -> None:
        self._profile_path = profile_path
        self._playwright_factory = playwright_factory

    def search(self, query: SearchQuery) -> tuple[OfferCard, ...]:
        return run_outside_event_loop(lambda: self._search(query))

    def open_offer(self, url: str) -> Offer:
        offer_id = _offer_id(url)
        return run_outside_event_loop(lambda: self._open_offer(url, offer_id))

    def _search(self, query: SearchQuery) -> tuple[OfferCard, ...]:
        with open_chrome_context(self._profile_path, self._playwright_factory) as ctx:
            page = ctx.new_page()
            page.goto(search_url(query))
            _check_page(page)
            cards = (_read_card(card) for card in page.locator(CARD_SELECTOR).all())
            return _without_repeated_offers(card for card in cards if card is not None)

    def _open_offer(self, url: str, offer_id: str) -> Offer:
        with open_chrome_context(self._profile_path, self._playwright_factory) as ctx:
            page = ctx.new_page()
            page.goto(url)
            _check_page(page)
            _wait_for_description(page)
            title = _detail_title(page)
            if not title:
                fail("offer", "invalid", field="title")
            company = _text(page, DETAIL_COMPANY_SELECTOR)
            if not company:
                fail("offer", "invalid", field="company")
            description = _text(page, DETAIL_DESCRIPTION_SELECTOR)
            if not description:
                fail("offer", "invalid", field="description")
            location = _text(page, DETAIL_LOCATION_SELECTOR).split(LOCATION_SEPARATOR)[
                0
            ]
            return Offer(
                offer_id=offer_id,
                url=url,
                title=title,
                company=company,
                description=description,
                location=location.strip() or None,
                modality=_modality(_text(page, DETAIL_MODALITY_SELECTOR)),
                contract_type=_text(page, DETAIL_CONTRACT_TYPE_SELECTOR) or None,
            )


def _wait_for_description(page: Any) -> None:
    """Espera a que la página pinte la oferta; si no llega, la lectura falla después."""
    try:
        page.wait_for_selector(DETAIL_DESCRIPTION_SELECTOR, timeout=DETAIL_WAIT_MS)
    except PlaywrightTimeoutError:
        pass


def _detail_title(page: Any) -> str:
    match = DETAIL_TITLE_PATTERN.match(" ".join(page.title().split()))
    return match.group("title") if match else ""


def _offer_id(url: str) -> str:
    match = OFFER_PATH_PATTERN.search(urlsplit(url).path)
    if match is None:
        fail("offer", "invalid", field="offer_id")
    return match.group(1)


def _modality(text: str) -> Modality | None:
    found = {
        modality
        for word, modality in MODALITY_WORDS.items()
        if re.search(rf"\b{re.escape(word)}\b", text, re.IGNORECASE)
    }
    return found.pop() if len(found) == 1 else None


def _without_repeated_offers(cards: Iterable[OfferCard]) -> tuple[OfferCard, ...]:
    seen: set[str] = set()
    unique: list[OfferCard] = []
    for card in cards:
        if card.offer_id not in seen:
            seen.add(card.offer_id)
            unique.append(card)
    return tuple(unique)


def _check_page(page: Any) -> None:
    if is_login_page(page.url):
        fail("linkedin", "session", source=LINKEDIN_HOST)
    if any(part in page.url for part in VERIFICATION_PATH_PARTS):
        fail("linkedin", "verification", source=LINKEDIN_HOST)
    if page.locator(CAPTCHA_SELECTOR).count() > 0:
        fail("linkedin", "captcha", source=LINKEDIN_HOST)


def _read_card(card: Any) -> OfferCard | None:
    offer_id = _first_attribute(card)
    title = _text(card, TITLE_SELECTOR)
    company = _text(card, COMPANY_SELECTOR)
    if not offer_id or not title or not company:
        return None
    return OfferCard(
        offer_id=offer_id,
        url=OFFER_URL_TEMPLATE.format(offer_id=offer_id),
        title=title,
        company=company,
        location=_text(card, LOCATION_SELECTOR) or None,
    )


def _first_attribute(card: Any) -> str:
    for name in CARD_ID_ATTRIBUTES:
        value = card.get_attribute(name)
        if value and value.strip():
            return value.strip()
    return ""


def _text(card: Any, selector: str) -> str:
    element = card.locator(selector)
    if element.count() == 0:
        return ""
    return " ".join(element.first.inner_text().split())
