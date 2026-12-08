"""Caso de uso: marcar una oferta guardada."""

from job_helper.application.offer_store import OfferStore
from job_helper.application.offer_summaries import OfferMarkSummary, summarize_mark
from job_helper.domain import OfferMark, fail, find_by_offer_id


class MarkOffer:
    """Pone o cambia la marca; la comprueba antes de leer las guardadas."""

    def __init__(self, *, store: OfferStore) -> None:
        self._store = store

    def execute(self, *, offer_id: str, mark: str) -> OfferMarkSummary:
        try:
            offer_mark = OfferMark(mark)
        except ValueError as error:
            fail("mark", "invalid", field="mark", cause=error)
        tracked = find_by_offer_id(self._store.load_tracked_offers(), offer_id)
        if tracked is None:
            fail("mark", "unknown", field="offer_id")
        marked = tracked.with_mark(offer_mark)
        self._store.save_tracked_offers((marked,))
        return summarize_mark(marked)
