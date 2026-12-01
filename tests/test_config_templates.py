"""Las plantillas del perfil y de los criterios, y lo que git ignora o versiona.

Los ficheros reales de la persona no se abren: a git solo se le pasan sus nombres.
"""

import re
import subprocess
from pathlib import Path

import yaml

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$", re.MULTILINE)


def _sections(markdown: str, level: int) -> list[tuple[str, str]]:
    """Devuelve (título, cuerpo) de cada sección del nivel pedido, en orden."""
    headings = list(HEADING.finditer(markdown))
    sections = []
    for position, heading in enumerate(headings):
        if len(heading.group(1)) != level:
            continue
        end = next(
            (
                following.start()
                for following in headings[position + 1 :]
                if len(following.group(1)) <= level
            ),
            len(markdown),
        )
        sections.append((heading.group(2), markdown[heading.end() : end]))
    return sections


def _load_criteria() -> dict:
    text = (REPOSITORY_ROOT / "criteria.example.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def _is_number(value: object) -> bool:
    # bool es subclase de int y no cuenta como número.
    return isinstance(value, int | float) and not isinstance(value, bool)


def _assert_types(mapping: object, path: str, types: dict[str, type]) -> None:
    assert isinstance(mapping, dict), f"{path} no es un mapa"
    for key, expected in types.items():
        assert key in mapping, f"Falta {path}.{key}"
        assert type(mapping[key]) is expected, f"{path}.{key} no es {expected.__name__}"


def _check_ignore(path: str, *options: str) -> int:
    """Código de `git check-ignore`: 0 si la ruta se ignora y 1 si no.

    Anula el fichero de exclusiones global para que no decida el resultado.
    """
    command = ["git", "-c", "core.excludesFile=/dev/null", "check-ignore", "--quiet"]
    return subprocess.run(
        [*command, *options, path], cwd=REPOSITORY_ROOT, check=False
    ).returncode


def test_profile_example_has_sections() -> None:
    profile = (REPOSITORY_ROOT / "profile.example.md").read_text(encoding="utf-8")
    sections = _sections(profile, level=2)

    assert [title for title, _ in sections] == [
        "Resumen",
        "Experiencia",
        "Formación",
        "Stack",
        "Idiomas",
        "Qué busco",
        "Qué no quiero",
        "Ejemplos de ofertas ideales",
        "Ejemplos de ofertas que descartaría",
    ]
    for title, body in sections:
        assert HEADING.sub("", body).strip(), f"Sección sin contenido: {title}"

    subsections = _sections(dict(sections)["Stack"], level=3)
    assert [title for title, _ in subsections] == ["Dominado", "En aprendizaje"]
    for title, body in subsections:
        assert body.strip(), f"Sección sin contenido: {title}"


def test_criteria_example_has_keys_and_types() -> None:
    criteria = _load_criteria()

    _assert_types(
        criteria,
        "criteria",
        {
            "searches": list,
            "limits": dict,
            "preferences": dict,
            "exclusions": dict,
            "accepted_languages": list,
            "model_guidance": dict,
            "rubric": dict,
            "rules": dict,
        },
    )

    assert criteria["searches"], "searches está vacía"
    for position, search in enumerate(criteria["searches"]):
        _assert_types(
            search,
            f"searches[{position}]",
            {"roles": list, "locations": list, "modality": str, "posted_within": str},
        )
        assert search["posted_within"] == "r86400"

    _assert_types(
        criteria["limits"],
        "limits",
        {"max_searches": int, "max_offers_opened": int, "fit_threshold": int},
    )
    _assert_types(
        criteria["preferences"],
        "preferences",
        {
            "levels": list,
            "modalities": list,
            "hybrid_locations": list,
            "salary": dict,
            "company_types": list,
            "prefers_own_product": bool,
            "sectors": list,
            "contract_preferred": str,
            "contract_accepted": list,
        },
    )
    salary = criteria["preferences"]["salary"]
    _assert_types(salary, "preferences.salary", {"desired": list})
    assert _is_number(salary.get("minimum"))
    assert len(salary["desired"]) == 2
    assert all(_is_number(value) for value in salary["desired"])

    _assert_types(
        criteria["exclusions"],
        "exclusions",
        {
            "seniority": list,
            "modalities": list,
            "hybrid_outside_preferred_locations": bool,
            "salary_below_minimum": bool,
            "title_words": list,
            "description_words": list,
            "sectors": list,
            "contract_types": list,
        },
    )
    _assert_types(criteria["model_guidance"], "model_guidance", {"penalize": list})
    assert all(isinstance(item, str) for item in criteria["model_guidance"]["penalize"])
    assert criteria["rules"].get("missing_data_does_not_penalize") is True


def test_criteria_example_limits() -> None:
    limits = _load_criteria()["limits"]

    # La igualdad del mapa entero excluye también un límite de visitas a perfiles.
    assert limits == {
        "max_searches": 3,
        "max_offers_opened": 30,
        "fit_threshold": 70,
    }
    assert all(type(value) is int for value in limits.values())


def test_criteria_example_rubric_sums_100() -> None:
    rubric = _load_criteria()["rubric"]

    assert rubric == {
        "role_fit": 30,
        "stack_fit": 20,
        "seniority": 15,
        "modality_and_location": 10,
        "salary": 10,
        "company_and_sector": 15,
    }
    assert all(type(weight) is int for weight in rubric.values())
    assert sum(rubric.values()) == 100


def test_criteria_example_salary_range() -> None:
    salary = _load_criteria()["preferences"]["salary"]

    assert _is_number(salary["minimum"])
    assert len(salary["desired"]) == 2
    assert all(_is_number(value) for value in salary["desired"])
    lowest, highest = salary["desired"]
    assert lowest <= highest


def test_criteria_example_modality_vocabulary() -> None:
    criteria = _load_criteria()
    vocabulary = set(criteria["preferences"]["modalities"])

    assert {search["modality"] for search in criteria["searches"]} <= vocabulary
    assert set(criteria["exclusions"]["modalities"]) <= vocabulary


def test_git_ignores_real_files() -> None:
    for name in ("profile.md", "criteria.yaml"):
        assert _check_ignore(name) == 0, f"git no ignora {name}"


def test_git_does_not_ignore_templates() -> None:
    # --no-index evalúa las reglas aunque la plantilla ya esté versionada.
    for name in ("profile.example.md", "criteria.example.yaml"):
        assert _check_ignore(name, "--no-index") == 1, f"git ignora {name}"
