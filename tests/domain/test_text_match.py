"""Comparación de textos de la selección."""

import pytest

from job_helper.domain.text_match import contains_term, normalize, same_text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("  Programación   AVANZADA ", "programacion avanzada"),
        ("uno\tdos\n\ntres cuatro", "uno dos tres cuatro"),
        # La misma letra acentuada, escrita descompuesta.
        ("Ingéniéur", "ingenieur"),
        ("   ", ""),
    ],
)
def test_normalize(text: str, expected: str) -> None:
    assert normalize(text) == expected


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("Inglés", "  ingles ", True),
        ("Villa  Ejemplo", "villa ejemplo", True),
        ("inglés", "inglés B2", False),
        ("Villa Ejemplo", "VillaEjemplo", False),
    ],
)
def test_same_text(a: str, b: str, expected: bool) -> None:
    assert same_text(a, b) is expected


@pytest.mark.parametrize(
    ("text", "term"),
    [
        ("Java Developer", "java"),
        ("Senior Director", "director"),
        ("Developer (Java)", "Java"),
        ("Java-Kotlin", "Java"),
        ("Se pide   DISPONIBILIDAD\ntotal.", "disponibilidad total"),
        ("Atencion telefonica", "  atención   telefónica "),
        # CB-06: términos con signos.
        ("Soporte 24/7 incluido", "24/7"),
        ("Experto en C++", "C++"),
        ("C++, Rust", "c++"),
        ("Plataforma .NET", ".NET"),
    ],
)
def test_contains_whole_term(text: str, term: str) -> None:
    assert contains_term(text, term)


@pytest.mark.parametrize(
    ("text", "term"),
    [
        ("JavaScript Developer", "Java"),
        ("Subdirector", "director"),
        ("java_developer", "java"),
        ("mi_java", "java"),
        ("Java8", "Java"),
        ("Turnos 124/7", "24/7"),
        ("Turnos 24/70", "24/7"),
        ("ObjectiveC++", "C++"),
        # Los signos del término se toman al pie de la letra.
        ("Experto en C", "C++"),
        ("disponibilidad casi total", "disponibilidad total"),
        ("cualquier texto", ""),
        ("cualquier texto", "   "),
        ("", "java"),
    ],
)
def test_does_not_contain_term(text: str, term: str) -> None:
    assert not contains_term(text, term)
