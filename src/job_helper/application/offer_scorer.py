"""Puerto de puntuación de los aspectos de una oferta."""

from collections.abc import Sequence
from typing import Protocol

from job_helper.domain import AspectScore, Criteria, Offer, Profile, SimilarOffer


class OfferScorer(Protocol):
    """Quien pone nota y motivo a cada aspecto de una oferta."""

    @property
    def model(self) -> str:
        """El modelo que puntúa."""
        ...

    def score_aspects(
        self,
        *,
        offer: Offer,
        profile: Profile,
        criteria: Criteria,
        similar: Sequence[SimilarOffer] = (),
    ) -> tuple[AspectScore, ...]:
        """Devuelve las notas o lanza `DomainError`.

        `similar` son las ofertas marcadas parecidas, de más a menos parecida;
        sin ellas, la petición es la de siempre.

        `score.*` si la respuesta no es válida y `model.*` si el modelo no está
        disponible.
        """
        ...
