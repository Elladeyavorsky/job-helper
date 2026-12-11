"""Caso de uso: marcar una oferta guardada."""

from job_helper.application.offer_memory import MEMORY_UNREACHABLE, OfferMemory
from job_helper.application.offer_store import OfferStore
from job_helper.application.offer_summaries import OfferMarkSummary, summarize_mark
from job_helper.domain import (
    DomainError,
    OfferMark,
    TrackedOffer,
    fail,
    find_by_offer_id,
    marked_offer,
)
from job_helper.domain.text_match import normalize


class MarkOffer:
    """Pone o cambia la marca; la comprueba antes de leer las guardadas.

    Guarda la marca y después deja la oferta en la memoria con ella. Si la
    memoria no responde, la marca queda guardada igual.
    """

    def __init__(self, *, store: OfferStore, memory: OfferMemory) -> None:
        self._store = store
        self._memory = memory

    def saved_offers(self) -> tuple[OfferMarkSummary, ...]:
        """Lee del historial la primera oferta de cada identificador y su marca."""
        summaries: dict[str, OfferMarkSummary] = {}
        for tracked in self._store.load_tracked_offers():
            key = normalize(tracked.identity.offer_id)
            if key not in summaries:
                summaries[key] = summarize_mark(tracked, memory_updated=True)
        return tuple(reversed(summaries.values()))

    def execute(self, *, offer_id: str, mark: str) -> OfferMarkSummary:
        try:
            offer_mark = OfferMark(mark)
        except ValueError as error:
            fail("mark", "invalid", field="mark", cause=error)
        tracked = find_by_offer_id(self._store.load_tracked_offers(), offer_id)
        if tracked is None:
            fail("mark", "unknown", field="offer_id")
        self._store.save_offer_mark(tracked.key, offer_mark)
        marked = tracked.with_mark(offer_mark)
        return summarize_mark(marked, memory_updated=self._remember(marked))

    def _remember(self, tracked: TrackedOffer) -> bool:
        offer = marked_offer(tracked)
        if offer is None:
            return True
        try:
            self._memory.remember(offer)
        except DomainError as error:
            if error.code != MEMORY_UNREACHABLE:
                raise
            return False
        return True
