"""Señales de confianza y tamaño de empresa sacados del HTML del detalle de una oferta.

Siguen las reglas de venturars/job-helper. Del HTML solo cuenta el texto
visible: se ignoran `script`, `style`, `noscript`, `hidden`, `aria-hidden`,
`type=hidden` y `display:none`. Las secciones se reconocen por el texto de su
encabezado (`h1`-`h6` o `role=heading`) y llegan hasta el siguiente. Las
señales se buscan fuera de la descripción y del equipo de contratación, que
nunca se guarda. Solo biblioteca estándar: el adaptador pasa el HTML.
"""

import re
from dataclasses import dataclass
from html.parser import HTMLParser

from job_helper.domain.company import CompanyTrustSignal
from job_helper.domain.text_match import contains_term, normalize

# Encabezados de las secciones que no cuentan para las señales. Los de inglés
# son la misma sección con LinkedIn en inglés.
_SKIPPED_HEADINGS = frozenset(
    normalize(heading)
    for heading in (
        "Descripción",
        "Conoce al equipo de contratación",
        "About the job",
        "Meet the hiring team",
    )
)

_NUMBER = r"\d+(?:[.,]\d{3})*"
_EMPLOYEES = re.compile(
    rf"(?<!\w)({_NUMBER})(?:\s*[-–]\s*({_NUMBER}))?\s+empleados(?!\w)", re.IGNORECASE
)
_COMPANY_AGE = re.compile(r"(?<!\w)fundada\s+en\s+\d{4}(?!\d)", re.IGNORECASE)
_VERIFIED_TERMS = ("verificada", "verified")
_AGENCY_TERMS = ("agencia de selección", "consultora")
_REPOST_TERMS = ("republicada", "reposted")

_HIDDEN_TAGS = frozenset({"script", "style", "noscript"})
_HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "body",
        "br",
        "caption",
        "dd",
        "details",
        "dialog",
        "div",
        "dl",
        "dt",
        "fieldset",
        "figcaption",
        "figure",
        "footer",
        "form",
        "header",
        "hr",
        "html",
        "legend",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "summary",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "ul",
        *_HEADING_TAGS,
    }
)


@dataclass(frozen=True, kw_only=True)
class CompanyDetails:
    """Lo que el detalle dice de la empresa."""

    trust_signals: tuple[CompanyTrustSignal, ...] = ()
    size: tuple[int, int] | None = None


def company_details(html: str) -> CompanyDetails:
    """Las señales de confianza, en su orden, y el primer tamaño publicado."""
    return company_details_in_text(_outside_text(_visible_units(html)))


def company_details_in_text(text: str) -> CompanyDetails:
    """Las señales y el tamaño en un texto ya sin las secciones que no cuentan."""
    signals: list[CompanyTrustSignal] = []
    if _has_any(text, _VERIFIED_TERMS):
        signals.append(CompanyTrustSignal.VERIFIED_PAGE)
    employees = _EMPLOYEES.search(text)
    if employees is not None:
        signals.append(CompanyTrustSignal.EMPLOYEE_COUNT)
    if _COMPANY_AGE.search(text) is not None:
        signals.append(CompanyTrustSignal.COMPANY_AGE)
    if _has_any(text, _AGENCY_TERMS):
        signals.append(CompanyTrustSignal.RECRUITMENT_AGENCY_OR_CONSULTANCY)
    if _has_any(text, _REPOST_TERMS):
        signals.append(CompanyTrustSignal.REPOST)
    size = None
    if employees is not None:
        low = _to_int(employees.group(1))
        high = _to_int(employees.group(2)) if employees.group(2) else low
        size = (low, high)
    return CompanyDetails(trust_signals=tuple(signals), size=size)


def _has_any(text: str, terms: tuple[str, ...]) -> bool:
    return any(contains_term(text, term) for term in terms)


def _to_int(value: str) -> int:
    return int(re.sub(r"[.,]", "", value))


@dataclass(frozen=True)
class _Unit:
    text: str
    is_heading: bool


def _outside_text(units: list[_Unit]) -> str:
    """El texto visible fuera de las secciones que no cuentan."""
    skipping = False
    kept: list[str] = []
    for unit in units:
        if unit.is_heading:
            skipping = normalize(unit.text) in _SKIPPED_HEADINGS
            if skipping:
                continue
        elif skipping:
            continue
        kept.append(unit.text)
    return " ".join(kept)


def _visible_units(html: str) -> list[_Unit]:
    parser = _UnitParser()
    parser.feed(html or "")
    parser.close()
    parser.break_line()
    return parser.units


class _UnitParser(HTMLParser):
    """Recorre el HTML y corta el texto visible en líneas en cada bloque."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        # Cada elemento abierto: etiqueta, si está oculto y si es encabezado.
        self._stack: list[tuple[str, bool, bool]] = []
        self._pieces: list[str] = []
        self._in_heading = False
        self.units: list[_Unit] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _VOID_TAGS:
            if tag in _BLOCK_TAGS:
                self.break_line()
            return
        # Un `li` o un `p` cierra el anterior sin cerrar, como en el navegador.
        if tag in ("li", "p"):
            self._close_open(tag)
        if tag in _BLOCK_TAGS:
            self._close_open("p")
            self.break_line()
        hidden, heading = self._inherited()
        values = {name.lower(): value for name, value in attrs}
        self._stack.append(
            (
                tag,
                hidden or _is_hidden(tag, values),
                heading or _is_heading(tag, values),
            )
        )

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _VOID_TAGS:
            return
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                del self._stack[index:]
                if tag in _BLOCK_TAGS:
                    self.break_line()
                return

    def handle_data(self, data: str) -> None:
        hidden, heading = self._inherited()
        if hidden or not data:
            return
        self._pieces.append(data)
        self._in_heading = self._in_heading or heading

    def break_line(self) -> None:
        text = " ".join("".join(self._pieces).split())
        if text:
            self.units.append(_Unit(text=text, is_heading=self._in_heading))
        self._pieces = []
        self._in_heading = False

    def _inherited(self) -> tuple[bool, bool]:
        if not self._stack:
            return False, False
        _, hidden, heading = self._stack[-1]
        return hidden, heading

    def _close_open(self, tag: str) -> None:
        if self._stack and self._stack[-1][0] == tag:
            self._stack.pop()
            self.break_line()


def _is_hidden(tag: str, attrs: dict[str, str | None]) -> bool:
    if tag in _HIDDEN_TAGS or "hidden" in attrs:
        return True
    if "aria-hidden" in attrs and (attrs["aria-hidden"] or "").strip().lower() != (
        "false"
    ):
        return True
    if (attrs.get("type") or "").lower() == "hidden":
        return True
    for declaration in (attrs.get("style") or "").split(";"):
        name, separator, value = declaration.partition(":")
        if (
            separator
            and name.strip().lower() == "display"
            and value.split("!", 1)[0].strip().lower() == "none"
        ):
            return True
    return False


def _is_heading(tag: str, attrs: dict[str, str | None]) -> bool:
    return tag in _HEADING_TAGS or (attrs.get("role") or "").strip().lower() == (
        "heading"
    )
