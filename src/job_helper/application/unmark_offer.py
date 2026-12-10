"""Caso de uso: quitar la marca a una oferta guardada."""

from job_helper.application.offer_memory import MEMORY_UNREACHABLE, OfferMemory
from job_helper.application.offer_store import OfferStore
from job_helper.application.offer_summaries import OfferMarkSummary, summarize_mark
from job_helper.domain import DomainError, fail, find_by_offer_id


class UnmarkOffer:
    """Deja la oferta sin marca, la tuviera o no.

    Si tenía marca, la saca también de la memoria. Si la memoria no responde, el
    cambio queda guardado igual.
    """

    def __init__(self, *, store: OfferStore, memory: OfferMemory) -> None:
        self._store = store
        self._memory = memory

    def execute(self, *, offer_id: str) -> OfferMarkSummary:
        tracked = find_by_offer_id(self._store.load_tracked_offers(), offer_id)
        if tracked is None:
            fail("mark", "unknown", field="offer_id")
        self._store.save_offer_mark(tracked.key, None)
        memory_updated = tracked.mark is None or self._forget(tracked.identity.offer_id)
        return summarize_mark(tracked.with_mark(None), memory_updated=memory_updated)

    def _forget(self, offer_id: str) -> bool:
        try:
            self._memory.forget(offer_id)
        except DomainError as error:
            if error.code != MEMORY_UNREACHABLE:
                raise
            return False
        return True
