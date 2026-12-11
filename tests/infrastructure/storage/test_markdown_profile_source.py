"""Carga del perfil desde Markdown, con la plantilla y copias en tmp_path."""

import os
from dataclasses import asdict
from pathlib import Path

import pytest

from job_helper.domain import DomainError, ProfileTerms, profile_terms
from job_helper.infrastructure.storage import MarkdownProfileSource

EXAMPLE = Path(__file__).resolve().parents[3] / "profile.example.md"
TEMPLATE = EXAMPLE.read_text(encoding="utf-8")
SENTINEL = "CENTINELA-7f3a"


def _span(markdown: str, heading: str) -> tuple[int, int]:
    """Inicio y fin de la sección: acaba en otro título de su nivel o superior."""
    level = len(heading.split()[0])
    start = markdown.index(f"{heading}\n")
    position = start + len(heading) + 1
    for line in markdown[position:].splitlines(keepends=True):
        marks = line.split(" ")[0]
        if marks and set(marks) == {"#"} and len(marks) <= level:
            return start, position
        position += len(line)
    return start, len(markdown)


def _without(markdown: str, heading: str) -> str:
    start, end = _span(markdown, heading)
    return markdown[:start] + markdown[end:]


def _with_body(markdown: str, heading: str, body: str) -> str:
    start, end = _span(markdown, heading)
    return f"{markdown[:start]}{heading}\n\n{body}\n\n{markdown[end:]}"


def _with_stack_text(markdown: str, text: str) -> str:
    """Añade texto propio a Stack, antes de su primer título de nivel 3."""
    assert "## Stack\n" in markdown
    return markdown.replace("## Stack\n", f"## Stack\n\n{text}\n", 1)


def _write(tmp_path: Path, markdown: str) -> Path:
    path = tmp_path / "copia.md"
    path.write_text(markdown, encoding="utf-8")
    return path


def _load_error(path: Path) -> DomainError:
    with pytest.raises(DomainError) as caught:
        MarkdownProfileSource(path).load_profile()
    return caught.value


def _chain(error: BaseException) -> list[BaseException]:
    """El error y todo lo que lleva encadenado como causa o como contexto."""
    found: list[BaseException] = []
    pending: list[BaseException | None] = [error]
    while pending:
        current = pending.pop()
        if current is not None and current not in found:
            found.append(current)
            pending += [current.__cause__, current.__context__]
    return found


def _exposed(error: BaseException) -> str:
    """Texto, `repr` y atributos de una excepción, también los de las nativas."""
    # `vars` no basta: `UnicodeDecodeError.object` no está en `__dict__`.
    names = [name for name in dir(error) if not name.startswith("__")]
    values = [getattr(error, name) for name in names]
    values.append(getattr(error, "__notes__", []))
    return "\n".join(
        [str(error), repr(error), *(repr(v) for v in values if not callable(v))]
    )


def _assert_chain_without_sentinel(error: BaseException) -> None:
    for link in _chain(error):
        # Sin assert directo sobre el texto, para no volcar el contenido.
        carries = SENTINEL in _exposed(link)
        assert not carries, f"{type(link).__name__} lleva el contenido del fichero"


def _assert_error(error: DomainError, path: Path, code: str, field: str | None) -> None:
    assert (error.code, error.field, error.source) == (code, field, str(path))
    assert str(path) in str(error)
    if field:
        assert field in str(error)


def test_loads_example_profile() -> None:
    profile = MarkdownProfileSource(EXAMPLE).load_profile()

    fields = asdict(profile)
    assert len(fields) == 10
    for name, text in fields.items():
        assert text and text == text.strip(), name
    assert "PostgreSQL" in profile.stack_mastered
    assert "Docker" in profile.stack_learning
    assert "Docker" not in profile.stack_mastered


def test_ignores_preamble_and_keeps_subsections(tmp_path: Path) -> None:
    # CB-06
    markdown = _with_body(TEMPLATE, "## Resumen", "texto\n\n### Detalle\n\nmás")
    markdown = markdown.replace("## Resumen", "Antes de todo.\n\n## Resumen", 1)

    profile = MarkdownProfileSource(_write(tmp_path, markdown)).load_profile()

    assert "### Detalle" in profile.summary
    assert "más" in profile.summary
    assert "Antes de todo" not in "".join(asdict(profile).values())


@pytest.mark.parametrize("target", ["missing.md", "folder", "file/child.md"])
def test_profile_not_found(tmp_path: Path, target: str) -> None:
    # Escenario 5 y CB-01
    (tmp_path / "folder").mkdir()
    (tmp_path / "file").write_text("x", encoding="utf-8")
    path = tmp_path / target

    error = _load_error(path)

    _assert_error(error, path, "profile.not_found", None)
    assert error.kind == "NOT_FOUND"


def test_profile_not_utf8(tmp_path: Path) -> None:
    # CB-02
    path = tmp_path / "copia.md"
    path.write_bytes(b"## Resumen\n\n\xff\xfe\n")

    error = _load_error(path)

    _assert_error(error, path, "profile.malformed", None)
    assert error.kind == "VALIDATION"


