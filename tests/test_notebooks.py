"""Estructura de los notebooks y comprobación de sus controles con dobles."""

import ast
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import dotenv
import IPython.display
import nbformat
import pytest

from job_helper import composition
from job_helper.application import SelectedAndScoredOffers

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
NOTEBOOKS = REPOSITORY_ROOT / "notebooks"
NOTEBOOK = NOTEBOOKS / "select_and_score_offers.ipynb"


def _code_cells(path: Path) -> list[tuple[str, dict]]:
    """Devuelve las celdas de código, cada una con su id o su posición."""
    cells = json.loads(path.read_text(encoding="utf-8"))["cells"]
    return [
        (cell.get("id", str(index)), cell)
        for index, cell in enumerate(cells)
        if cell["cell_type"] == "code"
    ]


def _saved_outputs(directory: Path) -> list[str]:
    """Nombra las celdas guardadas con salidas o con número de ejecución."""
    return [
        f"{path.relative_to(directory)}: celda {name}"
        for path in sorted(directory.rglob("*.ipynb"))
        if ".ipynb_checkpoints" not in path.parts
        for name, cell in _code_cells(path)
        if cell.get("outputs") or cell.get("execution_count") is not None
    ]


def _not_in_nbformat_layout(directory: Path) -> list[str]:
    """Nombra los notebooks que no coinciden con lo que escribe nbformat."""
    names = []
    for path in sorted(directory.rglob("*.ipynb")):
        if ".ipynb_checkpoints" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        try:
            notebook = nbformat.reads(text, as_version=4)
        except nbformat.reader.NotJSONError:
            names.append(f"{path.relative_to(directory)}: no es JSON válido")
            continue
        # `nbformat.write` añade el salto de línea final que `writes` no pone.
        if text != nbformat.writes(notebook) + "\n":
            names.append(str(path.relative_to(directory)))
    return names


def _nodes() -> list[ast.AST]:
    """Nodos del código del notebook, celda a celda y en orden."""
    return [
        node
        for _, cell in _code_cells(NOTEBOOK)
        for node in ast.walk(ast.parse("".join(cell["source"])))
    ]


def _calls(nodes: list[ast.AST], name: str) -> list[ast.Call]:
    return [
        node
        for node in nodes
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == name
    ]


def test_notebooks_have_no_outputs() -> None:
    # Escenario 5 y RF-11
    assert NOTEBOOK.is_file()
    assert _saved_outputs(NOTEBOOKS) == []


@pytest.mark.parametrize(
    ("outputs", "execution_count"),
    [
        ([{"output_type": "stream", "name": "stdout", "text": ["hola\n"]}], None),
        ([], 1),
    ],
)
def test_output_check_detects_saved_outputs(
    tmp_path: Path, outputs: list[dict], execution_count: int | None
) -> None:
    # Escenario 5
    clean = {
        "cell_type": "code",
        "id": "limpia",
        "execution_count": None,
        "outputs": [],
        "source": [],
    }
    saved = clean | {
        "id": "guardada",
        "outputs": outputs,
        "execution_count": execution_count,
    }
    (tmp_path / "con_salidas.ipynb").write_text(
        json.dumps({"cells": [clean, saved]}), encoding="utf-8"
    )

    assert _saved_outputs(tmp_path) == ["con_salidas.ipynb: celda guardada"]


def test_notebooks_use_nbformat_layout() -> None:
    # Escenario 1 de la revisión, RF-01 y RF-03
    assert NOTEBOOK.is_file()
    assert _not_in_nbformat_layout(NOTEBOOKS) == []


