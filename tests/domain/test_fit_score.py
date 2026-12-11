"""Puntuación determinista de las ofertas con aritmética exacta."""

from dataclasses import replace

import pytest
from support import ALL_SIGNALS, CRITERIA, PROFILE, RUBRIC, make_criteria, make_offer

from job_helper.domain import (
    CompanySizeRange,
    CompanyTrustSignal,
    Modality,
    ProfileTerms,
    RubricAspect,
    Seniority,
    fit_aspects,
    profile_terms,
    score_offer,
)

TERMS = ProfileTerms(dominated=("python", "sql"), learning=("go",))


def _score(aspect: RubricAspect, offer=None, terms=TERMS, criteria=CRITERIA) -> int:
    scores = fit_aspects(offer or make_offer(), terms, criteria)
    return next(item.score for item in scores if item.aspect is aspect)


# --- stack_fit ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Python y Go", 85),
        ("Go", 70),
        ("Python SQL", 100),
        ("Java", 0),
        ("Python, SQL y Go", 90),
        ("PYTHON con sql", 100),
        ("Python, Java y Go", 57),
        ("Python o Java", 100),
        ("Python o Java. Python y Docker.", 50),
        ("Build services in Python. Help us define requirements.", 100),
    ],
)
def test_stack_fit_weights_dominated_and_learning_terms(
    description: str, expected: int
) -> None:
    offer = make_offer(title="Puesto", description=description)

    assert _score(RubricAspect.STACK_FIT, offer) == expected


def test_stack_fit_reads_the_title_too() -> None:
    offer = make_offer(title="Backend Go", description="nada")

    assert _score(RubricAspect.STACK_FIT, offer) == 70


def test_stack_fit_without_terms_is_zero() -> None:
    assert _score(RubricAspect.STACK_FIT, terms=ProfileTerms()) == 0


def test_stack_fit_matches_whole_words_without_accents() -> None:
    terms = ProfileTerms(dominated=("integración",), learning=())

    assert (
        _score(RubricAspect.STACK_FIT, make_offer(description="Integracion"), terms)
        == 100
    )
    assert (
        _score(RubricAspect.STACK_FIT, make_offer(description="integraciones"), terms)
        == 0
    )


def test_repeated_terms_and_aliases_count_once() -> None:
    terms = ProfileTerms(
        dominated=("JS", "JavaScript"), learning=("javascript", "Java")
    )
    offer = make_offer(description="JavaScript, JS, Python.")

    assert _score(RubricAspect.STACK_FIT, offer, terms) == 50


def test_stack_uses_required_section_and_ignores_optional_tools() -> None:
    offer = make_offer(
        title="Automation Engineer",
        description=(
            "Our previous projects used Java. Requirements:\n"
            "Hands-on experience with n8n, REST API and Power Automate.\n"
            "Nice to have: Kubernetes and Terraform."
        ),
    )
    terms = ProfileTerms(dominated=("n8n", "integración de APIs REST"), learning=())
    score = fit_aspects(offer, terms, CRITERIA)[0]

    assert score.score == 67
    assert score.reason == (
        "Dominadas (n8n, REST APIs). Sin coincidencia en el perfil (Power Automate)"
    )


def test_stack_reads_requirements_in_flattened_spanish_description() -> None:
    offer = make_offer(
        description=(
            "Nuestros proyectos usan TypeScript. ¿Qué buscamos? Python y SQL. "
            "Requisitos valorables Docker."
        ),
    )

    assert _score(RubricAspect.STACK_FIT, offer) == 100


# --- seniority ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("seniority", "title", "expected"),
    [
        ("Mid", "Puesto", 100),
        ("Senior", "Puesto", 0),
        (None, "Desarrollador Jr", 0),
        (None, "Desarrollador mid", 100),
        (None, "Sr Engineer", 0),
        (None, "Desarrollador", 50),
        ("Mid-Senior", "Puesto", 100),
        ("Mid", "Senior Engineer", 100),  # el campo manda sobre el título
    ],
)
def test_seniority(seniority: str | None, title: str, expected: int) -> None:
    offer = make_offer(seniority=seniority, title=title)

    assert _score(RubricAspect.SENIORITY, offer) == expected


def test_seniority_follows_the_desired_level() -> None:
    criteria = make_criteria(**{"preferences.desired_seniority": Seniority.JUNIOR})

    assert (
        _score(
            RubricAspect.SENIORITY, make_offer(title="Junior dev"), criteria=criteria
        )
        == 100
    )


# --- modality_and_location -----------------------------------------------------


