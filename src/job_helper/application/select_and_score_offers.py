"""Caso de uso: puntuar las ofertas del fichero local y sacar la shortlist."""

from collections.abc import Callable
from datetime import date

from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_memory import OfferMemory
from job_helper.application.offer_source import OfferSource
from job_helper.application.offer_store import OfferStore
from job_helper.application.offer_summaries import summarize_offer
from job_helper.application.profile_source import ProfileSource
from job_helper.application.shortlist_result import (
    SelectedAndScoredOffers,
    shortlist_result,
    update_memory,
)
from job_helper.domain import (
    OfferOrigin,
    OfferStatus,
    ScoredOffer,
    StoredScore,
    TrackedOffer,
    profile_terms,
    rank_offers,
    record_sighting,
    review_offers,
    score_offer,
)


class SelectAndScoreOffers:
    """Puntúa en cada ejecución las ofertas del fichero que no están descartadas.

    Las ofertas del fichero se vuelven a puntuar siempre, porque la nota es
    determinista; solo las marcadas, en cualquier fila guardada, se descartan
    por su marca. Todo se guarda en una sola escritura al final, con origen
    `local`.
    """

    def __init__(
        self,
        *,
        profiles: ProfileSource,
        criteria: CriteriaSource,
        offers: OfferSource,
        store: OfferStore,
        memory: OfferMemory,
        today: Callable[[], date],
    ) -> None:
        self._profiles = profiles
        self._criteria = criteria
        self._offers = offers
        self._store = store
        self._memory = memory
        self._today = today

    def execute(self) -> SelectedAndScoredOffers:
        terms = profile_terms(self._profiles.load_profile())
        criteria = self._criteria.load_criteria()
        offers = self._offers.load_offers()
        tracked = self._store.load_tracked_offers()
        memory_available = update_memory(self._memory, tracked)
        review = review_offers(offers, criteria, tracked, origin=OfferOrigin.LOCAL)
        today = self._today()
        scored: list[ScoredOffer] = []
        records: list[TrackedOffer] = []
        for sighting in review.accepted:
            result = score_offer(sighting.offer, terms, criteria)
            scored.append(result)
            records.append(
                record_sighting(
                    sighting,
                    status=OfferStatus.SCORED,
                    score=StoredScore(aspects=result.aspects, total=result.total),
                    today=today,
                )
            )
        records.extend(
            record_sighting(
                sighting, status=OfferStatus.EXCLUDED, score=None, today=today
            )
            for sighting in review.rejected_sightings
        )
        ranking = rank_offers(
            scored,
            fit_threshold=criteria.limits.fit_threshold,
            hybrid_stack_threshold=criteria.limits.hybrid_stack_threshold,
        )
        # Una sola escritura, al final: si algo falla antes, no cambia nada.
        if records:
            self._store.save_tracked_offers(records)
        return shortlist_result(
            ranking,
            tuple(
                summarize_offer(rejected.offer, rejected.rejections)
                for rejected in review.rejected
            ),
            memory=self._memory,
            memory_available=memory_available,
        )
