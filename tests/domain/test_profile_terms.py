"""Términos del stack del perfil, con las reglas de venturars/job-helper."""

from dataclasses import replace

import pytest
from support import PROFILE

from job_helper.domain import ProfileTerms, profile_terms, split_terms


@pytest.mark.parametrize(
    ("text", "terms"),
    [
        ("Python y PostgreSQL.", ("python", "postgresql")),
        ("Python, SQL, Git", ("python", "sql", "git")),
        ("Python\nSQL\n\nGit", ("python", "sql", "git")),
        (
            "- Python\n- SQL y PostgreSQL\n* Git\n1. pytest",
            ("python", "sql", "postgresql", "git", "pytest"),
        ),
        ("Python;\nSQL.", ("python", "sql")),
        ("Integración de modelos Y Docker", ("integración de modelos", "docker")),
        ("", ()),
        ("  ,  ,", ()),
        # Los repetidos se conservan, como en venturars.
        ("Python, python", ("python", "python")),
    ],
)
def test_split_terms(text: str, terms: tuple[str, ...]) -> None:
    assert split_terms(text) == terms


def test_y_inside_a_word_does_not_split() -> None:
    assert split_terms("Hydra y Yarn") == ("hydra", "yarn")


def test_profile_terms_read_both_stack_sections() -> None:
    profile = replace(PROFILE, stack_mastered="Python y Go", stack_learning="Rust.")

    assert profile_terms(profile) == ProfileTerms(
        dominated=("python", "go"), learning=("rust",)
    )