@pytest.mark.parametrize(
    ("modality", "location", "expected"),
    [
        (Modality.REMOTE, "Villaejemplo", 100),
        (Modality.REMOTE, "Otra", 50),
        (Modality.HYBRID, "Villaejemplo", 75),
        (Modality.HYBRID, "Otra", 25),
        (Modality.ONSITE, "Villaejemplo", 50),
        (Modality.ONSITE, "Otra", 0),
        (None, "Villaejemplo", 75),  # modalidad desconocida vale 50
        (None, None, 25),  # lugar ausente vale 0
        (Modality.REMOTE, None, 50),
        (Modality.HYBRID, "Villaejemplo, España", 75),
    ],
)
def test_modality_and_location(
    modality: Modality | None, location: str | None, expected: int
) -> None:
    offer = make_offer(modality=modality, location=location)

    assert _score(RubricAspect.MODALITY_AND_LOCATION, offer) == expected


@pytest.mark.parametrize(
    ("modality", "location", "expected"),
    [
        (Modality.REMOTE, "Barcelona, Catalonia, Spain", 100),
        (Modality.REMOTE, "Madrid, España", 100),
        (Modality.REMOTE, "European Union", 100),
        (Modality.REMOTE, "Germany (Remote)", 100),
        (Modality.REMOTE, "Paris", 100),
        (Modality.REMOTE, "Paris, Texas, United States", 50),
        (Modality.REMOTE, "EMEA", 50),
        (Modality.REMOTE, None, 50),
        (Modality.HYBRID, "Spain", 25),
        (None, "France", 25),
    ],
)
def test_europe_is_preferred_only_for_remote_offers(
    modality: Modality | None, location: str | None, expected: int
) -> None:
    criteria = make_criteria(
        **{
            "preferences.locations": ("Barcelona",),
            "preferences.remote_locations": ("Europe",),
        }
    )

    assert (
        _score(
            RubricAspect.MODALITY_AND_LOCATION,
            make_offer(modality=modality, location=location),
            criteria=criteria,
        )
        == expected
    )


# --- salary --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("salary_min", "salary_max", "expected"),
    [
        (None, 29999, 0),  # por debajo del mínimo
        (None, 30000, 0),  # en el mínimo
        (None, 35000, 50),
        (None, 33333, 33),  # 33,33
        (None, 37500, 75),
        (None, 39999, 100),  # 99,99 → 100
        (None, 40000, 100),  # en el deseado
        (None, 60000, 100),
        (35000, None, 50),  # solo mínimo publicado
        (20000, 35000, 50),  # se usa el máximo
    ],
)
def test_salary(
    salary_min: float | None, salary_max: float | None, expected: int
) -> None:
    offer = make_offer(salary_min=salary_min, salary_max=salary_max)

    assert _score(RubricAspect.SALARY, offer) == expected


@pytest.mark.parametrize(("rule", "expected"), [(True, 100), (False, 0)])
def test_missing_salary_follows_the_rule(rule: bool, expected: int) -> None:
    criteria = make_criteria(**{"rules.missing_salary_does_not_penalize": rule})

    assert _score(RubricAspect.SALARY, make_offer(), criteria=criteria) == expected


# --- company_trust y company_size ---------------------------------------------


@pytest.mark.parametrize(
    ("present", "expected"),
    [
        ((), 0),
        ((CompanyTrustSignal.VERIFIED_PAGE,), 20),
        ((CompanyTrustSignal.VERIFIED_PAGE, CompanyTrustSignal.REPOST), 40),
        (ALL_SIGNALS, 100),
    ],
)
def test_company_trust_counts_configured_signals(present: tuple, expected: int) -> None:
    offer = make_offer(company_trust_signals=present)

    assert _score(RubricAspect.COMPANY_TRUST, offer) == expected


def test_company_trust_without_configured_signals_is_zero() -> None:
    criteria = make_criteria(**{"preferences.company_trust_signals": ()})
    offer = make_offer(company_trust_signals=ALL_SIGNALS)

    assert _score(RubricAspect.COMPANY_TRUST, offer, criteria=criteria) == 0


def test_company_trust_ignores_signals_not_configured() -> None:
    criteria = make_criteria(
        **{
            "preferences.company_trust_signals": (
                CompanyTrustSignal.VERIFIED_PAGE,
                CompanyTrustSignal.COMPANY_AGE,
                CompanyTrustSignal.REPOST,
            )
        }
    )
    offer = make_offer(
        company_trust_signals=(
            CompanyTrustSignal.VERIFIED_PAGE,
            CompanyTrustSignal.EMPLOYEE_COUNT,
        )
    )

    assert _score(RubricAspect.COMPANY_TRUST, offer, criteria=criteria) == 33


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        ((11, 50), 100),
        ((51, 200), 100),
        ((20, 20), 100),
        ((11, 200), 0),  # no cabe en un solo rango
        ((201, 500), 0),
        ((1, 10), 0),
        (None, 0),
    ],
)
def test_company_size(size: tuple[int, int] | None, expected: int) -> None:
    assert _score(RubricAspect.COMPANY_SIZE, make_offer(company_size=size)) == expected


