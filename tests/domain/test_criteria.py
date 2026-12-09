"""Reglas de dominio de los criterios."""

from dataclasses import FrozenInstanceError, fields, replace

import pytest

from job_helper.domain import (
    Criteria,
    DomainError,
    Exclusions,
    Limits,
    Modality,
    ModelGuidance,
    Preferences,
    Rubric,
    RubricAspect,
    SalaryPreference,
    ScoringRules,
    Search,
    SearchQuery,
)

SEARCH = Search(
    roles=("rol a", "rol b"),
    locations=("lugar a",),
    modality=Modality.REMOTE,
    posted_within="r86400",
)
LIMITS = Limits(
    max_searches=3, max_offers_opened=30, max_offers_opened_per_day=60, fit_threshold=70
)
SALARY = SalaryPreference(minimum=1000, desired=(2000, 3000))
RUBRIC = Rubric(
    role_fit=30,
    stack_fit=20,
    seniority=15,
    modality_and_location=10,
    salary=10,
    company_and_sector=15,
)
# CB-07: las listas de preferences y exclusions pueden estar vacías.
PREFERENCES = Preferences(
    levels=(),
    modalities=(),
    hybrid_locations=(),
    salary=SALARY,
    company_types=(),
    prefers_own_product=True,
    sectors=(),
    contract_preferred="indefinido",
    contract_accepted=(),
)
EXCLUSIONS = Exclusions(
    seniority=(),
    modalities=(),
    hybrid_outside_preferred_locations=True,
    salary_below_minimum=True,
    title_words=(),
    description_words=(),
    sectors=(),
    contract_types=(),
)
CRITERIA = Criteria(
    searches=(SEARCH,),
    limits=LIMITS,
    preferences=PREFERENCES,
    exclusions=EXCLUSIONS,
    accepted_languages=("es",),
    model_guidance=ModelGuidance(penalize=()),
    rubric=RUBRIC,
    rules=ScoringRules(missing_data_does_not_penalize=True),
)


def _assert_rule(part: object, changes: dict, code: str, field: str | None) -> None:
    """`replace` construye de nuevo la parte y repite sus comprobaciones."""
    with pytest.raises(DomainError) as raised:
        replace(part, **changes)

    assert raised.value.code == code
    assert raised.value.field == field


def test_valid_criteria_count_planned_searches() -> None:
    second = replace(SEARCH, roles=("rol c",), locations=("lugar a", "lugar b"))

    criteria = replace(
        CRITERIA,
        searches=(SEARCH, second),
        limits=replace(LIMITS, max_searches=4),
    )

    # 2 roles x 1 lugar + 1 rol x 2 lugares, justo en el máximo.
    assert criteria.planned_searches() == 4


def test_search_queries_pair_roles_and_locations_in_order() -> None:
    first = replace(SEARCH, roles=("rol a", "rol b"), locations=("lugar a", "lugar b"))
    second = Search(
        roles=("rol c",),
        locations=("lugar c",),
        modality=Modality.HYBRID,
        posted_within="r3600",
    )
    criteria = replace(
        CRITERIA,
        searches=(first, second),
        limits=replace(LIMITS, max_searches=5),
    )

    queries = criteria.search_queries()

    assert isinstance(queries, tuple)
    assert [(query.role, query.location) for query in queries] == [
        ("rol a", "lugar a"),
        ("rol a", "lugar b"),
        ("rol b", "lugar a"),
        ("rol b", "lugar b"),
        ("rol c", "lugar c"),
    ]
    assert queries[-1] == SearchQuery(
        role="rol c",
        location="lugar c",
        modality=Modality.HYBRID,
        posted_within="r3600",
    )
    assert {(query.modality, query.posted_within) for query in queries[:4]} == {
        (Modality.REMOTE, "r86400")
    }
    assert len(queries) == criteria.planned_searches()


def test_daily_limit_is_not_compared_with_run_limit() -> None:
    # CB-10: cualquiera de los dos puede ser el mayor.
    for per_run, per_day in ((30, 1), (1, 30)):
        replace(LIMITS, max_offers_opened=per_run, max_offers_opened_per_day=per_day)


@pytest.mark.parametrize("field", ["searches", "accepted_languages"])
def test_criteria_list_cannot_be_empty(field: str) -> None:
    _assert_rule(CRITERIA, {field: ()}, "criteria.invalid", field)


@pytest.mark.parametrize("field", ["roles", "locations"])
def test_search_needs_a_role_and_a_location(field: str) -> None:
    _assert_rule(SEARCH, {field: ()}, "criteria.invalid", field)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("max_searches", 0),
        ("max_offers_opened", 0),
        ("max_offers_opened_per_day", 0),
        ("max_offers_opened_per_day", -1),
        ("fit_threshold", -1),
        ("fit_threshold", 101),
    ],
)
def test_limit_out_of_range(field: str, value: int) -> None:
    _assert_rule(LIMITS, {field: value}, "criteria.invalid", field)


@pytest.mark.parametrize("threshold", [0, 100])
def test_limits_accept_their_boundaries(threshold: int) -> None:
    Limits(
        max_searches=1,
        max_offers_opened=1,
        max_offers_opened_per_day=1,
        fit_threshold=threshold,
    )


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"minimum": -1}, "minimum"),
        ({"desired": (-1, 3000)}, "desired"),
        ({"desired": (2000, -1)}, "desired"),
    ],
)
def test_salary_cannot_be_negative(changes: dict, field: str) -> None:
    _assert_rule(SALARY, changes, "criteria.invalid", field)


def test_salary_range_must_be_ordered() -> None:
    _assert_rule(SALARY, {"desired": (3000, 2000)}, "criteria.order", "desired")


def test_salary_accepts_zero_and_equal_range() -> None:
    SalaryPreference(minimum=0, desired=(0, 0))


def test_rubric_weight_cannot_be_negative() -> None:
    # La suma sigue en 100: el fallo es solo el peso negativo.
    _assert_rule(
        RUBRIC,
        {"role_fit": -5, "stack_fit": 55},
        "criteria.invalid",
        "role_fit",
    )


@pytest.mark.parametrize("role_fit", [29, 31])
def test_rubric_must_sum_100(role_fit: int) -> None:
    _assert_rule(RUBRIC, {"role_fit": role_fit}, "criteria.total", None)


def test_rubric_aspects_match_rubric_fields() -> None:
    names = [field.name for field in fields(Rubric)]

    assert [aspect.value for aspect in RubricAspect] == names
    for aspect in RubricAspect:
        assert RUBRIC.weight(aspect) == getattr(RUBRIC, aspect.value)


def test_planned_searches_cannot_exceed_the_budget() -> None:
    _assert_rule(
        CRITERIA,
        {"limits": replace(LIMITS, max_searches=1)},
        "criteria.budget",
        "searches",
    )


def test_criteria_are_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        CRITERIA.searches = ()


def test_modality_vocabulary_is_closed() -> None:
    assert {modality.value for modality in Modality} == {"remote", "hybrid", "onsite"}
