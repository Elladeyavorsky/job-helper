"""Puerto de lectura de las ofertas de LinkedIn."""

from contextlib import AbstractContextManager
from typing import Protocol

from job_helper.domain import Offer, OfferCard, SearchQuery


class OfferReader(Protocol):
    """Una lectura abierta: un solo navegador para todas sus búsquedas y ofertas.

    Cada llamada es un intento y no se reintenta. Tras cada página se buscan
    señales de riesgo: si aparece una, la llamada lanza `DomainError` con
    `linkedin.risk`, la señal en `field` y la URL sin parámetros en `source`.
    """

    def search(self, query: SearchQuery) -> tuple[OfferCard, ...]:
        """Las tarjetas de los resultados de la búsqueda, en su orden y sin repetir."""
        ...

    def open_offer(self, card: OfferCard) -> Offer:
        """La oferta de esa tarjeta, con su detalle."""
        ...


class OfferBoard(Protocol):
    """Portal donde se buscan y se abren ofertas."""

    def open_reading(self) -> AbstractContextManager[OfferReader]:
        """Abre el navegador para una lectura y lo cierra al salir."""
        ...
