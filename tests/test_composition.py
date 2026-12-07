"""La raíz de composición, siempre con rutas explícitas o sin abrir nada."""

import inspect
from pathlib import Path

import pytest

from job_helper import composition
from job_helper.application import DomainError, ProfileAndCriteriaCheck

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PROFILE_EXAMPLE = REPOSITORY_ROOT / "profile.example.md"
CRITERIA_EXAMPLE = REPOSITORY_ROOT / "criteria.example.yaml"


def test_check_loads_example_templates() -> None:
    check = composition.build_check_profile_and_criteria(
        profile_path=PROFILE_EXAMPLE, criteria_path=CRITERIA_EXAMPLE
    )

    assert check.execute() == ProfileAndCriteriaCheck(
        planned_searches=3, max_searches=3
    )


@pytest.mark.parametrize(
    ("argument", "code"),
    [
        ("profile_path", "profile.not_found"),
        ("criteria_path", "criteria.not_found"),
    ],
)
def test_check_reports_missing_file(tmp_path: Path, argument: str, code: str) -> None:
    paths = {"profile_path": PROFILE_EXAMPLE, "criteria_path": CRITERIA_EXAMPLE}
    paths[argument] = tmp_path / "no-existe"
    check = composition.build_check_profile_and_criteria(**paths)

    with pytest.raises(DomainError) as caught:
        check.execute()

    assert caught.value.code == code
    assert caught.value.kind == "NOT_FOUND"
    assert str(paths[argument]) in str(caught.value)


def test_default_paths() -> None:
    parameters = inspect.signature(
        composition.build_check_profile_and_criteria
    ).parameters

    assert parameters["profile_path"].default == REPOSITORY_ROOT / "profile.md"
    assert parameters["criteria_path"].default == REPOSITORY_ROOT / "criteria.yaml"
