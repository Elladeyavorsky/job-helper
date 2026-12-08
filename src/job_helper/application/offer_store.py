"""Puerto de almacenamiento de las ofertas guardadas."""

from collections.abc import Sequence
from typing import Protocol

from job_helper.domain import TrackedOffer


class OfferStore(Protocol):
    """Donde se conservan las ofertas entre ejecuciones."""

    def load_tracked_offers(self) -> tuple[TrackedOffer, ...]:
        """Las guardadas, en el orden en que se guardaron por primera vez.

        Lanza `DomainError` con `store.malformed` si no se pueden leer.
        """
        ...

    def save_tracked_offers(self, offers: Sequence[TrackedOffer]) -> None:
        """Inserta las de `key=None` y actualiza las demás, todas o ninguna."""
        ...
