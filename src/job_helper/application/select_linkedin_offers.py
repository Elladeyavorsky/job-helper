"""Evalúa las ofertas nuevas de LinkedIn y las que tienen detalle pendiente."""

from collections.abc import Callable
from datetime import date

from job_helper.application.offer_memory import OfferMemory
from job_helper.application.offer_store import OfferStore
from job_helper.application.offer_summaries import summarize_card, summarize_offer
from job_helper.application.read_linkedin_offers import LinkedInReading, partial_records
from job_helper.application.shortlist_result import (
    SelectedAndScoredOffers,
    shortlist_result,
    update_memory,
)
from job_helper.domain import (
    Criteria,
    OfferOrigin,
    OfferStatus,
    ProfileTerms,
    Rejection,
    RejectionReason,
    ScoredOffer,
    StoredScore,
    exclusion_rejections,
    find_linkedin,
    mark_of,
    rank_offers,
    record,
    score_offer,
)

_PENDING = (OfferStatus.OPENED, OfferStatus.PENDING_AFTER_RISK)


class SelectLinkedInOffers:
    """Evalúa con los criterios actuales y guarda los resultados en una escritura."""

    def __init__(
        self, *, store: OfferStore, memory: OfferMemory, today: Callable[[], date]
    ) -> None:
        self._store = store
        self._memory = memory
        self._today = today

    def execute(
        self, reading: LinkedInReading, criteria: Criteria, terms: ProfileTerms
    ) -> tuple[SelectedAndScoredOffers, int]:
        tracked = self._store.load_tracked_offers()
        today = self._today()
        records = partial_records(
            tracked,
            opened=(),
            opened_status=OfferStatus.OPENED,
            excluded=reading.excluded,
            discovered=reading.discovered,
            today=today,
        )
        candidates = [
            (offer, find_linkedin(tracked, offer.offer_id), True)
            for offer in reading.opened
        ]
        candidates.extend(
            (item.offer, item, False)
            for item in tracked
            if item.origin is OfferOrigin.LINKEDIN
            and item.status in (*_PENDING, OfferStatus.EXCLUDED)
            and item.offer is not None
        )
        rejected = [
            summarize_card(item.card, item.rejections) for item in reading.excluded
        ]
        scored: list[ScoredOffer] = []
        pending_reviewed = 0
        for offer, previous, seen_today in candidates:
            mark = mark_of(offer.identity, tracked)
            if mark is not None:
                rejected.append(
                    summarize_offer(offer, (Rejection(reason=RejectionReason(mark)),))
                )
                if not seen_today:
                    continue
                status, score = OfferStatus.OPENED, None
            else:
                if (
                    not seen_today
                    and previous is not None
                    and previous.status in _PENDING
                ):
                    pending_reviewed += 1
                rejections = exclusion_rejections(offer, criteria)
                if rejections:
                    rejected.append(summarize_offer(offer, rejections))
                    status, score = OfferStatus.EXCLUDED, None
                else:
                    result = score_offer(offer, terms, criteria)
                    scored.append(result)
                    status = OfferStatus.SCORED
                    score = StoredScore(total=result.total, aspects=result.aspects)
            records.append(
                record(
                    previous,
                    identity=offer.identity,
                    origin=OfferOrigin.LINKEDIN,
                    status=status,
                    today=today,
                    description=offer.description,
                    offer=offer,
                    score=score,
                    seen_today=seen_today,
                )
            )
        if records:
            self._store.save_tracked_offers(records)
        ranking = rank_offers(
            scored,
            fit_threshold=criteria.limits.fit_threshold,
            hybrid_stack_threshold=criteria.limits.hybrid_stack_threshold,
        )
        memory_available = update_memory(self._memory, tracked)
        return shortlist_result(
            ranking,
            tuple(rejected),
            memory=self._memory,
            memory_available=memory_available,
        ), pending_reviewed
