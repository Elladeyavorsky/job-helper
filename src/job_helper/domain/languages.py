"""Idiomas que una oferta menciona y si alguno no está entre los aceptados.

Misma regla que venturars/job-helper: una oferta que nombra un idioma de la
tabla que no está en `accepted_languages` se descarta. Cada idioma se reconoce
por sus nombres en español y en inglés, como palabra completa.
"""

from job_helper.domain.text_match import contains_term, same_text

LANGUAGE_NAMES: dict[str, tuple[str, ...]] = {
    "español": ("español", "castellano", "spanish"),
    "inglés": ("inglés", "english"),
    "alemán": ("alemán", "german"),
    "francés": ("francés", "french"),
    "italiano": ("italiano", "italian"),
    "portugués": ("portugués", "portuguese"),
    "catalán": ("catalán", "catalan"),
    "euskera": ("euskera", "vasco", "basque"),
    "gallego": ("gallego", "galician"),
    "chino": ("chino", "mandarín", "chinese", "mandarin"),
    "japonés": ("japonés", "japanese"),
    "neerlandés": ("neerlandés", "holandés", "dutch"),
    "árabe": ("árabe", "arabic"),
    "ruso": ("ruso", "russian"),
    "polaco": ("polaco", "polish"),
    "rumano": ("rumano", "romanian"),
    "coreano": ("coreano", "korean"),
    "turco": ("turco", "turkish"),
    "griego": ("griego", "greek"),
    "sueco": ("sueco", "swedish"),
    "danés": ("danés", "danish"),
    "noruego": ("noruego", "norwegian"),
    "finés": ("finés", "finlandés", "finnish"),
    "checo": ("checo", "czech"),
    "húngaro": ("húngaro", "hungarian"),
    "hebreo": ("hebreo", "hebrew"),
    "hindi": ("hindi",),
    "ucraniano": ("ucraniano", "ukrainian"),
}


def unaccepted_language(text: str, accepted: tuple[str, ...]) -> str | None:
    """El primer idioma de la tabla que el texto nombra y no está aceptado."""
    for language, names in LANGUAGE_NAMES.items():
        if any(same_text(name, wanted) for name in names for wanted in accepted):
            continue
        if any(contains_term(text, name) for name in names):
            return language
    return None
