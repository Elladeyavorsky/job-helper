"""Catálogo de errores de dominio y su única fábrica."""

from enum import StrEnum
from typing import NoReturn


class Kind(StrEnum):
    """Categoría estable de un error de dominio."""

    VALIDATION = "VALIDATION"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    UNAVAILABLE = "UNAVAILABLE"


# Cada razón con su categoría y lo que dice el mensaje. Ningún mensaje lleva valores.
_REASONS = {
    "not_found": (Kind.NOT_FOUND, "no se encuentra el fichero"),
    "malformed": (Kind.VALIDATION, "el contenido no se puede leer"),
    "missing": (Kind.VALIDATION, "falta un dato obligatorio"),
    "empty": (Kind.VALIDATION, "está vacío"),
    "unexpected": (Kind.VALIDATION, "sobra o está repetido"),
    "invalid": (Kind.VALIDATION, "el valor no es válido"),
    "order": (Kind.VALIDATION, "el mínimo supera al máximo"),
    "total": (Kind.VALIDATION, "los pesos no suman 100"),
    "budget": (Kind.VALIDATION, "las búsquedas planificadas superan el máximo"),
    "unreachable": (Kind.UNAVAILABLE, "el servidor de modelos no responde"),
    "not_installed": (Kind.NOT_FOUND, "el modelo no está instalado"),
    "unknown": (Kind.NOT_FOUND, "no hay ninguna oferta guardada con ese identificador"),
    "captcha": (Kind.UNAVAILABLE, "LinkedIn pide un captcha"),
    "verification": (Kind.UNAVAILABLE, "LinkedIn pide una verificación"),
    "session": (Kind.UNAVAILABLE, "LinkedIn no tiene la sesión iniciada"),
    "in_use": (
        Kind.CONFLICT,
        "el perfil de Chrome ya está abierto en otra ventana",
    ),
}

# Los códigos que existen: cada etiqueta con sus razones.
_CATALOG = {
    "profile": ("not_found", "malformed", "missing", "empty", "unexpected"),
    "criteria": (
        "not_found",
        "malformed",
        "missing",
        "unexpected",
        "invalid",
        "order",
        "total",
        "budget",
    ),
    "offer": (
        "not_found",
        "malformed",
        "missing",
        "unexpected",
        "invalid",
        "order",
    ),
    "score": ("malformed", "missing", "unexpected", "invalid"),
    "model": ("unreachable", "not_installed", "invalid"),
    "store": ("malformed",),
    "mark": ("unknown", "invalid"),
    "activity": ("malformed", "invalid"),
    "linkedin": ("captcha", "verification", "session", "malformed"),
    "browser": ("in_use",),
    "memory": ("unreachable",),
}

# Códigos cuyo mensaje no es el de su razón.
_MESSAGES = {
    "memory.unreachable": "la memoria de ofertas no responde",
}


class DomainError(Exception):
    """Fallo de negocio. Se crea con `domain_error`."""

    def __init__(
        self,
        message: str,
        *,
        kind: Kind,
        code: str,
        source: str | None,
        field: str | None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.code = code
        self.source = source
        self.field = field

    def located(self, *, source: str, prefix: str | None = None) -> "DomainError":
        """Devuelve el mismo error situado en un fichero y bajo un prefijo de campo."""
        label, reason = self.code.split(".")
        field = ".".join(part for part in (prefix, self.field) if part) or None
        return domain_error(label, reason, field=field, source=source, cause=self)


def domain_error(
    label: str,
    reason: str,
    *,
    field: str | None = None,
    source: str | None = None,
    cause: BaseException | None = None,
) -> DomainError:
    """Crea el error `label.reason` del catálogo."""
    if reason not in _CATALOG.get(label, ()):
        raise ValueError(f"Código fuera del catálogo: {label}.{reason}")
    kind, description = _REASONS[reason]
    code = f"{label}.{reason}"
    description = _MESSAGES.get(code, description)
    location = [source] if source else []
    if field:
        location.append(f"campo «{field}»")
    message = ": ".join([*location, f"{description} ({code})"])
    error = DomainError(message, kind=kind, code=code, source=source, field=field)
    if cause is not None:
        error.__cause__ = cause
    return error


def fail(
    label: str,
    reason: str,
    *,
    field: str | None = None,
    source: str | None = None,
    cause: BaseException | None = None,
) -> NoReturn:
    """Lanza el error `label.reason` del catálogo."""
    raise domain_error(label, reason, field=field, source=source, cause=cause)
