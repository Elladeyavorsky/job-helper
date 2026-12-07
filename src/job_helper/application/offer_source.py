"""Puerto de carga de las ofertas."""

from typing import Protocol

from job_helper.domain import Offer


class OfferSource(Protocol):
    """Origen de las ofertas de empleo."""

    def load_offers(self) -> tuple[Offer, ...]:
        """Carga las ofertas o lanza `DomainError`."""
        ...
