"""Tarjeta de resultados de una búsqueda y reglas para descartarla antes de abrirla."""

from dataclasses import dataclass

from job_helper.domain.criteria import Exclusions
from job_helper.domain.errors import fail
from job_helper.domain.offer import OfferIdentity
from job_helper.domain.offer_selection import Rejection, RejectionReason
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


def card_rejections(card: OfferCard, exclusions: Exclusions) -> tuple[Rejection, ...]:
    """Aplica las exclusiones que pueden comprobarse en el título y la empresa."""
    return (
        *(
            Rejection(reason=RejectionReason.TITLE_WORD, detail=word)
            for word in exclusions.title_words
            if contains_term(card.title, word)
        ),
        *(
            Rejection(reason=RejectionReason.COMPANY, detail=company)
            for company in exclusions.companies
            if contains_term(card.company, company)
        ),
        *(
            Rejection(reason=RejectionReason.TECHNOLOGY, detail=technology)
            for technology in exclusions.technologies
            if contains_term(card.title, technology)
        ),
        *(
            Rejection(reason=RejectionReason.SENIORITY, detail=level)
            for level in exclusions.seniority
            if contains_term(card.title, level)
        ),
    )
