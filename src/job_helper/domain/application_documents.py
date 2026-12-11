"""Datos y reglas de los borradores que acompañan a una candidatura."""

from dataclasses import dataclass
from itertools import groupby
from typing import Literal

from job_helper.domain.errors import fail
from job_helper.domain.text_match import contains_term, normalize

type ResumeBlockKind = Literal["section", "heading", "body", "bullet"]
type LetterLanguage = Literal["en", "es", "fr"]


@dataclass(frozen=True, kw_only=True)
class ResumeBlock:
    """Línea o párrafo del CV que se conserva textualmente."""

    kind: ResumeBlockKind
    text: str


@dataclass(frozen=True, kw_only=True)
class Curriculum:
    """CV base en orden de lectura, con los datos de cabecera aparte."""

    name: str
    header: tuple[str, ...]
    blocks: tuple[ResumeBlock, ...]

    def prioritize(
        self, order: tuple[int, ...], *, matched_keywords: tuple[str, ...] = ()
    ) -> "Curriculum":
        """Prioriza viñetas dentro de cada grupo y conserva sus cargos y fechas."""
        positions = dict(zip(order, range(len(order)), strict=True))
        if len(positions) != len(order) or any(
            index < 0
            or index >= len(self.blocks)
            or self.blocks[index].kind != "bullet"
            for index in positions
        ):
            fail("document", "invalid", field="priorities")
        blocks = []
        for kind, group in groupby(
            enumerate(self.blocks), key=lambda item: item[1].kind
        ):
            if kind == "bullet":
                group = sorted(
                    group,
                    key=lambda item: (
                        -sum(
                            contains_term(item[1].text, term)
                            for term in matched_keywords
                        ),
                        positions.get(item[0], len(order)),
                    ),
                )
            blocks.extend(block for _, block in group)
        return Curriculum(name=self.name, header=self.header, blocks=tuple(blocks))


@dataclass(frozen=True, kw_only=True)
class ApplicationDocumentDraft:
    """Prioridades del CV y cuerpo de la carta propuestos por el redactor."""

    priorities: tuple[int, ...]
    language: LetterLanguage
    paragraphs: tuple[str, ...]
    keywords: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class KeywordReview:
    """Coincidencias literales de términos de la oferta con el CV base."""

    matched: tuple[str, ...]
    review: tuple[str, ...]


def review_keywords(
    keywords: tuple[str, ...], *, curriculum: Curriculum, offer_text: str
) -> KeywordReview:
    """Contrasta las sugerencias del redactor con el texto de las dos fuentes."""
    resume = "\n".join(
        (*curriculum.header, *(block.text for block in curriculum.blocks))
    )
    seen = set()
    matched = []
    review = []
    for keyword in keywords:
        normalized = normalize(keyword)
        if normalized in seen or not contains_term(offer_text, keyword):
            continue
        seen.add(normalized)
        (matched if contains_term(resume, keyword) else review).append(keyword)
    return KeywordReview(matched=tuple(matched), review=tuple(review))
