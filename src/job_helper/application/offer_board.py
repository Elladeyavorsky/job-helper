"""Puerto de lectura de las ofertas de LinkedIn."""

from typing import Protocol

from job_helper.domain import Offer, SearchQuery


class OfferBoard(Protocol):
    """Portal donde se buscan y se abren ofertas.

    Cada llamada es un intento y la implementación no reintenta por su cuenta. Un
    captcha o una verificación se avisan con `DomainError` de código
    `linkedin.captcha` o `linkedin.verification`.
    """

    def search(self, query: SearchQuery) -> tuple[str, ...]:
        """Las URL de los resultados de la búsqueda, en su orden."""
        ...

    def open_offer(self, url: str) -> Offer:
        """La oferta de esa URL."""
        ...
