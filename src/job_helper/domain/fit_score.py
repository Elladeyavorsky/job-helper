"""Puntuación determinista del encaje de una oferta, sin modelos ni azar.

Las reglas son las de `fit_score.py` de venturars/job-helper: seis
subpuntuaciones de 0 a 100 redondeadas con la mitad hacia arriba y un total
ponderado con fracciones exactas, sin coma flotante. Cada subpuntuación lleva
un motivo corto que sale de los mismos datos: las mismas entradas dan la misma
nota y el mismo texto.
"""

import math
from fractions import Fraction

from job_helper.domain.criteria import Criteria, Preferences, RubricAspect
from job_helper.domain.modality import Modality
from job_helper.domain.offer import Offer
from job_helper.domain.offer_scoring import AspectScore, ScoredOffer
from job_helper.domain.profile_terms import ProfileTerms
from job_helper.domain.seniority import Seniority
from job_helper.domain.text_match import contains_term

FULL = 100
UNKNOWN_SCORE = 50
_HALF = Fraction(1, 2)
_DOMINATED_WEIGHT = Fraction(1)
_LEARNING_WEIGHT = Fraction(7, 10)

# Modalidad desconocida (`None`) vale lo mismo que en venturars: 50.
_MODALITY_SCORES = {
    Modality.REMOTE: 100,
    Modality.HYBRID: 50,
    Modality.ONSITE: 0,
    None: UNKNOWN_SCORE,
}
_MODALITY_NAMES = {
    Modality.REMOTE: "remoto",
    Modality.HYBRID: "híbrido",
    Modality.ONSITE: "presencial",
    None: "modalidad no publicada",
}
_SENIORITY_WORDS = {
    Seniority.JUNIOR: ("junior", "jr"),
    Seniority.MID: ("mid",),
    Seniority.SENIOR: ("senior", "sr"),
}


def round_half_up(value: Fraction) -> int:
    """Redondeo a entero con la mitad hacia arriba."""
    return math.floor(value + _HALF)


def fit_aspects(
    offer: Offer, terms: ProfileTerms, criteria: Criteria
) -> tuple[AspectScore, ...]:
    """Las seis notas de la oferta, en el orden de la rúbrica."""
    preferences = criteria.preferences
    scores = {
        RubricAspect.STACK_FIT: _stack_fit(offer, terms),
        RubricAspect.SENIORITY: _seniority(offer, preferences.desired_seniority),
        RubricAspect.MODALITY_AND_LOCATION: _modality_and_location(offer, preferences),
        RubricAspect.SALARY: _salary(offer, criteria),
        RubricAspect.COMPANY_TRUST: _company_trust(offer, preferences),
        RubricAspect.COMPANY_SIZE: _company_size(offer, preferences),
    }
    return tuple(
        AspectScore(aspect=aspect, score=score, reason=reason)
        for aspect, (score, reason) in scores.items()
    )


def weighted_total(aspects: tuple[AspectScore, ...], criteria: Criteria) -> int:
    """Suma de cada nota por su peso, sobre 100, redondeada."""
    weighted = sum(criteria.rubric.weight(item.aspect) * item.score for item in aspects)
    return round_half_up(Fraction(weighted, FULL))


def _stack_fit(offer: Offer, terms: ProfileTerms) -> tuple[int, str]:
    text = f"{offer.title}\n{offer.description}"
    weighted = [(term, _DOMINATED_WEIGHT) for term in terms.dominated] + [
        (term, _LEARNING_WEIGHT) for term in terms.learning
    ]
    total = sum((weight for _, weight in weighted), Fraction(0))
    if total == 0:
        return 0, "el perfil no tiene tecnologías en Dominado ni en En aprendizaje"
    found = [(term, weight) for term, weight in weighted if contains_term(text, term)]
    score = round_half_up(FULL * sum((w for _, w in found), Fraction(0)) / total)
    return score, f"{len(found)} de {len(weighted)} tecnologías del perfil"


def _seniority(offer: Offer, desired: Seniority) -> tuple[int, str]:
    text = offer.seniority if offer.seniority else offer.title
    levels = [
        level
        for level, words in _SENIORITY_WORDS.items()
        if any(contains_term(text, word) for word in words)
    ]
    if not levels:
        return UNKNOWN_SCORE, "nivel no publicado"
    found = ", ".join(level.value for level in levels)
    if desired in levels:
        return FULL, f"nivel {found}, el buscado"
    return 0, f"nivel {found}; se busca {desired.value}"


def _modality_and_location(offer: Offer, preferences: Preferences) -> tuple[int, str]:
    modality_half = _MODALITY_SCORES[offer.modality]
    in_place = offer.location is not None and any(
        contains_term(offer.location, place) for place in preferences.locations
    )
    location_half = FULL if in_place else 0
    if offer.location is None:
        place = "lugar no publicado"
    elif in_place:
        place = "en un lugar preferido"
    else:
        place = "fuera de los lugares preferidos"
    score = round_half_up(Fraction(modality_half + location_half, 2))
    return score, f"{_MODALITY_NAMES[offer.modality]}; {place}"


def _salary(offer: Offer, criteria: Criteria) -> tuple[int, str]:
    value = offer.salary_max if offer.salary_max is not None else offer.salary_min
    if value is None:
        if criteria.rules.missing_salary_does_not_penalize:
            return FULL, "salario no publicado; no penaliza"
        return 0, "salario no publicado; penaliza"
    preference = criteria.preferences.salary
    amount = f"{value:g} €"
    if value < preference.minimum:
        return 0, f"{amount}, por debajo del mínimo"
    if value >= preference.desired:
        return FULL, f"{amount}, llega al deseado"
    score = round_half_up(
        Fraction(FULL)
        * (Fraction(value) - Fraction(preference.minimum))
        / (Fraction(preference.desired) - Fraction(preference.minimum))
    )
    return score, f"{amount}, entre el mínimo y el deseado"


def _company_trust(offer: Offer, preferences: Preferences) -> tuple[int, str]:
    configured = list(dict.fromkeys(preferences.company_trust_signals))
    if not configured:
        return 0, "no hay señales de confianza configuradas"
    present = [signal for signal in configured if signal in offer.company_trust_signals]
    score = round_half_up(Fraction(FULL * len(present), len(configured)))
    names = ", ".join(signal.value for signal in present) or "ninguna"
    return score, f"{len(present)} de {len(configured)} señales: {names}"


def _company_size(offer: Offer, preferences: Preferences) -> tuple[int, str]:
    if offer.company_size is None:
        return 0, "tamaño no publicado"
    low, high = offer.company_size
    size = f"{low}" if low == high else f"{low}-{high}"
    for wanted in preferences.company_size:
        if wanted.minimum <= low and high <= wanted.maximum:
            return FULL, (f"tamaño {size} dentro de {wanted.minimum}-{wanted.maximum}")
    return 0, f"tamaño {size} fuera de los rangos preferidos"


def score_offer(offer: Offer, terms: ProfileTerms, criteria: Criteria) -> ScoredOffer:
    """La oferta con sus seis notas y su total."""
    aspects = fit_aspects(offer, terms, criteria)
    return ScoredOffer(
        offer=offer, aspects=aspects, total=weighted_total(aspects, criteria)
    )
