"""Carga de los criterios desde YAML, con la plantilla y copias en tmp_path."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from job_helper.domain import (
    CompanySizeRange,
    CompanyTrustSignal,
    DomainError,
    Modality,
    Seniority,
)
from job_helper.infrastructure.storage import YamlCriteriaSource

EXAMPLE = Path(__file__).resolve().parents[3] / "criteria.example.yaml"
SENTINEL = "CENTINELA-7f3a"
Keys = tuple[str | int, ...]


def _template() -> dict[str, Any]:
    return yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))


def _write(tmp_path: Path, content: object) -> Path:
    path = tmp_path / "copia.yaml"
    path.write_text(yaml.safe_dump(content, allow_unicode=True), encoding="utf-8")
    return path


def _copy(tmp_path: Path, change: Callable[[dict[str, Any]], object]) -> Path:
    content = _template()
    change(content)
    return _write(tmp_path, content)


def _set(keys: Keys, value: object) -> Callable[[dict[str, Any]], None]:
    def change(content: dict[str, Any]) -> None:
        target: Any = content
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value

    return change


def _edit(text: str, old: str, new: str) -> str:
    """Cambia la primera aparición de unas líneas del texto de la plantilla."""
    assert old in text, old
    return text.replace(old, new, 1)


def _write_text(tmp_path: Path, *changes: tuple[str, str]) -> Path:
    """Copia editada como texto: PyYAML perdería las repeticiones y las fusiones."""
    text = EXAMPLE.read_text(encoding="utf-8")
    for old, new in changes:
        text = _edit(text, old, new)
    path = tmp_path / "copia.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _load_error(path: Path) -> DomainError:
    with pytest.raises(DomainError) as caught:
        YamlCriteriaSource(path).load_criteria()
    return caught.value


def _assert_error(error: DomainError, path: Path, code: str, field: str | None) -> None:
    assert (error.code, error.field, error.source) == (code, field, str(path))
    assert str(path) in str(error)
    if field:
        assert field in str(error)


def test_loads_example_criteria() -> None:
    criteria = YamlCriteriaSource(EXAMPLE).load_criteria()

    assert len(criteria.searches) == 2
    assert criteria.searches[0].roles == ("Backend Developer",)
    assert criteria.searches[1].locations == ("Villaejemplo", "Puerto Inventado")
    assert [search.modality for search in criteria.searches] == [
        Modality.REMOTE,
        Modality.HYBRID,
    ]
    assert criteria.searches[0].posted_within == "r86400"
    assert criteria.limits.max_searches == 3
    assert criteria.limits.max_offers_opened == 30
    assert criteria.limits.max_offers_opened_per_day == 60
    assert criteria.limits.fit_threshold == 70
    assert criteria.preferences.desired_seniority is Seniority.MID
    assert criteria.preferences.locations == ("Villaejemplo", "Puerto Inventado")
    assert criteria.preferences.company_size[0] == CompanySizeRange(
        minimum=11, maximum=50
    )
    assert criteria.preferences.company_trust_signals == tuple(CompanyTrustSignal)
    assert criteria.exclusions.modalities == (Modality.ONSITE,)
    assert type(criteria.exclusions.modalities[0]) is Modality
    assert criteria.preferences.salary.minimum == 30000
    assert criteria.preferences.salary.desired == 40000
    assert criteria.accepted_languages == ("español", "inglés")
    rubric = criteria.rubric
    assert (
        rubric.stack_fit,
        rubric.seniority,
        rubric.modality_and_location,
        rubric.salary,
        rubric.company_trust,
        rubric.company_size,
    ) == (30, 15, 15, 15, 15, 10)
    assert criteria.rules.missing_salary_does_not_penalize is True
    assert criteria.planned_searches() == 3


@pytest.mark.parametrize(
    ("keys", "field"),
    [
        (("limits", "max_searches"), "limits.max_searches"),
        (
            ("limits", "max_offers_opened_per_day"),
            "limits.max_offers_opened_per_day",
        ),
        (("searches", 1, "modality"), "searches[1].modality"),
        (("rules",), "rules"),
        (("preferences", "locations"), "preferences.locations"),
        (("preferences", "desired_seniority"), "preferences.desired_seniority"),
        (("preferences", "company_size"), "preferences.company_size"),
        (("preferences", "company_trust_signals"), "preferences.company_trust_signals"),
        (("exclusions", "technologies"), "exclusions.technologies"),
        (("exclusions", "companies"), "exclusions.companies"),
        (
            ("exclusions", "outside_preferred_locations"),
            "exclusions.outside_preferred_locations",
        ),
        (
            ("rules", "missing_salary_does_not_penalize"),
            "rules.missing_salary_does_not_penalize",
        ),
        (("rubric", "company_trust"), "rubric.company_trust"),
        (("rubric", "company_size"), "rubric.company_size"),
    ],
)
def test_missing_field(tmp_path: Path, keys: Keys, field: str) -> None:
    def remove(content: dict[str, Any]) -> None:
        target: Any = content
        for key in keys[:-1]:
            target = target[key]
        del target[keys[-1]]

    path = _copy(tmp_path, remove)

    _assert_error(_load_error(path), path, "criteria.missing", field)


@pytest.mark.parametrize("target", ["missing.yaml", "folder", "file/child.yaml"])
def test_criteria_not_found(tmp_path: Path, target: str) -> None:
    # Escenario 5 y CB-01
    (tmp_path / "folder").mkdir()
    (tmp_path / "file").write_text("x", encoding="utf-8")
    path = tmp_path / target

    error = _load_error(path)

    _assert_error(error, path, "criteria.not_found", None)
    assert error.kind == "NOT_FOUND"


@pytest.mark.skipif(os.geteuid() == 0, reason="root lee sin permiso")
def test_other_filesystem_error_propagates(tmp_path: Path) -> None:
    # CB-05
    path = _write(tmp_path, _template())
    path.chmod(0)

    with pytest.raises(PermissionError):
        YamlCriteriaSource(path).load_criteria()


@pytest.mark.parametrize(
    ("keys", "field"),
    [
        (("extra",), "extra"),
        (("preferences", "salary", "extra"), "preferences.salary.extra"),
        (("searches", 0, "extra"), "searches[0].extra"),
        (("limits", 7), "limits.7"),
    ],
    ids=["root", "nested", "list-item", "non-text-key"],
)
def test_unexpected_key(tmp_path: Path, keys: Keys, field: str) -> None:
    path = _copy(tmp_path, _set(keys, 1))

    _assert_error(_load_error(path), path, "criteria.unexpected", field)


@pytest.mark.parametrize(
    ("keys", "value", "field"),
    [
        (("limits", "max_searches"), True, "limits.max_searches"),
        (("limits", "fit_threshold"), "70", "limits.fit_threshold"),
        (("limits", "max_searches"), 3.5, "limits.max_searches"),
        (
            ("limits", "max_offers_opened_per_day"),
            True,
            "limits.max_offers_opened_per_day",
        ),
        (
            ("limits", "max_offers_opened_per_day"),
            "60",
            "limits.max_offers_opened_per_day",
        ),
        (
            ("limits", "max_offers_opened_per_day"),
            60.5,
            "limits.max_offers_opened_per_day",
        ),
        (
            ("limits", "max_offers_opened_per_day"),
            None,
            "limits.max_offers_opened_per_day",
        ),
        (("accepted_languages",), "español", "accepted_languages"),
        (("searches", 0, "roles", 0), "", "searches[0].roles[0]"),
        (("searches", 0, "roles", 0), "   ", "searches[0].roles[0]"),
        (("searches", 0, "roles", 0), 5, "searches[0].roles[0]"),
        (("preferences", "salary", "minimum"), True, "preferences.salary.minimum"),
        (("preferences", "salary", "minimum"), "1", "preferences.salary.minimum"),
        (("rubric", "salary"), "10", "rubric.salary"),
        (("limits",), [], "limits"),
    ],
)
def test_invalid_value(tmp_path: Path, keys: Keys, value: object, field: str) -> None:
    # Escenario 7 y CB-04
    path = _copy(tmp_path, _set(keys, value))

    _assert_error(_load_error(path), path, "criteria.invalid", field)


@pytest.mark.parametrize(
    ("keys", "value", "field"),
    [
        (("searches", 0, "modality"), "mixta", "searches[0].modality"),
        (("exclusions", "modalities", 0), "otra", "exclusions.modalities[0]"),
        (("searches", 0, "posted_within"), "86400", "searches[0].posted_within"),
        (("searches", 0, "posted_within"), "r0", "searches[0].posted_within"),
        (("searches", 0, "posted_within"), "r-1", "searches[0].posted_within"),
        (("searches", 0, "posted_within"), "r1.5", "searches[0].posted_within"),
        (("searches", 0, "posted_within"), 86400, "searches[0].posted_within"),
    ],
)
def test_invalid_modality_or_posted_within(
    tmp_path: Path, keys: Keys, value: object, field: str
) -> None:
    path = _copy(tmp_path, _set(keys, value))

    _assert_error(_load_error(path), path, "criteria.invalid", field)


@pytest.mark.parametrize(
    ("keys", "value", "code", "field"),
    [
        (("rubric", "stack_fit"), 31, "criteria.total", "rubric"),
        (
            ("preferences", "salary", "desired"),
            29000,
            "criteria.order",
            "preferences.salary.minimum",
        ),
        (("limits", "max_searches"), 2, "criteria.budget", "searches"),
        (
            ("limits", "max_searches"),
            4,
            "criteria.limit_exceeded",
            "limits.max_searches",
        ),
        (
            ("limits", "max_offers_opened"),
            31,
            "criteria.limit_exceeded",
            "limits.max_offers_opened",
        ),
        (
            ("limits", "max_offers_opened_per_day"),
            61,
            "criteria.limit_exceeded",
            "limits.max_offers_opened_per_day",
        ),
        (("limits", "fit_threshold"), 101, "criteria.invalid", "limits.fit_threshold"),
        (
            ("limits", "max_offers_opened_per_day"),
            0,
            "criteria.invalid",
            "limits.max_offers_opened_per_day",
        ),
        (
            ("limits", "max_offers_opened_per_day"),
            -1,
            "criteria.invalid",
            "limits.max_offers_opened_per_day",
        ),
        (("searches", 1, "roles"), [], "criteria.invalid", "searches[1].roles"),
        (("searches",), [], "criteria.invalid", "searches"),
        (("accepted_languages",), [], "criteria.invalid", "accepted_languages"),
        (("rubric", "salary"), -1, "criteria.invalid", "rubric.salary"),
        (
            ("preferences", "salary", "minimum"),
            -1,
            "criteria.invalid",
            "preferences.salary.minimum",
        ),
    ],
)
def test_domain_rule_located(
    tmp_path: Path, keys: Keys, value: object, code: str, field: str
) -> None:
    path = _copy(tmp_path, _set(keys, value))

    error = _load_error(path)

    _assert_error(error, path, code, field)
    assert isinstance(error.__cause__, DomainError)


@pytest.mark.parametrize(
    ("raw", "cause"),
    [
        (b"searches: [\n", yaml.YAMLError),
        (b"", None),
        (b"- uno\n- dos\n", None),
        (b"solo texto\n", None),
        (b"clave: \xff\n", UnicodeDecodeError),
        (b"fecha: 2026-02-30\n", ValueError),
        (b"clave: !!bool abc\n", KeyError),
        (b"clave: !!int abc\n", ValueError),
        (b"clave: !!timestamp abc\n", AttributeError),
        (b"clave: " + b"[" * 5000, RecursionError),
    ],
    ids=[
        "syntax",
        "empty",
        "list-root",
        "text-root",
        "not-utf8",
        "bad-date",
        "bool-tag",
        "int-tag",
        "timestamp-tag",
        "deep-nesting",
    ],
)
def test_malformed(tmp_path: Path, raw: bytes, cause: type | None) -> None:
    # Escenario 10, CB-02, CB-03 y CB-08
    path = tmp_path / "copia.yaml"
    path.write_bytes(raw)

    error = _load_error(path)

    _assert_error(error, path, "criteria.malformed", None)
    if cause:
        assert isinstance(error.__cause__, cause)


def test_unsafe_tag_is_not_executed(tmp_path: Path) -> None:
    # RNF-02: safe_load no construye objetos de Python.
    path = tmp_path / "copia.yaml"
    path.write_text("a: !!python/object/apply:os.getcwd []\n", encoding="utf-8")

    _assert_error(_load_error(path), path, "criteria.malformed", None)


@pytest.mark.parametrize(
    "keys",
    [
        ("limits", "max_searches"),
        ("preferences", "salary", "minimum"),
        ("searches", 0, "modality"),
        ("searches", 0, "posted_within"),
    ],
)
def test_error_does_not_copy_value(tmp_path: Path, keys: Keys) -> None:
    # Escenario 15 y RNF-01: ni el error ni el texto del error de Pydantic.
    path = _copy(tmp_path, _set(keys, SENTINEL))

    error = _load_error(path)

    assert error.code == "criteria.invalid"
    assert SENTINEL not in str(error)
    assert SENTINEL not in repr(error)
    assert SENTINEL not in str(error.__cause__)


def test_syntax_error_text_does_not_copy_line(tmp_path: Path) -> None:
    path = tmp_path / "copia.yaml"
    path.write_text(f"clave: {SENTINEL}: [\n", encoding="utf-8")

    error = _load_error(path)

    assert error.code == "criteria.malformed"
    assert SENTINEL not in str(error)
    assert SENTINEL not in repr(error)


_MAX_SEARCHES = "  max_searches: 3\n"
_MINIMUM = "    minimum: 30000\n"
_REPEATED_MINIMUM = (_MINIMUM, _MINIMUM * 2)
# Segunda `limits` en la raíz, válida: es la que se queda `safe_load`.
_REPEATED_LIMITS = (
    "rules:\n",
    (
        "limits:\n  max_searches: 3\n  max_offers_opened: 30\n"
        "  max_offers_opened_per_day: 60\n  fit_threshold: 70\nrules:\n"
    ),
)


@pytest.mark.parametrize(
    ("change", "field"),
    [
        (_REPEATED_LIMITS, "limits"),
        (_REPEATED_MINIMUM, "preferences.salary.minimum"),
        (
            ("  - roles:\n", "  - roles:\n      - Otro\n    roles:\n"),
            "searches[0].roles",
        ),
        (
            (_MAX_SEARCHES, "  max_searches: muchas\n" + _MAX_SEARCHES),
            "limits.max_searches",
        ),
        (
            (_MAX_SEARCHES, _MAX_SEARCHES + '  "max_searches": 3\n'),
            "limits.max_searches",
        ),
        (
            (_MAX_SEARCHES, "  <<: {max_searches: 3, max_searches: 3}\n"),
            "limits.max_searches",
        ),
    ],
    ids=[
        "root",
        "nested",
        "list-item",
        "first-value-invalid",
        "quoted",
        "inline-merge",
    ],
)
def test_repeated_key(tmp_path: Path, change: tuple[str, str], field: str) -> None:
    # Escenarios 23 y 24, CB-09 y CB-10
    path = _write_text(tmp_path, change)

    _assert_error(_load_error(path), path, "criteria.unexpected", field)


_SECOND_POSTED_WITHIN = (
    "    # Antigüedad máxima de la oferta: últimas 24 horas (f_TPR=r86400).\n"
    "    posted_within: r86400\n"
)


@pytest.mark.parametrize(
    "merge",
    ["  - <<: *base\n", "  - <<: *base\n    <<: *base\n"],
    ids=["one-merge-key", "two-merge-keys"],
)
def test_merge_redefinition_is_not_repeated(tmp_path: Path, merge: str) -> None:
    # Escenario 25: `searches[1]` hereda `posted_within` y redefine el resto.
    path = _write_text(
        tmp_path,
        ("  - roles:\n", "  - &base\n    roles:\n"),
        ("    posted_within: r86400\n", "    posted_within: r3600\n"),
        ("  - roles:\n", merge + "    roles:\n"),
        (_SECOND_POSTED_WITHIN, ""),
    )

    second = YamlCriteriaSource(path).load_criteria().searches[1]

    assert second.modality == Modality.HYBRID
    assert second.locations == ("Villaejemplo", "Puerto Inventado")
    assert second.posted_within == "r3600"


def test_repeated_key_does_not_copy_value(tmp_path: Path) -> None:
    # Escenario 27 y RNF-10
    path = _write_text(
        tmp_path, (_MAX_SEARCHES, f"  max_searches: {SENTINEL}\n" + _MAX_SEARCHES)
    )

    error = _load_error(path)

    assert error.code == "criteria.unexpected"
    assert SENTINEL not in str(error)
    assert SENTINEL not in repr(error)


@pytest.mark.parametrize(
    ("change", "code", "field"),
    [
        (("  fit_threshold: 70\n", ""), "criteria.missing", "limits.fit_threshold"),
        (
            ("rules:\n", "extra: 1\nrules:\n"),
            "criteria.unexpected",
            "extra",
        ),
        (
            ("  fit_threshold: 70\n", "  fit_threshold: alto\n"),
            "criteria.invalid",
            "limits.fit_threshold",
        ),
        (
            ("  stack_fit: 30\n", "  stack_fit: 31\n"),
            "criteria.unexpected",
            "preferences.salary.minimum",
        ),
        (
            (_MAX_SEARCHES, _MAX_SEARCHES * 2),
            "criteria.unexpected",
            "limits.max_searches",
        ),
    ],
    ids=["missing", "extra-key", "invalid", "domain-rule", "first-repetition"],
)
def test_repeated_key_order(
    tmp_path: Path, change: tuple[str, str], code: str, field: str
) -> None:
    # Escenario 28 y RNF-09: cada copia repite `minimum` y lleva además otro fallo.
    path = _write_text(tmp_path, _REPEATED_MINIMUM, change)

    _assert_error(_load_error(path), path, code, field)


def test_compose_failure_is_malformed(monkeypatch: pytest.MonkeyPatch) -> None:
    # CB-12
    failure = RuntimeError("fallo al componer")

    def compose(*args: object, **kwargs: object) -> None:
        raise failure

    monkeypatch.setattr(yaml, "compose", compose)

    error = _load_error(EXAMPLE)

    _assert_error(error, EXAMPLE, "criteria.malformed", None)
    assert error.__cause__ is failure


@pytest.mark.parametrize(
    ("field", "legacy"),
    [
        ("preferences.levels", ["junior"]),
        ("preferences.modalities", ["remote"]),
        ("preferences.hybrid_locations", ["Madrid"]),
        ("preferences.salary.desired", [34000, 40000]),
        ("preferences.company_types", []),
        ("preferences.prefers_own_product", False),
        ("preferences.sectors", []),
        ("preferences.contract_preferred", "indefinido"),
        ("preferences.contract_accepted", []),
        ("exclusions.hybrid_outside_preferred_locations", True),
        ("model_guidance", {"penalize": []}),
        ("rubric.role_fit", 30),
        ("rubric.company_and_sector", 15),
        ("rules.missing_data_does_not_penalize", True),
    ],
)
def test_outdated_keys_are_reported_before_schema_validation(
    tmp_path: Path, field: str, legacy: object
) -> None:
    document = _template()
    del document["rules"]["missing_salary_does_not_penalize"]
    _set(tuple(field.split(".")), legacy)(document)

    path = _write(tmp_path, document)
    _assert_error(_load_error(path), path, "criteria.outdated", field)
