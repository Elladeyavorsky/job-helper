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
    "limit_exceeded": (Kind.VALIDATION, "supera el tope duro"),
    "outdated": (
        Kind.VALIDATION,
        "la clave es de una versión anterior; consulta la migración en docs/REFERENCIA.md",
    ),
    "unreachable": (Kind.UNAVAILABLE, "no responde"),
    "write_failed": (Kind.UNAVAILABLE, "no se pudieron guardar los documentos"),
    "unknown": (Kind.NOT_FOUND, "no hay ninguna oferta guardada con ese identificador"),
    "risk": (
        Kind.UNAVAILABLE,
        "LinkedIn mostró una señal de riesgo; la ejecución se bloqueó",
    ),
    "blocked": (
        Kind.CONFLICT,
        (
            "la ejecución está bloqueada por una señal de riesgo anterior; revisa "
            "LinkedIn y borra data/run-block para desbloquearla"
        ),
    ),
    "search": (Kind.UNAVAILABLE, "no se pudo completar la búsqueda"),
    "unstable": (Kind.UNAVAILABLE, "los resultados no se estabilizaron"),
    "location_not_found": (
        Kind.VALIDATION,
        "LinkedIn no propone ese lugar",
    ),
    "migration_failed": (
        Kind.CONFLICT,
        "no se pudo completar la migración; la base de datos queda como estaba",
    ),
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
        "limit_exceeded",
        "outdated",
    ),
    "offer": (
        "not_found",
        "malformed",
        "missing",
        "unexpected",
        "invalid",
        "order",
    ),
    "store": ("malformed", "migration_failed"),
    "mark": ("unknown", "invalid"),
    "activity": ("malformed", "invalid"),
    "linkedin": (
        "risk",
        "session",
        "malformed",
        "search",
        "unstable",
        "location_not_found",
    ),
    "run": ("blocked",),
    "browser": ("in_use",),
    "memory": ("unreachable",),
    "cv": ("not_found", "malformed"),
    "document": ("missing", "invalid", "unreachable", "write_failed"),
}

# Códigos cuyo mensaje no es el de su razón.
_MESSAGES = {
    "memory.unreachable": "la memoria de ofertas no responde",
    "document.unreachable": (
        "Ollama no pudo generar la candidatura; comprueba el servidor y el modelo local"
    ),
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
