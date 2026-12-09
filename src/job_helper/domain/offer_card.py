"""Tarjeta de resultados de una búsqueda y regla para descartarla antes de abrirla."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from job_helper.domain.criteria import Exclusions
from job_helper.domain.errors import fail
from job_helper.domain.offer import OfferIdentity, same_identity
from job_helper.domain.offer_tracking import TrackedOffer
from job_helper.domain.text_match import contains_term


@dataclass(frozen=True, kw_only=True)
class OfferCard:
    """Lo que la página de resultados muestra de una oferta."""

    offer_id: str
    url: str
    title: str
    company: str
    location: str | None = None

    @property
    def identity(self) -> OfferIdentity:
        """Datos básicos de la tarjeta."""
        return OfferIdentity(
            offer_id=self.offer_id,
            url=self.url,
            title=self.title,
            company=self.company,
            location=self.location,
        )

    def __post_init__(self) -> None:
        for name in ("offer_id", "url", "title", "company"):
            if not getattr(self, name).strip():
                fail("offer", "invalid", field=name)


class DiscardReason(StrEnum):
    """Por qué una tarjeta no se abre. Los valores son claves estables."""

    TITLE_WORD = "title_word"
    ALREADY_SAVED = "already_saved"


def discard_reason(
    card: OfferCard, exclusions: Exclusions, tracked: Sequence[TrackedOffer]
) -> DiscardReason | None:
    """El motivo para no abrir la tarjeta, o `None` si hay que abrirla.

    Primero la palabra excluida del título y después la oferta ya guardada.
    """
    if any(contains_term(card.title, word) for word in exclusions.title_words):
        return DiscardReason.TITLE_WORD
    if any(same_identity(card.identity, item.identity) for item in tracked):
        return DiscardReason.ALREADY_SAVED
    return None