@pytest.mark.skipif(os.geteuid() == 0, reason="root lee sin permiso")
def test_other_filesystem_error_propagates(tmp_path: Path) -> None:
    # CB-05
    path = _write(tmp_path, TEMPLATE)
    path.chmod(0)

    with pytest.raises(PermissionError):
        MarkdownProfileSource(path).load_profile()


@pytest.mark.parametrize(
    ("heading", "field"),
    [
        ("## Qué busco", "Qué busco"),
        ("### Dominado", "Stack > Dominado"),
        ("### En aprendizaje", "Stack > En aprendizaje"),
        ("## Stack", "Stack"),
    ],
)
def test_missing_section(tmp_path: Path, heading: str, field: str) -> None:
    path = _write(tmp_path, _without(TEMPLATE, heading))

    _assert_error(_load_error(path), path, "profile.missing", field)


@pytest.mark.parametrize(
    ("heading", "field"),
    [
        ("## Idiomas", "Idiomas"),
        ("### Dominado", "Stack > Dominado"),
        ("## Ejemplos de ofertas que descartaría", None),
    ],
)
def test_empty_section(tmp_path: Path, heading: str, field: str | None) -> None:
    path = _write(tmp_path, _with_body(TEMPLATE, heading, ""))

    error = _load_error(path)

    _assert_error(error, path, "profile.empty", field or heading.removeprefix("## "))


@pytest.mark.parametrize(
    ("markdown", "field"),
    [
        (TEMPLATE + "\n## Aficiones\n\ntexto\n", "Aficiones"),
        (TEMPLATE + "\n## Resumen\n\notra vez\n", "Resumen"),
        (
            TEMPLATE.replace("## Idiomas", "### Otra\n\ntexto\n\n## Idiomas"),
            "Stack > Otra",
        ),
    ],
    ids=["unknown", "repeated", "stack-subsection"],
)
def test_unexpected_section(tmp_path: Path, markdown: str, field: str) -> None:
    path = _write(tmp_path, markdown)

    _assert_error(_load_error(path), path, "profile.unexpected", field)


@pytest.mark.parametrize(
    "text",
    ["Un párrafo.", "- Python", "#### Detalle"],
    ids=["paragraph", "list", "level-4-heading"],
)
def test_stack_text_outside_subsections(tmp_path: Path, text: str) -> None:
    # Escenario 26
    path = _write(tmp_path, _with_stack_text(TEMPLATE, text))

    _assert_error(_load_error(path), path, "profile.unexpected", "Stack")


def test_first_error_follows_fixed_order(tmp_path: Path) -> None:
    # RNF-05: primero lo que falta, después lo que sobra y al final lo vacío.
    empty = _with_body(TEMPLATE, "## Resumen", "")
    extra = empty + "\n## Zeta\n\nz\n\n## Alfa\n\na\n"
    missing = _without(_without(extra, "## Idiomas"), "## Experiencia")

    # El texto propio de Stack sobra en la posición de Stack en el fichero.
    stack = _with_stack_text(TEMPLATE, "texto")
    earlier = stack.replace("## Stack", "## Zeta\n\nz\n\n## Stack")

    for markdown, code, field in [
        (missing, "profile.missing", "Experiencia"),
        (extra, "profile.unexpected", "Zeta"),
        (empty, "profile.empty", "Resumen"),
        (_without(stack, "## Idiomas"), "profile.missing", "Idiomas"),
        (_with_body(stack, "## Resumen", ""), "profile.unexpected", "Stack"),
        (stack + "\n## Alfa\n\na\n", "profile.unexpected", "Stack"),
        (earlier, "profile.unexpected", "Zeta"),
    ]:
        path = _write(tmp_path, markdown)
        _assert_error(_load_error(path), path, code, field)


@pytest.mark.parametrize(
    "markdown",
    [
        _without(TEMPLATE, "## Idiomas"),
        _with_body(TEMPLATE, "## Idiomas", ""),
        TEMPLATE + "\n## Aficiones\n\ntexto\n",
        _with_stack_text(TEMPLATE, SENTINEL),
    ],
    ids=["missing", "empty", "unexpected", "stack-text"],
)
def test_error_does_not_copy_profile(tmp_path: Path, markdown: str) -> None:
    # Escenarios 14 y 27
    path = _write(tmp_path, _with_body(markdown, "## Resumen", SENTINEL))

    _assert_chain_without_sentinel(_load_error(path))


def test_decode_error_does_not_carry_profile(tmp_path: Path) -> None:
    # RNF-01: tampoco la causa encadenada lleva contenido del perfil.
    path = tmp_path / "copia.md"
    path.write_bytes(f"## Resumen\n\n{SENTINEL}\n".encode() + b"\xff")

    error = _load_error(path)

    assert error.code == "profile.malformed"
    _assert_chain_without_sentinel(error)
    cause = error.__cause__
    assert (cause.encoding, cause.reason) == ("utf-8", "invalid start byte")
    assert cause.position == path.read_bytes().index(b"\xff")


def test_example_profile_terms() -> None:
    root = Path(__file__).resolve().parents[3]
    profile = MarkdownProfileSource(root / "profile.example.md").load_profile()
    assert profile_terms(profile) == ProfileTerms(
        dominated=("python", "sql", "postgresql", "git", "pytest"),
        learning=("docker", "typescript", "integración de modelos de lenguaje"),
    )
