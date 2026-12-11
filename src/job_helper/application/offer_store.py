"""Puerto de almacenamiento de las ofertas guardadas."""

from collections.abc import Sequence
from typing import Protocol

from job_helper.domain import OfferMark, TrackedOffer


class OfferStore(Protocol):
    """Donde se conservan las ofertas entre ejecuciones."""

    def load_tracked_offers(self) -> tuple[TrackedOffer, ...]:
        """Las guardadas, en el orden en que se guardaron por primera vez.

        Lanza `DomainError` con `store.malformed` si no se pueden leer.
        """
        ...

    def load_known_linkedin_ids(self) -> frozenset[str]:
        """Identificadores que una lectura de LinkedIn no vuelve a abrir.

        Son los de `counts_as_known`: los de LinkedIn ya abiertos y todos los
        guardados antes de conocer el origen.
        """
        ...

    def save_tracked_offers(self, offers: Sequence[TrackedOffer]) -> None:
        """Inserta las de `key=None` y actualiza las demás, todas o ninguna.

        Una nueva se guarda con su marca; en las demás se actualiza todo salvo la
        marca, que puede haber cambiado desde que se leyeron.
        """
        ...

    def save_offer_mark(self, key: int, mark: OfferMark | None) -> None:
        """Cambia solo la marca de la guardada con esa `key`; `None` la quita.

        Si ninguna tiene esa `key`, no cambia nada.
        """
        ...
