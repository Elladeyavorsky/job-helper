"""Caso de uso: puntuar las ofertas y quedarse con las mejores."""

from dataclasses import dataclass

from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_scorer import OfferScorer
from job_helper.application.offer_source import OfferSource
from job_helper.application.profile_source import ProfileSource
from job_helper.domain import (
    Criteria,
    DomainError,
    Offer,
    Profile,
    ScoredOffer,
    best_offers,
    score_offer,
)

_MAX_ATTEMPTS = 2


@dataclass(frozen=True, kw_only=True)
class AspectScoreSummary:
    """Clave de un aspecto, su nota y su motivo."""

    aspect: str
    score: int
    reason: str


@dataclass(frozen=True, kw_only=True)
class ScoredOfferSummary:
    """Identificación de una oferta puntuada, su total y sus notas."""

    offer_id: str
    url: str
    title: str
    company: str
    total: float
    aspects: tuple[AspectScoreSummary, ...]


@dataclass(frozen=True, kw_only=True)
class UnscoredOfferSummary:
    """Identificación de una oferta sin puntuar y el código del último fallo."""

    offer_id: str
    url: str
    title: str
    company: str
    code: str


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
            result = self._score_with_retry(
                offer=offer, profile=profile, criteria=criteria
            )
            if isinstance(result, ScoredOffer):
                scored.append(result)
            else:
                unscored.append(result)
        best = best_offers(scored, fit_threshold=criteria.limits.fit_threshold)
        return ScoredOffers(
            best=tuple(_summarize_scored(item) for item in best),
            unscored=tuple(unscored),
        )

    def _score_with_retry(
        self, *, offer: Offer, profile: Profile, criteria: Criteria
    ) -> ScoredOffer | UnscoredOfferSummary:
        last_code = ""
        for _ in range(_MAX_ATTEMPTS):
            try:
                aspects = self._scorer.score_aspects(
                    offer=offer, profile=profile, criteria=criteria
                )
                return score_offer(offer=offer, aspects=aspects, rubric=criteria.rubric)
            except DomainError as error:
                if not error.code.startswith("score."):
                    raise
                last_code = error.code
        return _summarize_unscored(offer, last_code)


def _summarize_scored(scored: ScoredOffer) -> ScoredOfferSummary:
    return ScoredOfferSummary(
        offer_id=scored.offer.offer_id,
        url=scored.offer.url,
        title=scored.offer.title,
        company=scored.offer.company,
        total=scored.total,
        aspects=tuple(
            AspectScoreSummary(
                aspect=item.aspect.value, score=item.score, reason=item.reason
            )
            for item in scored.aspects
        ),
    )


def _summarize_unscored(offer: Offer, code: str) -> UnscoredOfferSummary:
    return UnscoredOfferSummary(
        offer_id=offer.offer_id,
        url=offer.url,
        title=offer.title,
        company=offer.company,
        code=code,
    )