def test_layout_check_detects_unsorted_keys(tmp_path: Path) -> None:
    # Escenario 2 de la revisión y RF-03
    cell = {
        "cell_type": "code",
        "id": "celda",
        "metadata": {},
        "execution_count": None,
        "outputs": [],
        "source": [],
    }
    notebook = {"cells": [cell], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
    # Los dos ficheros solo difieren en el orden de las claves.
    for name, sort_keys in (("ordenado.ipynb", True), ("desordenado.ipynb", False)):
        text = json.dumps(notebook, indent=1, sort_keys=sort_keys) + "\n"
        (tmp_path / name).write_text(text, encoding="utf-8")

    assert _not_in_nbformat_layout(tmp_path) == ["desordenado.ipynb"]


def test_layout_check_names_invalid_json(tmp_path: Path) -> None:
    # CB-02 de la revisión
    (tmp_path / "roto.ipynb").write_text("{", encoding="utf-8")

    assert _not_in_nbformat_layout(tmp_path) == ["roto.ipynb: no es JSON válido"]


def test_notebook_imports_only_application_and_composition() -> None:
    # Escenario 11 y RF-09
    imported: set[str] = set()
    for node in _nodes():
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module == "job_helper":
                imported.update(f"job_helper.{alias.name}" for alias in node.names)
            else:
                imported.add(node.module)

    assert {name for name in imported if name.split(".")[0] == "job_helper"} == {
        "job_helper.application",
        "job_helper.composition",
    }


def test_notebook_loads_env_and_runs_use_case() -> None:
    # Escenario 11, RF-08, CB-07 y CB-08
    nodes = _nodes()
    imports = {
        (node.module, alias.name)
        for node in nodes
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    assert ("dotenv", "load_dotenv") in imports
    assert ("job_helper.composition", "ENV_PATH") in imports
    assert ("job_helper.composition", "build_select_and_score_offers") in imports

    [load] = _calls(nodes, "load_dotenv")
    assert [ast.unparse(argument) for argument in load.args] == ["ENV_PATH"]
    # Sin `override`, el entorno del proceso manda sobre `.env`.
    assert "override" not in {keyword.arg for keyword in load.keywords}

    [build] = _calls(nodes, "build_select_and_score_offers")
    assert build.args == []
    assert build.keywords == []
    assert any(
        isinstance(node, ast.Attribute)
        and node.attr == "execute"
        and node.value is build
        for node in nodes
    )


def test_notebook_runs_linkedin_use_case() -> None:
    # Escenario 9, RF-08, RF-09 y RNF-03
    nodes = _nodes()
    imports = {
        (node.module, alias.name)
        for node in nodes
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    assert (
        "job_helper.composition",
        "build_read_and_select_linkedin_offers",
    ) in imports

    [build] = _calls(nodes, "build_read_and_select_linkedin_offers")
    assert build.args == []
    assert build.keywords == []
    assert any(
        isinstance(node, ast.Attribute)
        and node.attr == "execute"
        and node.value is build
        for node in nodes
    )
    # La llamada de ficheros locales sigue en el notebook.
    assert len(_calls(nodes, "build_select_and_score_offers")) == 1

    [attempt] = [
        node
        for node in nodes
        if isinstance(node, ast.Try)
        and _calls(list(ast.walk(node)), "build_read_and_select_linkedin_offers")
    ]
    [handler] = attempt.handlers
    assert ast.unparse(handler.type) == "DomainError"

    compared = {
        node.comparators[0].value
        for node in nodes
        if isinstance(node, ast.Compare)
        and ast.unparse(node.left) == f"{handler.name}.code"
        and [type(op) for op in node.ops] == [ast.Eq]
        and isinstance(node.comparators[0], ast.Constant)
    }
    assert compared == {"run.blocked", "linkedin.risk", "browser.in_use"}
    assert "data/run-block" in ast.unparse(handler)


MARK_HELPERS = {
    "mark_offer": (["offer_id", "mark"], "build_mark_offer"),
    "unmark_offer": (["offer_id"], "build_unmark_offer"),
}


def _functions(nodes: list[ast.AST]) -> dict[str, ast.FunctionDef]:
    return {node.name: node for node in nodes if isinstance(node, ast.FunctionDef)}


def test_notebook_defines_mark_helpers() -> None:
    # Escenario 13 y RF-10
    nodes = _nodes()
    imports = {
        (node.module, alias.name)
        for node in nodes
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    functions = _functions(nodes)

    for name, (arguments, builder) in MARK_HELPERS.items():
        assert ("job_helper.composition", builder) in imports
        function = functions[name]
        assert [argument.arg for argument in function.args.args] == arguments
        # La operación va dentro del `try`, y el error se muestra sin traza.
        [attempt] = function.body
        assert isinstance(attempt, ast.Try)
        [build] = _calls(nodes, builder)
        assert build.args == []
        assert build.keywords == []
        [handler] = attempt.handlers
        assert ast.unparse(handler.type) == "DomainError"
        assert ast.unparse(handler.body[0]) == f"print({handler.name})"


def test_notebook_controls_run_only_on_click(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    displayed = []
    saved = SimpleNamespace(
        offer_id="1", title="Oferta guardada", company="Empresa", mark=None
    )
    recommended = SimpleNamespace(
        offer_id="2",
        title="Oferta recomendada",
        company="Empresa",
        url="https://example.com/2",
        total=90,
        aspects=(),
        similar=(),
    )
    selection = SelectedAndScoredOffers(
        best=(recommended,), left_out=(), rejected=(), memory_available=True
    )
    application = SimpleNamespace(
        title=saved.title,
        company=saved.company,
        bundle=tmp_path / "Candidatura.zip",
        keywords=SimpleNamespace(matched=(), review=()),
    )

    def search():
        calls.append("linkedin")
        return SimpleNamespace(
            selection=selection,
            searches=1,
            offers_opened=1,
            offers_read=1,
            pending_reviewed=0,
            stop=None,
        )

    def prepare_saved(offer_id):
        calls.append(("saved", offer_id))
        return application

    def prepare_recommended(subset, *, origin):
        calls.append((origin, tuple(offer.offer_id for offer in subset.best)))
        return SimpleNamespace(documents=(application,), failures=())

    def mark(*, offer_id, mark=None):
        calls.append(("mark", offer_id, mark))
        saved.mark = mark
        return SimpleNamespace(
            title=saved.title, company=saved.company, mark=mark, memory_updated=True
        )

    monkeypatch.setattr(dotenv, "load_dotenv", lambda _path: None)
    monkeypatch.setattr(IPython.display, "display", displayed.append)
    monkeypatch.setattr(
        composition,
        "build_check_profile_and_criteria",
        lambda: SimpleNamespace(
            execute=lambda: SimpleNamespace(
                planned_searches=2,
                max_searches=2,
                dominated_terms=12,
                learning_terms=6,
            )
        ),
    )
    monkeypatch.setattr(
        composition,
        "build_read_and_select_linkedin_offers",
        lambda: SimpleNamespace(execute=search),
    )
    monkeypatch.setattr(
        composition,
        "build_select_and_score_offers",
        lambda: SimpleNamespace(execute=lambda: calls.append("local") or selection),
    )
    monkeypatch.setattr(
        composition,
        "read_notebook_downloads",
        lambda: SimpleNamespace(
            output_path=tmp_path, href=lambda path: f"/files/{path.name}"
        ),
    )
    monkeypatch.setattr(
        composition,
        "build_prepare_application_documents",
        lambda **_: SimpleNamespace(
            saved_linkedin_offers=lambda: (saved,),
            execute_saved_linkedin_offer=prepare_saved,
            execute=prepare_recommended,
        ),
    )
    monkeypatch.setattr(
        composition,
        "build_mark_offer",
        lambda: SimpleNamespace(saved_offers=lambda: (saved,), execute=mark),
    )
    monkeypatch.setattr(
        composition, "build_unmark_offer", lambda: SimpleNamespace(execute=mark)
    )

    namespace = {}
    for cell_id, cell in _code_cells(NOTEBOOK):
        exec(compile("".join(cell["source"]), cell_id, "exec"), namespace)  # noqa: S102

    assert calls == []
    document_picker = namespace["document_picker"]
    generate = namespace["generate_button"]
    assert generate.disabled
    document_picker.value = ("saved", "1")
    assert not generate.disabled
    generate.click()
    assert calls == [("saved", "1")]
    assert any("download=" in getattr(item, "data", "") for item in displayed)

    namespace["linkedin_button"].click()
    assert calls[-1] == "linkedin"
    assert any("Las mejores (1)" in getattr(item, "data", "") for item in displayed)
    document_picker.value = ("recommended", "2")
    generate.click()
    assert calls[-1] == ("linkedin", ("2",))
    namespace["local_button"].click()
    assert calls[-1] == "local"

    mark_picker = namespace["mark_picker"]
    mark_picker.value = "1"
    apply = namespace["applied_button"]
    remove = namespace["unmark_button"]
    assert remove.disabled
    apply.click()
    assert calls[-1] == ("mark", "1", "applied")
    assert "Ya apliqué" in mark_picker.label and apply.disabled and not remove.disabled
    remove.click()
    assert calls[-1] == ("mark", "1", None)
    assert "Sin marca" in mark_picker.label and remove.disabled


def test_notebook_shows_offer_id() -> None:
    # RF-10
    shown = {
        ast.unparse(node)
        for node in ast.walk(_functions(_nodes())["show_offer"])
        if isinstance(node, ast.Attribute)
    }

    assert "offer.offer_id" in shown


def test_git_does_not_ignore_notebook() -> None:
    # Escenario 12. `check-ignore` sale con 1 cuando ninguna regla ignora la ruta.
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--quiet", str(NOTEBOOK)],
        cwd=REPOSITORY_ROOT,
        check=False,
    )

    assert result.returncode == 1


def _memory_warning(function: ast.FunctionDef, field: str) -> ast.If:
    """El `if` que avisa cuando `field` es falso."""
    guards = [
        node
        for node in function.body
        if isinstance(node, ast.If)
        and ast.unparse(node.test).startswith("not ")
        and ast.unparse(node.test).endswith(f".{field}")
    ]
    assert len(guards) == 1
    return guards[0]


def test_notebook_warns_without_memory() -> None:
    # RF-12 y RNF-07
    nodes = _nodes()
    functions = _functions(nodes)
    assert len(_calls(nodes, "show_selection")) == 1
    assert len(_calls(nodes, "show_mark")) == 2

    for name, field in (
        ("show_selection", "memory_available"),
        ("show_mark", "memory_updated"),
    ):
        guard = _memory_warning(functions[name], field)
        text = "".join(
            node.value
            for node in ast.walk(guard)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        )
        assert "Aviso" in text
        assert "memoria" in text
        assert any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "print"
            for node in ast.walk(guard)
        )
        # El aviso no copia el `offer_id` ni la marca.
        assert "offer_id" not in ast.unparse(guard)
        assert ".mark" not in ast.unparse(guard)


def test_notebook_shows_deterministic_scores_and_similar_offers() -> None:
    nodes = _nodes()
    attributes = {node.attr for node in nodes if isinstance(node, ast.Attribute)}
    assert {"aspects", "reason", "similar", "pending_reviewed"} <= attributes
    assert {"dominated_terms", "learning_terms"} <= attributes
    assert "unscored" not in attributes
    assert all(
        node.format_spec is None
        for node in nodes
        if isinstance(node, ast.FormattedValue)
        and ast.unparse(node.value) == "offer.total"
    )
