"""Seguimiento de ofertas: estado, origen, marca y nota que se conservan entre ejecuciones."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum

from job_helper.domain.criteria import Criteria
from job_helper.domain.offer import Offer, OfferIdentity, same_identity
from job_helper.domain.offer_scoring import AspectScore
from job_helper.domain.offer_selection import (
    OfferMark,
    RejectedOffer,
    offer_rejections,
)
from job_helper.domain.text_match import same_text


class OfferStatus(StrEnum):
    """Estado de una oferta; sus valores se guardan."""

    # Tarjeta vista y no abierta: se puede abrir otro día.
    DISCOVERED = "discovered"
    # Abierta y no puntuada por una parada que no es de riesgo.
    OPENED = "opened"
    # Abierta y no puntuada porque la ejecución paró por riesgo.
    PENDING_AFTER_RISK = "pending_after_risk"
    SCORED = "scored"
    # Descartada por los criterios; se puede reevaluar si cambian.
    EXCLUDED = "excluded"
    # Estados de versiones anteriores, que se conservan tal cual.
    REJECTED = "rejected"
    SEEN = "seen"


class OfferOrigin(StrEnum):
    """De dónde salió la oferta; sus valores se guardan."""

    LINKEDIN = "linkedin"
    LOCAL = "local"
    # Filas guardadas antes de conocer el origen.
    LEGACY = "legacy"


# Estados de LinkedIn con detalle guardado que se evalúan sin reabrir la oferta.
PENDING_STATUSES = (OfferStatus.OPENED, OfferStatus.PENDING_AFTER_RISK)


@dataclass(frozen=True, kw_only=True)
class StoredScore:
    """Nota guardada."""

    aspects: tuple[AspectScore, ...]
    total: int


@dataclass(frozen=True, kw_only=True)
class TrackedOffer:
    """Oferta guardada; `key` es `None` mientras no se ha guardado.

    `offer` es el detalle completo que se guarda de las ofertas de LinkedIn
    abiertas, para evaluarlas sin volver a abrirlas.
    """

    key: int | None
    identity: OfferIdentity
    origin: OfferOrigin
    status: OfferStatus
    mark: OfferMark | None
    first_seen: date
    last_seen: date
    score: StoredScore | None
    description: str | None = None
    offer: Offer | None = None

    def with_mark(self, mark: OfferMark | None) -> "TrackedOffer":
        """Copia con esa marca, o sin marca."""
        return replace(self, mark=mark)


def counts_as_known(tracked: TrackedOffer) -> bool:
    """Si la oferta ya no se vuelve a abrir desde LinkedIn.

    Cuentan las de LinkedIn ya abiertas y todas las anteriores sin origen. Una
    tarjeta vista y no abierta, o descartada sin abrir, se puede abrir otro día.
    """
    if tracked.origin is OfferOrigin.LEGACY:
        return True
    if tracked.origin is not OfferOrigin.LINKEDIN:
        return False
    if tracked.status is OfferStatus.DISCOVERED:
        return False
    if tracked.status is OfferStatus.EXCLUDED:
        return tracked.offer is not None
    return True


def known_linkedin_ids(tracked: Sequence[TrackedOffer]) -> frozenset[str]:
    """Identificadores que una lectura de LinkedIn no vuelve a abrir."""
    return frozenset(
        item.identity.offer_id for item in tracked if counts_as_known(item)
    )


def mark_of(
    identity: OfferIdentity, tracked: Sequence[TrackedOffer]
) -> OfferMark | None:
    """La marca de la misma oferta en cualquier fila guardada, sea cual sea su origen."""
    return next(
        (
            item.mark
            for item in tracked
            if item.mark is not None and same_identity(identity, item.identity)
        ),
        None,
    )


@dataclass(frozen=True, kw_only=True)
class Sighting:
    """Oferta vista con la guardada que le corresponde, si la hay."""

    offer: Offer
    tracked: TrackedOffer | None


@dataclass(frozen=True, kw_only=True)
class OfferReview:
    """Ofertas revisadas, cada grupo en el orden del fichero."""

    accepted: tuple[Sighting, ...]
    rejected: tuple[RejectedOffer, ...]
    # Las descartadas que se guardan: todas menos las duplicadas y las marcadas.
    rejected_sightings: tuple[Sighting, ...]


def review_offers(
    offers: Sequence[Offer],
    criteria: Criteria,
    tracked: Sequence[TrackedOffer],
    *,
    origin: OfferOrigin = OfferOrigin.LOCAL,
) -> OfferReview:
    """Empareja cada oferta con su guardada del mismo origen y separa las aceptadas.

    La marca se busca en todas las guardadas, de cualquier origen.
    """
    accepted: list[Sighting] = []
    rejected: list[RejectedOffer] = []
    rejected_sightings: list[Sighting] = []
    unmatched = [item for item in tracked if item.origin is origin]
    for position, offer in enumerate(offers):
        previous = offers[:position]
        duplicate = any(
            same_identity(offer.identity, earlier.identity) for earlier in previous
        )
        match = None if duplicate else _take_match(offer, unmatched)
        mark = None if duplicate else mark_of(offer.identity, tracked)
        sighting = Sighting(offer=offer, tracked=match)
        rejections = offer_rejections(
            offer, previous=previous, criteria=criteria, mark=mark
        )
        if not rejections:
            accepted.append(sighting)
            continue
        rejected.append(RejectedOffer(offer=offer, rejections=rejections))
        if not duplicate and mark is None:
            rejected_sightings.append(sighting)
    return OfferReview(
        accepted=tuple(accepted),
        rejected=tuple(rejected),
        rejected_sightings=tuple(rejected_sightings),
    )


def _take_match(offer: Offer, unmatched: list[TrackedOffer]) -> TrackedOffer | None:
    """Saca de las libres la primera que es la misma oferta."""
    for index, candidate in enumerate(unmatched):
        if same_identity(offer.identity, candidate.identity):
            return unmatched.pop(index)
    return None


def record(
    tracked: TrackedOffer | None,
    *,
    identity: OfferIdentity,
    origin: OfferOrigin,
    status: OfferStatus,
    today: date,
    score: StoredScore | None = None,
    description: str | None = None,
    offer: Offer | None = None,
    seen_today: bool = True,
) -> TrackedOffer:
    """La oferta tal como se guarda; sin nota nueva ni detalle nuevo quedan los anteriores.

    `seen_today` es `False` cuando se reevalúa una guardada que hoy no se vio.
    """
    if tracked is None:
        return TrackedOffer(
            key=None,
            identity=identity,
            origin=origin,
            status=status,
            mark=None,
            first_seen=today,
            last_seen=today,
            score=score,
            description=description,
            offer=offer,
        )
    return replace(
        tracked,
        identity=identity,
        status=status,
        last_seen=today if seen_today else tracked.last_seen,
        score=tracked.score if score is None else score,
        description=tracked.description if description is None else description,
        offer=tracked.offer if offer is None else offer,
    )


def record_sighting(
    sighting: Sighting,
    *,
    status: OfferStatus,
    score: StoredScore | None,
    today: date,
    origin: OfferOrigin = OfferOrigin.LOCAL,
) -> TrackedOffer:
    """La oferta del fichero tal como se guarda tras verla hoy."""
    return record(
        sighting.tracked,
        identity=sighting.offer.identity,
        origin=origin,
        status=status,
        today=today,
        score=score,
        description=sighting.offer.description,
    )


def find_by_offer_id(
    tracked: Sequence[TrackedOffer], offer_id: str
) -> TrackedOffer | None:
    """La primera guardada con ese identificador."""
    return next(
        (item for item in tracked if same_text(item.identity.offer_id, offer_id)),
        None,
    )


def find_linkedin(
    tracked: Sequence[TrackedOffer], offer_id: str
) -> TrackedOffer | None:
    """La guardada de LinkedIn con ese identificador."""
    return next(
        (
            item
            for item in tracked
            if item.origin is OfferOrigin.LINKEDIN
            and same_text(item.identity.offer_id, offer_id)
        ),
        None,
    )
