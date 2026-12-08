"""Puntuación de ofertas: notas por aspecto, total ponderado y las mejores."""

from collections.abc import Sequence
from dataclasses import dataclass

from job_helper.domain.criteria import Rubric, RubricAspect
from job_helper.domain.errors import fail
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
            fail("score", "invalid", field=self.aspect.value)


@dataclass(frozen=True, kw_only=True)
class ScoredOffer:
    """Oferta puntuada; los aspectos van en el orden de la rúbrica."""

    offer: Offer
    aspects: tuple[AspectScore, ...]
    total: float


def score_offer(
    *, offer: Offer, aspects: Sequence[AspectScore], rubric: Rubric
) -> ScoredOffer:
    """Exige una nota por aspecto y calcula el total ponderado, sin redondear."""
    ordered: list[AspectScore] = []
    for aspect in RubricAspect:
        matches = [item for item in aspects if item.aspect is aspect]
        if not matches:
            fail("score", "missing", field=aspect.value)
        if len(matches) > 1:
            fail("score", "unexpected", field=aspect.value)
        ordered.append(matches[0])
    total = sum(rubric.weight(item.aspect) * item.score for item in ordered) / 100
    return ScoredOffer(offer=offer, aspects=tuple(ordered), total=total)


def best_offers(
    scored: Sequence[ScoredOffer], *, fit_threshold: int
) -> tuple[ScoredOffer, ...]:
    """Las que llegan al umbral, de mayor a menor total y con un máximo fijo."""
    fitting = [item for item in scored if item.total >= fit_threshold]
    # El orden es estable: a igual total se conserva el orden de entrada.
    fitting.sort(key=lambda item: item.total, reverse=True)
    return tuple(fitting[:BEST_OFFERS_LIMIT])
