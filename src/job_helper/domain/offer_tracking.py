"""Seguimiento de ofertas: estado, marca y nota que se conservan entre ejecuciones."""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum

from job_helper.domain.criteria import Criteria, Rubric
from job_helper.domain.offer import Offer, OfferIdentity, same_identity
from job_helper.domain.offer_scoring import AspectScore, ScoredOffer, score_offer
from job_helper.domain.offer_selection import (
    OfferMark,
    RejectedOffer,
    offer_rejections,
)
from job_helper.domain.profile import Profile
from job_helper.domain.similar_offer import SimilarOffer
from job_helper.domain.text_match import same_text


class OfferStatus(StrEnum):
    """Estado de una oferta en su última ejecución; sus valores se guardan."""

    SEEN = "seen"
    REJECTED = "rejected"
    SCORED = "scored"


@dataclass(frozen=True, kw_only=True)
class StoredScore:
    """Nota guardada, con la huella de lo que se usó para puntuar."""

    aspects: tuple[AspectScore, ...]
    total: float
    fingerprint: str


@dataclass(frozen=True, kw_only=True)
class TrackedOffer:
    """Oferta guardada; `key` es `None` mientras no se ha guardado.

    `description` es `None` si se guardó antes de conservar la descripción y no
    se ha vuelto a ver.
    """

    key: int | None
    identity: OfferIdentity
    status: OfferStatus
    mark: OfferMark | None
    first_seen: date
    last_seen: date
    score: StoredScore | None
    description: str | None = None

    def with_mark(self, mark: OfferMark | None) -> "TrackedOffer":
        """Copia con esa marca, o sin marca."""
        return replace(self, mark=mark)


@dataclass(frozen=True, kw_only=True)
class Sighting:
    """Oferta del fichero con la guardada que le corresponde, si la hay."""

    offer: Offer
    tracked: TrackedOffer | None


@dataclass(frozen=True, kw_only=True)
class OfferReview:
    """Ofertas revisadas, cada grupo en el orden del fichero."""

    accepted: tuple[Sighting, ...]
    rejected: tuple[RejectedOffer, ...]
    # Las descartadas que se guardan: todas menos las duplicadas.
    rejected_sightings: tuple[Sighting, ...]


def review_offers(
    offers: Sequence[Offer], criteria: Criteria, tracked: Sequence[TrackedOffer]
) -> OfferReview:
    """Empareja cada oferta con su guardada y separa aceptadas de descartadas."""
    accepted: list[Sighting] = []
    rejected: list[RejectedOffer] = []
    rejected_sightings: list[Sighting] = []
    unmatched = list(tracked)
    for position, offer in enumerate(offers):
        previous = offers[:position]
        duplicate = any(
            same_identity(offer.identity, earlier.identity) for earlier in previous
        )
        match = None if duplicate else _take_match(offer, unmatched)
        sighting = Sighting(offer=offer, tracked=match)
        rejections = offer_rejections(
            offer,
            previous=previous,
            criteria=criteria,
            mark=match.mark if match else None,
        )
        if not rejections:
            accepted.append(sighting)
            continue
        rejected.append(RejectedOffer(offer=offer, rejections=rejections))
        if not duplicate:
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


def scoring_fingerprint(
    *,
    offer: Offer,
    profile: Profile,
    criteria: Criteria,
    model: str,
    similar: Sequence[SimilarOffer] = (),
) -> str:
    """Huella de todo lo que decide una nota, parecidas incluidas sin su orden."""
    # El repr de dataclasses congeladas, tuplas y enums es estable entre ejecuciones.
    decided: tuple[object, ...] = (offer, profile, criteria, model)
    if similar:
        # Sin parecidas la huella es la de siempre: las notas guardadas siguen valiendo.
        decided += (sorted((item.offer_id, item.mark.value) for item in similar),)
    content = repr(decided)
    return hashlib.sha256(content.encode()).hexdigest()


def reuse_score(
    sighting: Sighting, *, fingerprint: str, rubric: Rubric
) -> ScoredOffer | None:
    """La nota guardada, solo si se puso con la misma huella."""
    tracked = sighting.tracked
    if (
        tracked is None
        or tracked.score is None
        or tracked.score.fingerprint != fingerprint
    ):
        return None
    return score_offer(
        offer=sighting.offer, aspects=tracked.score.aspects, rubric=rubric
    )


def record_sighting(
    sighting: Sighting,
    *,
    status: OfferStatus,
    score: StoredScore | None,
    today: date,
) -> TrackedOffer:
    """La oferta tal como se guarda tras verla hoy; sin nota nueva queda la anterior."""
    tracked = sighting.tracked
    if tracked is None:
        return TrackedOffer(
            key=None,
            identity=sighting.offer.identity,
            status=status,
            mark=None,
            first_seen=today,
            last_seen=today,
            score=score,
            description=sighting.offer.description,
        )
    return replace(
        tracked,
        identity=sighting.offer.identity,
        status=status,
        last_seen=today,
        score=tracked.score if score is None else score,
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
