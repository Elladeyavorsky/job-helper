"""Carga de las ofertas desde YAML, con copias de la plantilla en tmp_path."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from job_helper.domain import DomainError, Modality, Offer
from job_helper.infrastructure.storage import YamlOfferSource

EXAMPLE = Path(__file__).resolve().parents[3] / "offers.example.yaml"
SENTINEL = "CENTINELA-7f3a"
REQUIRED = ("offer_id", "url", "title", "company", "description")
OPTIONAL = (
    "location",
    "modality",
    "seniority",
    "salary_min",
    "salary_max",
    "contract_type",
    "sector",
    "required_languages",
)
Change = Callable[[list[Any]], object]


def _template() -> list[dict[str, Any]]:
    return yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))


def _write(tmp_path: Path, content: object) -> Path:
    path = tmp_path / "copia.yaml"
    path.write_text(yaml.safe_dump(content, allow_unicode=True), encoding="utf-8")
    return path


def _write_text(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "copia.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _copy(tmp_path: Path, change: Change) -> Path:
    content = _template()
    change(content)
    return _write(tmp_path, content)


def _set(index: int, key: object, value: object) -> Change:
    def change(content: list[Any]) -> None:
        content[index][key] = value

    return change


def _load(path: Path) -> tuple[Offer, ...]:
    return YamlOfferSource(path).load_offers()


def _load_error(path: Path) -> DomainError:
    with pytest.raises(DomainError) as caught:
        _load(path)
    return caught.value


def _assert_error(error: DomainError, path: Path, code: str, field: str | None) -> None:
    assert (error.code, error.field, error.source) == (code, field, str(path))
    assert str(path) in str(error)
    assert code in str(error)
    if field:
        assert field in str(error)


def test_loads_example_offers(tmp_path: Path) -> None:
    # Escenario 13
    path = _write_text(tmp_path, EXAMPLE.read_text(encoding="utf-8"))
    raw = _template()

    offers = _load(path)

    assert [offer.offer_id for offer in offers] == [item["offer_id"] for item in raw]
    full, minimal = offers[0], offers[1]
    assert full.modality is Modality.HYBRID
    assert (full.salary_min, full.salary_max) == (32000, 38000)
    assert full.required_languages == ("español", "inglés")
    assert all(getattr(full, key) is not None for key in OPTIONAL)
    assert all(getattr(minimal, key) == raw[1][key].strip() for key in REQUIRED)
    assert minimal.required_languages == ()
    assert all(getattr(minimal, key) is None for key in OPTIONAL[:-1])


@pytest.mark.parametrize("key", OPTIONAL)
def test_null_optional_key(tmp_path: Path, key: str) -> None:
    # RF-02: una clave opcional puede valer null.
    path = _copy(tmp_path, _set(0, key, None))

    value = getattr(_load(path)[0], key)

    assert value == (() if key == "required_languages" else None)


def test_empty_description_and_languages(tmp_path: Path) -> None:
    def change(content: list[Any]) -> None:
        content[0] |= {"description": "", "required_languages": []}

    offer = _load(_copy(tmp_path, change))[0]

    assert offer.description == ""
    assert offer.required_languages == ()


def test_empty_list(tmp_path: Path) -> None:
    # CB-01
    assert _load(_write_text(tmp_path, "[]\n")) == ()


@pytest.mark.parametrize("target", ["missing.yaml", "folder", "file/child.yaml"])
def test_offers_not_found(tmp_path: Path, target: str) -> None:
    (tmp_path / "folder").mkdir()
    (tmp_path / "file").write_text("x", encoding="utf-8")
    path = tmp_path / target

    error = _load_error(path)

    _assert_error(error, path, "offer.not_found", None)
    assert isinstance(error.__cause__, OSError)


def test_source_is_the_path_as_passed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    assert _load_error(Path("no-existe.yaml")).source == "no-existe.yaml"


@pytest.mark.skipif(os.geteuid() == 0, reason="root lee sin permiso")
def test_other_filesystem_error_propagates(tmp_path: Path) -> None:
    # CB-07
    path = _write(tmp_path, _template())
    path.chmod(0)

    with pytest.raises(PermissionError):
        _load(path)


@pytest.mark.parametrize(
    ("raw", "cause"),
    [
        (b"- offer_id: [\n", yaml.YAMLError),
        (b"- \xff\n", UnicodeDecodeError),
        (b"- 2026-02-30\n", ValueError),
        (b"", None),
        (b"# solo comentarios\n", None),
        (b"offer_id: uno\n", None),
        (b"solo texto\n", None),
    ],
    ids=["syntax", "not-utf8", "bad-date", "empty", "comments", "map", "text"],
)
def test_malformed(tmp_path: Path, raw: bytes, cause: type | None) -> None:
    # Escenario 14 y CB-01
    path = tmp_path / "copia.yaml"
    path.write_bytes(raw)

    error = _load_error(path)

    _assert_error(error, path, "offer.malformed", None)
    if cause:
        assert isinstance(error.__cause__, cause)


def test_compose_failure_is_malformed(monkeypatch: pytest.MonkeyPatch) -> None:
    failure = RuntimeError("fallo al componer")

    def compose(*args: object, **kwargs: object) -> None:
        raise failure

    monkeypatch.setattr(yaml, "compose", compose)

    error = _load_error(EXAMPLE)

    _assert_error(error, EXAMPLE, "offer.malformed", None)
    assert error.__cause__ is failure


@pytest.mark.parametrize("key", REQUIRED)
def test_missing_key(tmp_path: Path, key: str) -> None:
    path = _copy(tmp_path, lambda content: content[1].pop(key))

    error = _load_error(path)

    _assert_error(error, path, "offer.missing", f"[1].{key}")
    assert isinstance(error.__cause__, ValidationError)


@pytest.mark.parametrize("key", ["extra", 7], ids=["text-key", "non-text-key"])
def test_unexpected_key(tmp_path: Path, key: object) -> None:
    path = _copy(tmp_path, _set(1, key, 1))

    error = _load_error(path)

    _assert_error(error, path, "offer.unexpected", f"[1].{key}")
    assert isinstance(error.__cause__, ValidationError)


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        (
            "  title: Desarrollador Python\n",
            "  title: Desarrollador Python\n  title: Otro\n",
            "[1].title",
        ),
        (
            "  salary_min: 32000\n",
            "  salary_min: 32000\n  salary_min: 32000\n",
            "[0].salary_min",
        ),
    ],
)
def test_repeated_key(tmp_path: Path, old: str, new: str, field: str) -> None:
    text = EXAMPLE.read_text(encoding="utf-8")
    assert old in text
    path = _write_text(tmp_path, text.replace(old, new, 1))

    _assert_error(_load_error(path), path, "offer.unexpected", field)


@pytest.mark.parametrize(
    ("change", "code", "field", "cause"),
    [
        (
            lambda content: content[1].pop("url"),
            "offer.missing",
            "[1].url",
            ValidationError,
        ),
        (_set(1, "extra", 1), "offer.unexpected", "[1].extra", ValidationError),
        (
            _set(1, "modality", "mixta"),
            "offer.invalid",
            "[1].modality",
            ValidationError,
        ),
        (
            lambda content: content[1].update(salary_min=40000, salary_max=30000),
            "offer.unexpected",
            "[1].title",
            None,
        ),
    ],
    ids=["missing", "unexpected", "invalid", "order"],
)
def test_repeated_key_order(
    tmp_path: Path, change: Change, code: str, field: str, cause: type | None
) -> None:
    # Escenario 5: el esquema gana a la clave repetida y esta, a la regla de dominio.
    content = _template()
    change(content)
    text = yaml.safe_dump(content, allow_unicode=True, sort_keys=False)
    # La línea añadida repite `title` en la última oferta, la [1].
    path = _write_text(tmp_path, text + "  title: Otro\n")

    error = _load_error(path)

    _assert_error(error, path, code, field)
    assert isinstance(error.__cause__, cause or type(None))


@pytest.mark.parametrize(
    ("key", "value", "field"),
    [
        *((key, "", key) for key in ("offer_id", "url", "title", "company")),
        ("title", "   ", "title"),
        ("offer_id", 7, "offer_id"),
        ("title", None, "title"),
        ("description", None, "description"),
        ("description", 5, "description"),
        ("location", "", "location"),
        ("seniority", "", "seniority"),
        ("contract_type", 1, "contract_type"),
        ("sector", ["salud"], "sector"),
        ("modality", "mixta", "modality"),
        ("modality", "Remote", "modality"),
        ("salary_min", "32000", "salary_min"),
        ("salary_max", True, "salary_max"),
        ("salary_max", float("inf"), "salary_max"),
        ("salary_min", float("nan"), "salary_min"),
        ("required_languages", "inglés", "required_languages"),
        ("required_languages", [""], "required_languages[0]"),
        ("required_languages", ["inglés", 2], "required_languages[1]"),
    ],
)
def test_invalid_value(tmp_path: Path, key: str, value: object, field: str) -> None:
    path = _copy(tmp_path, _set(1, key, value))

    error = _load_error(path)

    _assert_error(error, path, "offer.invalid", f"[1].{field}")
    assert isinstance(error.__cause__, ValidationError)


@pytest.mark.parametrize(
    "item",
    ["texto", None, ["offer_id"], 3],
    ids=["text", "null", "list", "number"],
)
def test_item_is_not_a_map(tmp_path: Path, item: object) -> None:
    # CB-02
    path = _copy(tmp_path, lambda content: content.append(item))

    _assert_error(_load_error(path), path, "offer.invalid", "[2]")


@pytest.mark.parametrize("key", ["salary_min", "salary_max"])
def test_negative_salary_located(tmp_path: Path, key: str) -> None:
    # RF-03: las reglas de `Offer` se sitúan en el fichero.
    path = _copy(tmp_path, _set(1, key, -1))

    error = _load_error(path)

    _assert_error(error, path, "offer.invalid", f"[1].{key}")
    assert isinstance(error.__cause__, DomainError)


def test_salary_order_located(tmp_path: Path) -> None:
    def change(content: list[Any]) -> None:
        content[1] |= {"salary_min": 40000, "salary_max": 30000}

    path = _copy(tmp_path, change)

    error = _load_error(path)

    _assert_error(error, path, "offer.order", "[1].salary_min")
    assert isinstance(error.__cause__, DomainError)


def test_first_error_stops_loading(tmp_path: Path) -> None:
    def change(content: list[Any]) -> None:
        content[0]["modality"] = "mixta"
        del content[1]["url"]

    path = _copy(tmp_path, change)

    _assert_error(_load_error(path), path, "offer.invalid", "[0].modality")


@pytest.mark.parametrize(
    "key", ["modality", "salary_min", "salary_max", "required_languages"]
)
def test_error_does_not_copy_value(tmp_path: Path, key: str) -> None:
    # Escenario 15 y RNF-01: ni el error ni el texto del error de Pydantic.
    path = _copy(tmp_path, _set(0, key, SENTINEL))

    error = _load_error(path)

    assert error.code == "offer.invalid"
    assert SENTINEL not in str(error)
    assert SENTINEL not in repr(error)
    assert SENTINEL not in str(error.__cause__)


@pytest.mark.parametrize(
    "content",
    [[SENTINEL], [{SENTINEL.lower(): 1}]],
    ids=["item-not-map", "incomplete-item"],
)
def test_item_error_does_not_copy_value(tmp_path: Path, content: object) -> None:
    error = _load_error(_write(tmp_path, content))

    assert SENTINEL not in str(error)
    assert SENTINEL not in str(error.__cause__)


@pytest.mark.parametrize(
    "text",
    [f"- title: {SENTINEL}: [\n", f"title: {SENTINEL}\n"],
    ids=["syntax", "map-root"],
)
def test_malformed_does_not_copy_value(tmp_path: Path, text: str) -> None:
    error = _load_error(_write_text(tmp_path, text))

    assert error.code == "offer.malformed"
    assert SENTINEL not in str(error)
    assert SENTINEL not in repr(error)
