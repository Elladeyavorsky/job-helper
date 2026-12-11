"""Términos del stack del perfil con los que se mide el encaje de una oferta.

Siguen las reglas de venturars/job-helper: los términos se separan por comas,
saltos de línea y « y », en minúsculas y sin el `.` ni el `;` del final; los
vacíos se descartan y los repetidos se conservan. La única adaptación es de
formato: antes de separar se quita la viñeta de las listas Markdown de
`profile.md` («- », «* », «1. »).
"""

import re
from dataclasses import dataclass

from job_helper.domain.profile import Profile

_LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+", re.MULTILINE)
_SEPARATOR = re.compile(r",|\n|\s+y\s+", re.IGNORECASE)


@dataclass(frozen=True, kw_only=True)
class ProfileTerms:
    """Términos de «Dominado» y de «En aprendizaje», en el orden del perfil."""

    dominated: tuple[str, ...] = ()
    learning: tuple[str, ...] = ()


def split_terms(text: str) -> tuple[str, ...]:
    """Los términos de una sección del stack."""
    terms: list[str] = []
    for part in _SEPARATOR.split(_LIST_MARKER.sub("", text)):
        term = part.strip().rstrip(".;").strip().lower()
        if term:
            terms.append(term)
    return tuple(terms)


def profile_terms(profile: Profile) -> ProfileTerms:
    """Los términos de las dos secciones del stack del perfil."""
    return ProfileTerms(
        dominated=split_terms(profile.stack_mastered),
        learning=split_terms(profile.stack_learning),
    )
