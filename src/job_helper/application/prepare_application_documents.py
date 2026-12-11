"""Prepara los borradores de una selección o de una oferta guardada."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from job_helper.application.offer_store import OfferStore
from job_helper.application.shortlist_result import SelectedAndScoredOffers
from job_helper.domain import (
    DomainError,
    OfferIdentity,
    OfferOrigin,
    TrackedOffer,
    fail,
)
from job_helper.domain.application_documents import (
    ApplicationDocumentDraft,
    Curriculum,
    KeywordReview,
    review_keywords,
)


class CurriculumSource(Protocol):
    """Fuente de hechos y datos de contacto para la candidatura."""

    def load_curriculum(self) -> Curriculum: ...


class ApplicationDocumentComposer(Protocol):
    """Propone prioridades y redacta la carta a partir de las dos fuentes."""

    def draft(
        self, *, curriculum: Curriculum, title: str, company: str, description: str
    ) -> ApplicationDocumentDraft: ...


class ApplicationDocumentWriter(Protocol):
    """Guarda el CV, la carta y el ZIP que reúne ambos con la oferta."""

    def save(
        self,
        *,
        offer: OfferIdentity,
        description: str,
        curriculum: Curriculum,
        draft: ApplicationDocumentDraft,
    ) -> tuple[Path, Path, Path]: ...


@dataclass(frozen=True, kw_only=True)
class PreparedDocuments:
    """Los borradores disponibles para descargar y la revisión de términos."""

    offer_id: str
    title: str
    company: str
    resume: Path
    letter: Path
    bundle: Path
    keywords: KeywordReview


@dataclass(frozen=True, kw_only=True)
class ApplicationDocumentFailure:
    """Oferta cuyos borradores quedaron pendientes y motivo del fallo."""

    offer_id: str
    title: str
    message: str


@dataclass(frozen=True, kw_only=True)
class PreparedApplications:
    """Resultado del lote, en el orden de la shortlist."""

    documents: tuple[PreparedDocuments, ...]
    failures: tuple[ApplicationDocumentFailure, ...]


class PrepareApplicationDocuments:
    """Usa el detalle guardado para preparar los documentos."""

    def __init__(
        self,
        *,
        curriculum: CurriculumSource,
        offers: OfferStore,
        composer: ApplicationDocumentComposer,
        writer: ApplicationDocumentWriter,
    ) -> None:
        self._curriculum = curriculum
        self._offers = offers
        self._composer = composer
        self._writer = writer

    def execute(
        self, selection: SelectedAndScoredOffers, *, origin: str
    ) -> PreparedApplications:
        if not selection.best:
            return PreparedApplications(documents=(), failures=())
        try:
            offer_origin = OfferOrigin(origin)
        except ValueError as error:
            fail("document", "invalid", field="origin", cause=error)
        curriculum = self._curriculum.load_curriculum()
        offers = self._offers_by_id(offer_origin)
        documents: list[PreparedDocuments] = []
        failures: list[ApplicationDocumentFailure] = []
        unavailable: DomainError | None = None
        for summary in selection.best:
            try:
                if unavailable is not None:
                    raise unavailable
                row = offers.get(summary.offer_id)
                if row is None:
                    fail("document", "missing", field="offer")
                documents.append(self._prepare(curriculum, row))
            except DomainError as error:
                if error.code == "document.unreachable":
                    unavailable = error
                failures.append(
                    ApplicationDocumentFailure(
                        offer_id=summary.offer_id,
                        title=summary.title,
                        message=str(error),
                    )
                )
        return PreparedApplications(
            documents=tuple(documents), failures=tuple(failures)
        )

    def saved_linkedin_offers(self) -> tuple[OfferIdentity, ...]:
        """Ofertas de LinkedIn con descripción, de la última guardada a la primera."""
        offers = self._offers_by_id(OfferOrigin.LINKEDIN)
        return tuple(
            row.identity
            for row in reversed(offers.values())
            if _description(row).strip()
        )

    def execute_saved_linkedin_offer(self, offer_id: str) -> PreparedDocuments:
        """Genera una candidatura para la oferta guardada que eligió la persona."""
        row = self._offers_by_id(OfferOrigin.LINKEDIN).get(offer_id)
        if row is None:
            fail("document", "missing", field="offer")
        return self._prepare(self._curriculum.load_curriculum(), row)

    def _offers_by_id(self, origin: OfferOrigin) -> dict[str, TrackedOffer]:
        return {
            row.identity.offer_id: row
            for row in self._offers.load_tracked_offers()
            if row.origin is origin
        }

    def _prepare(self, cv: Curriculum, row: TrackedOffer) -> PreparedDocuments:
        identity = row.identity
        description = _description(row)
        if not description.strip():
            fail("document", "missing", field="description")
        draft = self._composer.draft(
            curriculum=cv,
            title=identity.title,
            company=identity.company,
            description=description,
        )
        review = review_keywords(
            draft.keywords,
            curriculum=cv,
            offer_text=f"{identity.title}\n{description}",
        )
        tailored = cv.prioritize(draft.priorities, matched_keywords=review.matched)
        resume, letter, bundle = self._writer.save(
            offer=identity,
            description=description,
            curriculum=tailored,
            draft=draft,
        )
        return PreparedDocuments(
            offer_id=identity.offer_id,
            title=identity.title,
            company=identity.company,
            resume=resume,
            letter=letter,
            bundle=bundle,
            keywords=review,
        )


def _description(row: TrackedOffer) -> str:
    return row.offer.description if row.offer is not None else row.description or ""
