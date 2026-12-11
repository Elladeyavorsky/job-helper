"""Idiomas nombrados en una oferta, con la regla de venturars/job-helper."""

import pytest

from job_helper.domain.languages import LANGUAGE_NAMES, unaccepted_language

ACCEPTED = ("español", "inglés")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Se valora inglés y español", None),
        ("English required", None),
        ("Castellano nativo", None),
        ("Alemán C1", "alemán"),
        ("German speaker", "alemán"),
        ("Se valora francés", "francés"),
        ("Sin idiomas", None),
        ("Germany office", None),  # palabra completa
    ],
)
def test_unaccepted_language(text: str, expected: str | None) -> None:
    assert unaccepted_language(text, ACCEPTED) == expected


def test_accepted_language_by_any_of_its_names() -> None:
    assert unaccepted_language("German", ("alemán",)) is None
    assert unaccepted_language("Alemán", ("German",)) is None


def test_language_table_has_28_languages() -> None:
    assert len(LANGUAGE_NAMES) == 28
