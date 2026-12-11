"""Ofertas puntuadas: notas por aspecto, total y reparto de las mejores."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from job_helper.domain.criteria import RubricAspect
from job_helper.domain.modality import Modality
from job_helper.domain.offer import Offer

BEST_OFFERS_LIMIT = 5


@dataclass(frozen=True, kw_only=True)
class AspectScore:
    """Nota de un aspecto, de 0 a 100, con su motivo."""

    aspect: RubricAspect
    score: int
    reason: str

    def __post_init__(self) -> None:
        if not 0 <= self.score <= 100 or not self.reason.strip():
            raise ValueError(f"nota fuera de rango o sin motivo: {self.aspect.value}")


@dataclass(frozen=True, kw_only=True)
class ScoredOffer:
    """Oferta puntuada; los aspectos van en el orden de la rúbrica."""

    offer: Offer
    aspects: tuple[AspectScore, ...]
    total: int


class LeftOutReason(StrEnum):
    """Motivo por el que una oferta puntuada no está entre las mejores."""

    BELOW_THRESHOLD = "below_threshold"
    BEST_LIMIT = "best_limit"
    HYBRID_STACK_BELOW_THRESHOLD = "hybrid_stack_below_threshold"


@dataclass(frozen=True, kw_only=True)
class LeftOutOffer:
    """Oferta puntuada que queda fuera de las mejores, con su motivo."""

    scored: ScoredOffer
    reason: LeftOutReason


@dataclass(frozen=True, kw_only=True)
class OfferRanking:
    """Reparto de las puntuadas; los dos grupos van de mayor a menor total."""

    best: tuple[ScoredOffer, ...]
    left_out: tuple[LeftOutOffer, ...]


def rank_offers(
    scored: Sequence[ScoredOffer],
    *,
    fit_threshold: int,
    hybrid_stack_threshold: int | None = None,
) -> OfferRanking:
    """Separa las mejores, que llegan al umbral y tienen un máximo, del resto."""
    # El orden es estable: a igual total se conserva el orden de entrada.
    ordered = sorted(scored, key=lambda item: item.total, reverse=True)
    best: list[ScoredOffer] = []
    left_out: list[LeftOutOffer] = []
    for item in ordered:
        if (
            hybrid_stack_threshold is not None
            and item.offer.modality is Modality.HYBRID
            and not any(
                aspect.aspect is RubricAspect.STACK_FIT
                and aspect.score >= hybrid_stack_threshold
                for aspect in item.aspects
            )
        ):
            reason = LeftOutReason.HYBRID_STACK_BELOW_THRESHOLD
        elif item.total < fit_threshold:
            reason = LeftOutReason.BELOW_THRESHOLD
        elif len(best) < BEST_OFFERS_LIMIT:
            best.append(item)
            continue
        else:
            reason = LeftOutReason.BEST_LIMIT
        left_out.append(LeftOutOffer(scored=item, reason=reason))
    return OfferRanking(best=tuple(best), left_out=tuple(left_out))


def best_offers(
    scored: Sequence[ScoredOffer],
    *,
    fit_threshold: int,
    hybrid_stack_threshold: int | None = None,
) -> tuple[ScoredOffer, ...]:
    """Las que llegan al umbral, de mayor a menor total y con un máximo fijo."""
    return rank_offers(
        scored,
        fit_threshold=fit_threshold,
        hybrid_stack_threshold=hybrid_stack_threshold,
    ).best
