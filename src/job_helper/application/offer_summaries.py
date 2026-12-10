"""Resúmenes por oferta que comparten los casos de uso."""

from dataclasses import dataclass

from job_helper.domain import (
    LeftOutOffer,
    Offer,
    Rejection,
    ScoredOffer,
    TrackedOffer,
)


@dataclass(frozen=True, kw_only=True)
class RejectionSummary:
    """Código estable de un motivo de descarte y su detalle."""

    reason: str
    detail: str | None


@dataclass(frozen=True, kw_only=True)
class OfferSummary:
    """Identificación de una oferta; sin motivos si está aceptada."""

    offer_id: str
    url: str
    title: str
    company: str
    rejections: tuple[RejectionSummary, ...]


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
class LeftOutOfferSummary:
    """Oferta puntuada que queda fuera de las mejores y el código del motivo."""

    offer_id: str
    url: str
    title: str
    company: str
    total: float
    aspects: tuple[AspectScoreSummary, ...]
    reason: str


@dataclass(frozen=True, kw_only=True)
class UnscoredOfferSummary:
    """Identificación de una oferta sin puntuar y el código del último fallo."""

    offer_id: str
    url: str
    title: str
    company: str
    code: str


@dataclass(frozen=True, kw_only=True)
class OfferMarkSummary:
    """Identificación de una oferta guardada y su marca, si la tiene.

    `memory_updated` es `False` si la marca se guardó pero la memoria de
    ofertas no respondió.
    """

    offer_id: str
    url: str
    title: str
    company: str
    mark: str | None
    memory_updated: bool


def summarize_offer(
    offer: Offer, rejections: tuple[Rejection, ...] = ()
) -> OfferSummary:
    return OfferSummary(
        offer_id=offer.offer_id,
        url=offer.url,
        title=offer.title,
        company=offer.company,
        rejections=tuple(
            RejectionSummary(reason=rejection.reason.value, detail=rejection.detail)
            for rejection in rejections
        ),
    )


def summarize_scored(scored: ScoredOffer) -> ScoredOfferSummary:
    return ScoredOfferSummary(
        offer_id=scored.offer.offer_id,
        url=scored.offer.url,
        title=scored.offer.title,
        company=scored.offer.company,
        total=scored.total,
        aspects=_summarize_aspects(scored),
    )


def summarize_left_out(left_out: LeftOutOffer) -> LeftOutOfferSummary:
    scored = left_out.scored
    return LeftOutOfferSummary(
        offer_id=scored.offer.offer_id,
        url=scored.offer.url,
        title=scored.offer.title,
        company=scored.offer.company,
        total=scored.total,
        aspects=_summarize_aspects(scored),
        reason=left_out.reason.value,
    )


def summarize_unscored(offer: Offer, code: str) -> UnscoredOfferSummary:
    return UnscoredOfferSummary(
        offer_id=offer.offer_id,
        url=offer.url,
        title=offer.title,
        company=offer.company,
        code=code,
    )


def summarize_mark(tracked: TrackedOffer, *, memory_updated: bool) -> OfferMarkSummary:
    return OfferMarkSummary(
        offer_id=tracked.identity.offer_id,
        url=tracked.identity.url,
        title=tracked.identity.title,
        company=tracked.identity.company,
        mark=None if tracked.mark is None else tracked.mark.value,
        memory_updated=memory_updated,
    )


def _summarize_aspects(scored: ScoredOffer) -> tuple[AspectScoreSummary, ...]:
    return tuple(
        AspectScoreSummary(
            aspect=item.aspect.value, score=item.score, reason=item.reason
        )
        for item in scored.aspects
    )
