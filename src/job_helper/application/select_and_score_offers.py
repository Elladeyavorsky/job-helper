"""Caso de uso: descartar las ofertas excluidas y puntuar y repartir el resto."""

from dataclasses import dataclass

from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_scorer import OfferScorer
from job_helper.application.offer_source import OfferSource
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
from job_helper.domain import ScoredOffer, rank_offers, select_offers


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
    """Carga perfil, criterios y ofertas, en ese orden; puntúa solo las aceptadas.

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

    def execute(self) -> SelectedAndScoredOffers:
        profile = self._profiles.load_profile()
        criteria = self._criteria.load_criteria()
        selection = select_offers(self._offers.load_offers(), criteria)
        scored: list[ScoredOffer] = []
        unscored: list[UnscoredOfferSummary] = []
        for offer in selection.accepted:
            result = score_with_retry(
                scorer=self._scorer, offer=offer, profile=profile, criteria=criteria
            )
            if isinstance(result, ScoredOffer):
                scored.append(result)
            else:
                unscored.append(result)
        ranking = rank_offers(scored, fit_threshold=criteria.limits.fit_threshold)
        return SelectedAndScoredOffers(
            best=tuple(summarize_scored(item) for item in ranking.best),
            left_out=tuple(summarize_left_out(item) for item in ranking.left_out),
            rejected=tuple(
                summarize_offer(rejected.offer, rejected.rejections)
                for rejected in selection.rejected
            ),
            unscored=tuple(unscored),
        )
