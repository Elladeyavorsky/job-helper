"""Caso de uso: quitar la marca a una oferta guardada."""

from job_helper.application.offer_store import OfferStore
from job_helper.application.offer_summaries import OfferMarkSummary, summarize_mark
from job_helper.domain import fail, find_by_offer_id


class UnmarkOffer:
    """Deja la oferta sin marca, la tuviera o no."""

    def __init__(self, *, store: OfferStore) -> None:
        self._store = store

    def execute(self, *, offer_id: str) -> OfferMarkSummary:
        tracked = find_by_offer_id(self._store.load_tracked_offers(), offer_id)
        if tracked is None:
            fail("mark", "unknown", field="offer_id")
        unmarked = tracked.with_mark(None)
        self._store.save_tracked_offers((unmarked,))
        return summarize_mark(unmarked)
