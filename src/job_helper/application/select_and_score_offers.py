"""Caso de uso: descartar las ofertas excluidas y puntuar y repartir el resto."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from job_helper.application.criteria_source import CriteriaSource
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
    OfferStatus,
    ScoredOffer,
    StoredScore,
    TrackedOffer,
    rank_offers,
    record_sighting,
    reuse_score,
    review_offers,
    scoring_fingerprint,
)


@dataclass(frozen=True, kw_only=True)
class SelectedAndScoredOffers:
    """Cada oferta de la fuente está en exactamente uno de los cuatro grupos.

    `best` y `left_out` van de mayor a menor total; `rejected` y `unscored`, en
    el orden de la fuente.
    """

    best: tuple[ScoredOfferSummary, ...]
    left_out: tuple[LeftOutOfferSummary, ...]
    rejected: tuple[OfferSummary, ...]
    unscored: tuple[UnscoredOfferSummary, ...]


class SelectAndScoreOffers:
    """Carga perfil, criterios, ofertas y guardadas; puntúa solo las aceptadas.

    Una nota guardada con la misma huella se reutiliza. Una respuesta no válida
    se pide una vez más; el resto de errores sube y no se guarda nada.
    """

    def __init__(
        self,
        *,
        profiles: ProfileSource,
        criteria: CriteriaSource,
        offers: OfferSource,
        scorer: OfferScorer,
        store: OfferStore,
        today: Callable[[], date],
    ) -> None:
        self._profiles = profiles
        self._criteria = criteria
        self._offers = offers
        self._scorer = scorer
        self._store = store
        self._today = today

    def execute(self) -> SelectedAndScoredOffers:
        profile = self._profiles.load_profile()
        criteria = self._criteria.load_criteria()
        offers = self._offers.load_offers()
        review = review_offers(offers, criteria, self._store.load_tracked_offers())
        today = self._today()
        scored: list[ScoredOffer] = []
        unscored: list[UnscoredOfferSummary] = []
        records: list[TrackedOffer] = []
        for sighting in review.accepted:
            fingerprint = scoring_fingerprint(
                offer=sighting.offer,
                profile=profile,
                criteria=criteria,
                model=self._scorer.model,
            )
            result = reuse_score(
                sighting, fingerprint=fingerprint, rubric=criteria.rubric
            ) or score_with_retry(
                scorer=self._scorer,
                offer=sighting.offer,
                profile=profile,
                criteria=criteria,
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
        )
