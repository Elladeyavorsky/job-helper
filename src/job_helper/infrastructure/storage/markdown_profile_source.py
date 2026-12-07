"""Perfil leído de un fichero Markdown."""

import re
from pathlib import Path

from job_helper.application import ProfileSource
from job_helper.domain import Profile, fail

_HEADING = re.compile(r"^(##|###)[ \t]+(.*?)[ \t]*$", re.MULTILINE)
_STACK = "Stack"

# Secciones y subsecciones obligatorias, en el orden de la plantilla, con el campo
# de `Profile` que llena cada una. Stack no tiene campo: lo llenan sus subsecciones y
# no admite texto propio.
_SECTIONS: dict[tuple[str, ...], str | None] = {
    ("Resumen",): "summary",
    ("Experiencia",): "experience",
    ("Formación",): "education",
    (_STACK,): None,
    (_STACK, "Dominado"): "stack_mastered",
    (_STACK, "En aprendizaje"): "stack_learning",
    ("Idiomas",): "languages",
    ("Qué busco",): "looking_for",
    ("Qué no quiero",): "not_wanted",
    ("Ejemplos de ofertas ideales",): "ideal_offer_examples",
    ("Ejemplos de ofertas que descartaría",): "rejected_offer_examples",
}


class _DecodingFailure(Exception):
    """Causa de un fichero que no se puede decodificar, sin su contenido."""

    def __init__(self, encoding: str, position: int, reason: str) -> None:
        super().__init__(encoding, position, reason)
        self.encoding = encoding
        self.position = position
        self.reason = reason


class MarkdownProfileSource(ProfileSource):
    """Carga el perfil de un Markdown con una sección por título de nivel 2."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load_profile(self) -> Profile:
        sections = _split_sections(self._read())
        self._check_sections(sections)
        bodies = dict(sections)
        return Profile(
            **{field: bodies[key] for key, field in _SECTIONS.items() if field}
        )

    def _read(self) -> str:
        source = str(self._path)
        try:
            return self._path.read_text(encoding="utf-8")
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError) as error:
            fail("profile", "not_found", source=source, cause=error)
        except UnicodeDecodeError as error:
            failure = _DecodingFailure(error.encoding, error.start, error.reason)
        # Fuera del `except`: el UnicodeDecodeError lleva el fichero entero y no debe
        # quedar como causa ni como contexto.
        fail("profile", "malformed", source=source, cause=failure)

    def _check_sections(self, sections: list[tuple[tuple[str, ...], str]]) -> None:
        """Lanza el primer fallo: lo que falta, lo que sobra y lo que está vacío."""
        present = {key for key, _ in sections}
        for key in _SECTIONS:
            if key not in present:
                self._reject("missing", key)
        seen = set()
        for key, body in sections:
            own_stack_text = key == (_STACK,) and body
            if key not in _SECTIONS or key in seen or own_stack_text:
                self._reject("unexpected", key)
            seen.add(key)
        bodies = dict(sections)
        for key, field in _SECTIONS.items():
            if field and not bodies[key]:
                self._reject("empty", key)

    def _reject(self, reason: str, key: tuple[str, ...]) -> None:
        fail("profile", reason, field=" > ".join(key), source=str(self._path))


def _split_sections(markdown: str) -> list[tuple[tuple[str, ...], str]]:
    """Devuelve (clave, cuerpo) de cada sección y de cada subsección de Stack."""
    headings = list(_HEADING.finditer(markdown))
    sections = []
    parent = None
    for position, heading in enumerate(headings):
        marks, title = heading.groups()
        following = headings[position + 1 :]
        if marks == "##":
            parent = title
            key = (title,)
            # Una sección incluye sus subsecciones: acaba en la siguiente de nivel 2.
            # La de Stack no: su cuerpo es solo su texto propio.
            if title != _STACK:
                following = [other for other in following if other[1] == "##"]
        elif parent == _STACK:
            key = (_STACK, title)
        else:
            continue
        end = following[0].start() if following else len(markdown)
        sections.append((key, markdown[heading.end() : end].strip()))
    return sections
