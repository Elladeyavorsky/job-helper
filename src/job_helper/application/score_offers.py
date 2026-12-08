"""Caso de uso: puntuar las ofertas y quedarse con las mejores."""

from dataclasses import dataclass

from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_scorer import OfferScorer
from job_helper.application.offer_source import OfferSource
from job_helper.application.offer_summaries import (
    ScoredOfferSummary,
    UnscoredOfferSummary,
    summarize_scored,
)
from job_helper.application.profile_source import ProfileSource
from job_helper.application.scoring_retry import score_with_retry
from job_helper.domain import ScoredOffer, best_offers


@dataclass(frozen=True, kw_only=True)
class ScoredOffers:
    """Las mejores, de mayor a menor total, y las no puntuadas, en su orden."""

    best: tuple[ScoredOfferSummary, ...]
    unscored: tuple[UnscoredOfferSummary, ...]


class ScoreOffers:
    """Carga perfil, criterios y ofertas, en ese orden, y puntúa cada oferta.

    Una respuesta no válida se pide una vez más; el resto de errores sube.
    """

    def __init__(
        self,
        *,
        profiles: ProfileSource,
        criteria: CriteriaSource,
        offers: OfferSource,
        scorer: OfferScorer,
    ) -> None:
        self._profiles = profiles
        self._criteria = criteria
        self._offers = offers
        self._scorer = scorer

    def execute(self) -> ScoredOffers:
        profile = self._profiles.load_profile()
        criteria = self._criteria.load_criteria()
        scored: list[ScoredOffer] = []
        unscored: list[UnscoredOfferSummary] = []
        for offer in self._offers.load_offers():
            result = score_with_retry(
                scorer=self._scorer, offer=offer, profile=profile, criteria=criteria
            )
            if isinstance(result, ScoredOffer):
                scored.append(result)
            else:
                unscored.append(result)
        best = best_offers(scored, fit_threshold=criteria.limits.fit_threshold)
        return ScoredOffers(
            best=tuple(summarize_scored(item) for item in best),
            unscored=tuple(unscored),
        )
