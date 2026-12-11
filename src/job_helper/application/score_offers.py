"""Caso de uso: puntuar las ofertas y quedarse con las mejores, sin guardar nada."""

from dataclasses import dataclass

from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_source import OfferSource
from job_helper.application.offer_summaries import (
    ScoredOfferSummary,
    summarize_scored,
)
from job_helper.application.profile_source import ProfileSource
from job_helper.domain import best_offers, profile_terms, score_offer


@dataclass(frozen=True, kw_only=True)
class ScoredOffers:
    """Las mejores, como mucho cinco, de mayor a menor total."""

    best: tuple[ScoredOfferSummary, ...]


class ScoreOffers:
    """Carga perfil, criterios y ofertas, en ese orden, y puntúa cada oferta."""

    def __init__(
        self,
        *,
        profiles: ProfileSource,
        criteria: CriteriaSource,
        offers: OfferSource,
    ) -> None:
        self._profiles = profiles
        self._criteria = criteria
        self._offers = offers

    def execute(self) -> ScoredOffers:
        terms = profile_terms(self._profiles.load_profile())
        criteria = self._criteria.load_criteria()
        scored = [
            score_offer(offer, terms, criteria) for offer in self._offers.load_offers()
        ]
        best = best_offers(
            scored,
            fit_threshold=criteria.limits.fit_threshold,
            hybrid_stack_threshold=criteria.limits.hybrid_stack_threshold,
        )
        return ScoredOffers(best=tuple(summarize_scored(item) for item in best))
