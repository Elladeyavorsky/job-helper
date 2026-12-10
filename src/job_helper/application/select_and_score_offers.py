"""Caso de uso: descartar las ofertas excluidas y puntuar y repartir el resto."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_memory import MEMORY_UNREACHABLE, OfferMemory
from job_helper.application.offer_scorer import OfferScorer
from job_helper.application.offer_source import OfferSource
from job_helper.application.offer_store import OfferStore
from job_helper.application.offer_summaries import (
    LeftOutOfferSummary,
    OfferSummary,
    ScoredOfferSummary,
    UnscoredOfferSummary,
    summarize_left_out,
    summarize_offer,
    summarize_scored,
)
from job_helper.application.profile_source import ProfileSource
from job_helper.application.scoring_retry import score_with_retry
from job_helper.domain import (
    SIMILAR_OFFERS_LIMIT,
    DomainError,
    Offer,
    OfferStatus,
    ScoredOffer,
    SimilarOffer,
    StoredScore,
    TrackedOffer,
    memory_changes,
    rank_offers,
    record_sighting,
    reuse_score,
    review_offers,
    scoring_fingerprint,
    similar_offers,
)


@dataclass(frozen=True, kw_only=True)
class SelectedAndScoredOffers:
    """Cada oferta de la fuente está en exactamente uno de los cuatro grupos.

    `best` y `left_out` van de mayor a menor total; `rejected` y `unscored`, en
    el orden de la fuente. `memory_available` es `False` si la memoria de
    ofertas dejó de responder en algún momento de la ejecución.
    """

    best: tuple[ScoredOfferSummary, ...]
    left_out: tuple[LeftOutOfferSummary, ...]
    rejected: tuple[OfferSummary, ...]
    unscored: tuple[UnscoredOfferSummary, ...]
    memory_available: bool


class SelectAndScoreOffers:
    """Carga perfil, criterios, ofertas y guardadas; puntúa solo las aceptadas.

    Antes de puntuar, la memoria de ofertas se pone al día con las marcadas.
    Cada aceptada se puntúa con sus parecidas de la memoria, que entran en la
    huella. Una nota guardada con la misma huella se reutiliza. Una respuesta
    no válida se pide una vez más; el resto de errores sube y no se guarda
    nada. Si la memoria no responde, la ejecución sigue sin ella hasta el final.
    """

    def __init__(
        self,
        *,
        profiles: ProfileSource,
        criteria: CriteriaSource,
        offers: OfferSource,
        scorer: OfferScorer,
        store: OfferStore,
        memory: OfferMemory,
        today: Callable[[], date],
    ) -> None:
        self._profiles = profiles
        self._criteria = criteria
        self._offers = offers
        self._scorer = scorer
        self._store = store
        self._memory = memory
        self._today = today

    def execute(self) -> SelectedAndScoredOffers:
        profile = self._profiles.load_profile()
        criteria = self._criteria.load_criteria()
        offers = self._offers.load_offers()
        tracked = self._store.load_tracked_offers()
        memory_available = self._update_memory(tracked)
        review = review_offers(offers, criteria, tracked)
        today = self._today()
        scored: list[ScoredOffer] = []
        unscored: list[UnscoredOfferSummary] = []
        records: list[TrackedOffer] = []
        for sighting in review.accepted:
            # Tras el primer fallo de la memoria no se la vuelve a llamar.
            found = self._find_similar(sighting.offer) if memory_available else None
            if found is None:
                memory_available = False
            similar = found or ()
            fingerprint = scoring_fingerprint(
                offer=sighting.offer,
                profile=profile,
                criteria=criteria,
                model=self._scorer.model,
                similar=similar,
            )
            result = reuse_score(
                sighting, fingerprint=fingerprint, rubric=criteria.rubric
            ) or score_with_retry(
                scorer=self._scorer,
                offer=sighting.offer,
                profile=profile,
                criteria=criteria,
                similar=similar,
            )
            if isinstance(result, ScoredOffer):
                scored.append(result)
                status = OfferStatus.SCORED
                score = StoredScore(
                    aspects=result.aspects,
                    total=result.total,
                    fingerprint=fingerprint,
                )
            else:
                unscored.append(result)
                status = OfferStatus.SEEN
                score = None
            records.append(
                record_sighting(sighting, status=status, score=score, today=today)
            )
        records.extend(
            record_sighting(
                sighting, status=OfferStatus.REJECTED, score=None, today=today
            )
            for sighting in review.rejected_sightings
        )
        ranking = rank_offers(scored, fit_threshold=criteria.limits.fit_threshold)
        # Una sola escritura, al final: si algo falla antes, no cambia nada.
        if records:
            self._store.save_tracked_offers(records)
        return SelectedAndScoredOffers(
            best=tuple(summarize_scored(item) for item in ranking.best),
            left_out=tuple(summarize_left_out(item) for item in ranking.left_out),
            rejected=tuple(
                summarize_offer(rejected.offer, rejected.rejections)
                for rejected in review.rejected
            ),
            unscored=tuple(unscored),
            memory_available=memory_available,
        )

    def _update_memory(self, tracked: tuple[TrackedOffer, ...]) -> bool:
        """Guarda las marcadas que faltan o cambiaron y saca las que ya no lo están.

        Devuelve `False` si la memoria no responde.
        """
        try:
            changes = memory_changes(tracked, self._memory.remembered_marks())
            for offer in changes.remember:
                self._memory.remember(offer)
            for offer_id in changes.forget:
                self._memory.forget(offer_id)
        except DomainError as error:
            if error.code != MEMORY_UNREACHABLE:
                raise
            return False
        return True

    def _find_similar(self, offer: Offer) -> tuple[SimilarOffer, ...] | None:
        """Las parecidas de la memoria; `None` si la memoria no responde."""
        try:
            found = self._memory.find_similar(offer, limit=SIMILAR_OFFERS_LIMIT)
        except DomainError as error:
            if error.code != MEMORY_UNREACHABLE:
                raise
            return None
        return similar_offers(offer, found)
