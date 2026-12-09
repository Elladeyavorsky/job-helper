"""Las plantillas del perfil, los criterios y las ofertas, y lo que git ignora o versiona.

Los ficheros reales de la persona no se abren: a git solo se le pasan sus nombres.
"""

import re
import subprocess
from pathlib import Path

import yaml

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$", re.MULTILINE)
MODALITIES = {"remote", "hybrid", "onsite"}
# Anula el fichero de exclusiones global para que no decida el resultado.
CHECK_IGNORE = ["git", "-c", "core.excludesFile=/dev/null", "check-ignore"]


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
    """Código de `git check-ignore`: 0 si la ruta se ignora y 1 si no."""
    return subprocess.run(
        [*CHECK_IGNORE, "--quiet", *options, path], cwd=REPOSITORY_ROOT, check=False
    ).returncode


def _ignore_source(path: str) -> str | None:
    """Fichero de la regla que ignora la ruta, o None si ninguna la ignora."""
    result = subprocess.run(
        [*CHECK_IGNORE, "-v", path],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 1:
        return None
    assert result.returncode == 0, result.stderr
    # Formato: <origen>:<línea>:<patrón>\t<ruta>
    source, _, pattern = result.stdout.split("\t")[0].split(":", 2)
    # Con -v, git sale con 0 también si decide una negación, que no ignora.
    return None if pattern.startswith("!") else source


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
        {
            "max_searches": int,
            "max_offers_opened": int,
            "max_offers_opened_per_day": int,
            "fit_threshold": int,
        },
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
        "max_offers_opened_per_day": 60,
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

    assert {search["modality"] for search in criteria["searches"]} <= MODALITIES
    assert set(criteria["preferences"]["modalities"]) <= MODALITIES
    assert set(criteria["exclusions"]["modalities"]) <= MODALITIES


def test_criteria_example_searches_fit_limit() -> None:
    criteria = _load_criteria()
    pairs = sum(
        len(search["roles"]) * len(search["locations"])
        for search in criteria["searches"]
    )

    assert pairs <= criteria["limits"]["max_searches"]


def test_offers_example_has_keys() -> None:
    # Escenario 18
    text = (REPOSITORY_ROOT / "offers.example.yaml").read_text(encoding="utf-8")
    offers = yaml.safe_load(text)
    required = {"offer_id", "url", "title", "company", "description"}
    every_key = required | {
        "location",
        "modality",
        "seniority",
        "salary_min",
        "salary_max",
        "contract_type",
        "sector",
        "required_languages",
    }

    assert isinstance(offers, list)
    for position, offer in enumerate(offers):
        assert isinstance(offer, dict), f"[{position}] no es un mapa"
        assert required <= set(offer) <= every_key, f"[{position}]: {set(offer)}"
    assert any(set(offer) == every_key for offer in offers)
    assert any(set(offer) == required for offer in offers)


def test_git_ignores_real_files() -> None:
    for name in ("profile.md", "criteria.yaml", "offers.yaml"):
        source = _ignore_source(name)
        assert source == ".gitignore", f"{name}: origen de la regla {source}"


def test_git_ignores_database() -> None:
    # Escenario 12 y RNF-03
    source = _ignore_source("data/offers.sqlite3")

    assert source == ".gitignore", f"origen de la regla {source}"


def test_git_ignores_activity_log() -> None:
    # Escenario 14 y RNF-03
    source = _ignore_source("data/linkedin_activity.log")

    assert source == ".gitignore", f"origen de la regla {source}"


def test_git_does_not_ignore_templates() -> None:
    # --no-index evalúa las reglas aunque la plantilla ya esté versionada.
    templates = ("profile.example.md", "criteria.example.yaml", "offers.example.yaml")
    for name in templates:
        assert _check_ignore(name, "--no-index") == 1, f"git ignora {name}"
