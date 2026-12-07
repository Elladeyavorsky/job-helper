"""Puerto de puntuación de los aspectos de una oferta."""

from typing import Protocol

from job_helper.domain import AspectScore, Criteria, Offer, Profile


class OfferScorer(Protocol):
    """Quien pone nota y motivo a cada aspecto de una oferta."""

    def score_aspects(
        self, *, offer: Offer, profile: Profile, criteria: Criteria
    ) -> tuple[AspectScore, ...]:
        """Devuelve las notas o lanza `DomainError`.

        `score.*` si la respuesta no es válida y `model.*` si el modelo no está
        disponible.
        """
        ...
