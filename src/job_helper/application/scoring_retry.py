"""Puntuación de una oferta con una segunda petición si la respuesta no vale."""

from collections.abc import Sequence

from job_helper.application.offer_scorer import OfferScorer
from job_helper.application.offer_summaries import (
    UnscoredOfferSummary,
    summarize_unscored,
)
from job_helper.domain import (
    Criteria,
    DomainError,
    Offer,
    Profile,
    ScoredOffer,
    SimilarOffer,
    score_offer,
)

_MAX_ATTEMPTS = 2


def score_with_retry(
    *,
    scorer: OfferScorer,
    offer: Offer,
    profile: Profile,
    criteria: Criteria,
    similar: Sequence[SimilarOffer] = (),
) -> ScoredOffer | UnscoredOfferSummary:
    """Solo `score.*` se reintenta; el resto de errores sube.

    Si el último intento también falla, devuelve la oferta sin puntuar.
    """
    last_code = ""
    for _ in range(_MAX_ATTEMPTS):
        try:
            aspects = scorer.score_aspects(
                offer=offer, profile=profile, criteria=criteria, similar=similar
            )
            return score_offer(offer=offer, aspects=aspects, rubric=criteria.rubric)
        except DomainError as error:
            if not error.code.startswith("score."):
                raise
            last_code = error.code
    return summarize_unscored(offer, last_code)
