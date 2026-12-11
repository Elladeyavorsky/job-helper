"""Resultado de una selección con shortlist y el uso de la memoria que comparten."""

from collections.abc import Sequence
from dataclasses import dataclass

from job_helper.application.offer_memory import MEMORY_UNREACHABLE, OfferMemory
from job_helper.application.offer_summaries import (
    LeftOutOfferSummary,
    OfferSummary,
    ScoredOfferSummary,
    summarize_left_out,
    summarize_scored,
)
from job_helper.domain import (
    SIMILAR_OFFERS_LIMIT,
    DomainError,
    Offer,
    OfferRanking,
    SimilarOffer,
    TrackedOffer,
    memory_changes,
    similar_offers,
)


@dataclass(frozen=True, kw_only=True)
class SelectedAndScoredOffers:
    """Las ofertas de la ejecución repartidas en tres grupos.

    `best` es la shortlist: como mucho cinco, de mayor a menor total, con los
    empates en el orden de entrada. `left_out` va también de mayor a menor;
    `rejected`, en el orden de entrada. `memory_available` es `False` si la
    memoria de ofertas dejó de responder en algún momento.
    """

    best: tuple[ScoredOfferSummary, ...]
    left_out: tuple[LeftOutOfferSummary, ...]
    rejected: tuple[OfferSummary, ...]
    memory_available: bool


def update_memory(memory: OfferMemory, tracked: Sequence[TrackedOffer]) -> bool:
    """Pone la memoria al día con las marcadas; `False` si no responde."""
    try:
        changes = memory_changes(tracked, memory.remembered_marks())
        for offer in changes.remember:
            memory.remember(offer)
        for offer_id in changes.forget:
            memory.forget(offer_id)
    except DomainError as error:
        if error.code != MEMORY_UNREACHABLE:
            raise
        return False
    return True


def shortlist_result(
    ranking: OfferRanking,
    rejected: tuple[OfferSummary, ...],
    *,
    memory: OfferMemory,
    memory_available: bool,
) -> SelectedAndScoredOffers:
    """El resultado, con las parecidas marcadas de cada oferta de la shortlist.

    Las parecidas solo informan: la nota ya está puesta y no cambia.
    """
    best: list[ScoredOfferSummary] = []
    for item in ranking.best:
        similar: tuple[SimilarOffer, ...] = ()
        if memory_available:
            found = _find_similar(memory, item.offer)
            if found is None:
                memory_available = False
            else:
                similar = found
        best.append(summarize_scored(item, similar))
    return SelectedAndScoredOffers(
        best=tuple(best),
        left_out=tuple(summarize_left_out(item) for item in ranking.left_out),
        rejected=rejected,
        memory_available=memory_available,
    )


def _find_similar(memory: OfferMemory, offer: Offer) -> tuple[SimilarOffer, ...] | None:
    try:
        found = memory.find_similar(offer, limit=SIMILAR_OFFERS_LIMIT)
    except DomainError as error:
        if error.code != MEMORY_UNREACHABLE:
            raise
        return None
    return similar_offers(offer, found)
