"""Comparación de textos sin atender a mayúsculas, acentos ni espacios de más."""

import re
import unicodedata


def normalize(text: str) -> str:
    """Devuelve el texto en la forma en la que se compara."""
    decomposed = unicodedata.normalize("NFKD", text)
    unmarked = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    return " ".join(unmarked.casefold().split())


def same_text(a: str, b: str) -> bool:
    """Indica si dos textos son iguales una vez normalizados."""
    return normalize(a) == normalize(b)


def contains_term(text: str, term: str) -> bool:
    """Indica si el término aparece en el texto como palabra o frase completa."""
    wanted = normalize(term)
    if not wanted:
        return False
    # No se usa \b: un término como «C++» empieza o acaba en un signo.
    pattern = rf"(?<!\w){re.escape(wanted)}(?!\w)"
    return re.search(pattern, normalize(text)) is not None
