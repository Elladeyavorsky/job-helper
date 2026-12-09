"""Infraestructura: adaptadores de navegador."""

from job_helper.infrastructure.browser.chrome_linkedin_session import (
    ChromeLinkedInSession,
)
from job_helper.infrastructure.browser.chrome_offer_board import ChromeOfferBoard

__all__ = ["ChromeLinkedInSession", "ChromeOfferBoard"]