def test_company_size_without_ranges_is_zero() -> None:
    criteria = make_criteria(**{"preferences.company_size": ()})

    assert (
        _score(
            RubricAspect.COMPANY_SIZE,
            make_offer(company_size=(20, 20)),
            criteria=criteria,
        )
        == 0
    )


# --- total y determinismo -----------------------------------------------------


def test_total_is_rounded_weighted_sum() -> None:
    offer = make_offer(
        description="Python y Go",
        seniority="Mid",
        company_trust_signals=(CompanyTrustSignal.VERIFIED_PAGE,),
        company_size=(20, 30),
    )

    scored = score_offer(offer, TERMS, CRITERIA)

    assert [item.score for item in scored.aspects] == [85, 100, 100, 100, 20, 100]
    # (85·30 + 100·15 + 100·15 + 100·15 + 20·15 + 100·10) / 100 = 83,5 → 84
    assert scored.total == 84
    assert isinstance(scored.total, int)


def test_total_rounds_half_up() -> None:
    rubric = replace(
        RUBRIC,
        stack_fit=50,
        seniority=50,
        modality_and_location=0,
        salary=0,
        company_trust=0,
        company_size=0,
    )
    criteria = make_criteria(rubric=rubric)
    # stack 70 y seniority 50 → 60 exacto; stack 85 y seniority 50 → 67,5 → 68.
    assert (
        score_offer(make_offer(title="x", description="Go"), TERMS, criteria).total
        == 60
    )
    assert (
        score_offer(
            make_offer(title="x", description="Python y Go"), TERMS, criteria
        ).total
        == 68
    )


def test_aspects_follow_rubric_order_with_reasons() -> None:
    scored = score_offer(make_offer(), TERMS, CRITERIA)

    assert [item.aspect for item in scored.aspects] == list(RubricAspect)
    assert all(item.reason.strip() for item in scored.aspects)


def test_score_is_deterministic_with_reasons() -> None:
    offer = make_offer(
        description="Python, SQL y Go en remoto",
        salary_max=35000,
        company_trust_signals=(CompanyTrustSignal.EMPLOYEE_COUNT,),
        company_size=(51, 200),
    )
    first = score_offer(offer, TERMS, CRITERIA)

    for _ in range(100):
        assert score_offer(offer, TERMS, CRITERIA) == first


@pytest.mark.parametrize(
    ("offer_changes", "aspect", "reason"),
    [
        (
            {"description": "Python y Go"},
            RubricAspect.STACK_FIT,
            "Dominadas (Python). En aprendizaje (Golang)",
        ),
        ({}, RubricAspect.SALARY, "salario no publicado; no penaliza"),
        (
            {"salary_max": 35000},
            RubricAspect.SALARY,
            "35000 €, entre el mínimo y el deseado",
        ),
        (
            {"title": "Dev", "seniority": None},
            RubricAspect.SENIORITY,
            "nivel no publicado",
        ),
        (
            {"company_size": (51, 200)},
            RubricAspect.COMPANY_SIZE,
            "tamaño 51-200 dentro de 51-200",
        ),
        ({}, RubricAspect.COMPANY_SIZE, "tamaño no publicado"),
        (
            {"company_trust_signals": (CompanyTrustSignal.VERIFIED_PAGE,)},
            RubricAspect.COMPANY_TRUST,
            "1 de 5 señales: verified_page",
        ),
        (
            {"modality": None, "location": None},
            RubricAspect.MODALITY_AND_LOCATION,
            "modalidad no publicada; lugar no publicado",
        ),
    ],
)
def test_reasons_are_generated_by_rules(
    offer_changes: dict, aspect: RubricAspect, reason: str
) -> None:
    scores = fit_aspects(make_offer(**offer_changes), TERMS, CRITERIA)

    assert next(item.reason for item in scores if item.aspect is aspect) == reason


def test_profile_terms_come_from_the_profile_stack() -> None:
    terms = profile_terms(PROFILE)

    assert terms == ProfileTerms(dominated=("python", "sql"), learning=("go",))


def test_company_size_range_is_inclusive() -> None:
    criteria = make_criteria(
        **{"preferences.company_size": (CompanySizeRange(minimum=10, maximum=10),)}
    )

    assert (
        _score(
            RubricAspect.COMPANY_SIZE,
            make_offer(company_size=(10, 10)),
            criteria=criteria,
        )
        == 100
    )
