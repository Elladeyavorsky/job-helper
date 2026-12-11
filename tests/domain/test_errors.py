"""Catálogo de errores de dominio."""

import pytest

from job_helper.domain import DomainError, Kind, domain_error, fail

CODES = [
    ("profile", "not_found", Kind.NOT_FOUND),
    ("profile", "malformed", Kind.VALIDATION),
    ("profile", "missing", Kind.VALIDATION),
    ("profile", "empty", Kind.VALIDATION),
    ("profile", "unexpected", Kind.VALIDATION),
    ("criteria", "not_found", Kind.NOT_FOUND),
    ("criteria", "malformed", Kind.VALIDATION),
    ("criteria", "missing", Kind.VALIDATION),
    ("criteria", "unexpected", Kind.VALIDATION),
    ("criteria", "invalid", Kind.VALIDATION),
    ("criteria", "order", Kind.VALIDATION),
    ("criteria", "total", Kind.VALIDATION),
    ("criteria", "budget", Kind.VALIDATION),
    ("criteria", "limit_exceeded", Kind.VALIDATION),
    ("criteria", "outdated", Kind.VALIDATION),
    ("offer", "not_found", Kind.NOT_FOUND),
    ("offer", "malformed", Kind.VALIDATION),
    ("offer", "missing", Kind.VALIDATION),
    ("offer", "unexpected", Kind.VALIDATION),
    ("offer", "invalid", Kind.VALIDATION),
    ("offer", "order", Kind.VALIDATION),
    ("store", "malformed", Kind.VALIDATION),
    ("store", "migration_failed", Kind.CONFLICT),
    ("mark", "unknown", Kind.NOT_FOUND),
    ("mark", "invalid", Kind.VALIDATION),
    ("activity", "malformed", Kind.VALIDATION),
    ("activity", "invalid", Kind.VALIDATION),
    ("linkedin", "risk", Kind.UNAVAILABLE),
    ("linkedin", "session", Kind.UNAVAILABLE),
    ("linkedin", "malformed", Kind.VALIDATION),
    ("linkedin", "search", Kind.UNAVAILABLE),
    ("linkedin", "unstable", Kind.UNAVAILABLE),
    ("linkedin", "location_not_found", Kind.VALIDATION),
    ("run", "blocked", Kind.CONFLICT),
    ("browser", "in_use", Kind.CONFLICT),
    ("memory", "unreachable", Kind.UNAVAILABLE),
    ("cv", "not_found", Kind.NOT_FOUND),
    ("cv", "malformed", Kind.VALIDATION),
    ("document", "missing", Kind.VALIDATION),
    ("document", "invalid", Kind.VALIDATION),
    ("document", "unreachable", Kind.UNAVAILABLE),
    ("document", "write_failed", Kind.UNAVAILABLE),
]


def test_catalog_is_exactly_the_listed_codes() -> None:
    from job_helper.domain.errors import _CATALOG

    catalog = {
        (label, reason) for label, reasons in _CATALOG.items() for reason in reasons
    }

    assert catalog == {(label, reason) for label, reason, _ in CODES}


@pytest.mark.parametrize(
    ("label", "reason"),
    [
        ("score", "invalid"),
        ("model", "unreachable"),
        ("model", "not_installed"),
        ("linkedin", "captcha"),
        ("linkedin", "verification"),
    ],
)
def test_retired_codes_are_gone(label: str, reason: str) -> None:
    with pytest.raises(ValueError):
        domain_error(label, reason)


def test_blocked_message_says_how_to_unblock() -> None:
    assert "data/run-block" in str(domain_error("run", "blocked"))


@pytest.mark.parametrize(("label", "reason", "kind"), CODES)
def test_catalog_error(label: str, reason: str, kind: Kind) -> None:
    original = domain_error(label, reason, field="campo_relativo")

    located = original.located(source="copia.yaml", prefix="parte[0]")

    for error in (original, located):
        assert isinstance(error, DomainError)
        assert error.kind is kind
        assert error.code == f"{label}.{reason}"
    assert original.source is None
    assert original.field == "campo_relativo"
    assert located.source == "copia.yaml"
    assert located.field == "parte[0].campo_relativo"
    assert located.__cause__ is original
    assert "copia.yaml" in str(located)
    assert "parte[0].campo_relativo" in str(located)


@pytest.mark.parametrize(
    ("field", "prefix", "expected"),
    [
        ("campo", None, "campo"),
        (None, "parte", "parte"),
        (None, None, None),
    ],
)
def test_located_joins_the_parts_that_exist(
    field: str | None, prefix: str | None, expected: str | None
) -> None:
    error = domain_error("criteria", "invalid", field=field)

    assert error.located(source="copia.yaml", prefix=prefix).field == expected


def test_factory_keeps_the_cause() -> None:
    cause = OSError()

    error = domain_error("profile", "not_found", source="perfil.md", cause=cause)

    assert error.__cause__ is cause
    assert error.field is None


def test_fail_raises_the_catalog_error() -> None:
    with pytest.raises(DomainError) as raised:
        fail("offer", "invalid", field="title")

    assert raised.value.code == "offer.invalid"
    assert raised.value.field == "title"


@pytest.mark.parametrize(("label", "reason"), [("offer", "empty"), ("otra", "invalid")])
def test_code_outside_the_catalog_is_rejected(label: str, reason: str) -> None:
    with pytest.raises(ValueError):
        domain_error(label, reason)


@pytest.mark.parametrize(
    ("label", "reason"),
    [
        ("activity", "malformed"),
        ("activity", "invalid"),
        ("linkedin", "risk"),
        ("linkedin", "session"),
        ("linkedin", "malformed"),
        ("linkedin", "search"),
        ("store", "migration_failed"),
    ],
)
def test_activity_error_message_does_not_copy_the_cause(
    label: str, reason: str
) -> None:
    # RNF-05: la causa se conserva, pero su texto no entra en el mensaje.
    cause = ValueError("CENTINELA-7f3a")

    error = domain_error(label, reason, cause=cause)

    assert error.__cause__ is cause
    assert "CENTINELA-7f3a" not in str(error)
    assert f"{label}.{reason}" in str(error)
