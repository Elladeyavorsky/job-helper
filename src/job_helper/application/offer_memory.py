"""Puerto de la memoria de ofertas marcadas."""

from collections.abc import Mapping
from typing import Protocol

from job_helper.domain import MarkedOffer, Offer, OfferMark, SimilarOffer

# Código del único fallo de la memoria que no para un caso de uso.
MEMORY_UNREACHABLE = "memory.unreachable"


class OfferMemory(Protocol):
    """Donde se recuerdan las ofertas marcadas para buscar las parecidas.

    Cada operación lanza `DomainError` con `memory.unreachable` si la memoria no
    responde.
    """

    def remembered_marks(self) -> Mapping[str, OfferMark]:
        """La marca de cada oferta recordada, por su `offer_id`."""
        ...

    def remember(self, offer: MarkedOffer) -> None:
        """Recuerda la oferta; sustituye la entrada que tuviera ese `offer_id`."""
        ...

    def forget(self, offer_id: str) -> None:
        """Olvida la oferta con ese `offer_id`; si no está, no cambia nada."""
        ...

    def find_similar(self, offer: Offer, *, limit: int) -> tuple[SimilarOffer, ...]:
        """Las recordadas más parecidas a la oferta, de más a menos parecida.

        Como mucho `limit`, sin contar la propia oferta, que puede venir además.
        """
        ...
