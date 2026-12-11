"""Reglas de dominio de los criterios."""

from dataclasses import FrozenInstanceError, fields, replace

import pytest
from support import CRITERIA, LIMITS, RUBRIC, SALARY, SEARCH

from job_helper.domain import (
    HARD_MAX_OFFERS_OPENED,
    HARD_MAX_OFFERS_OPENED_PER_DAY,
    HARD_MAX_SEARCHES,
    CompanySizeRange,
    DomainError,
    Limits,
    Modality,
    Rubric,
    RubricAspect,
    SalaryPreference,
    Search,
    SearchQuery,
    Seniority,
)


def _assert_rule(part: object, changes: dict, code: str, field: str | None) -> None:
    """`replace` construye de nuevo la parte y repite sus comprobaciones."""
    with pytest.raises(DomainError) as raised:
        replace(part, **changes)

    assert raised.value.code == code
    assert raised.value.field == field


def test_each_location_is_one_search() -> None:
    # Varias ubicaciones se expanden: 1 + 2 = 3 búsquedas.
    second = replace(SEARCH, roles=("rol c",), locations=("lugar a", "lugar b"))

    criteria = replace(CRITERIA, searches=(SEARCH, second))

    assert criteria.planned_searches() == 3


def test_search_queries_join_roles_per_location_in_order() -> None:
    first = replace(SEARCH, roles=("rol a", "rol b"), locations=("lugar a", "lugar b"))
    second = Search(
        roles=("rol c",),
        locations=("lugar c",),
        modality=Modality.HYBRID,
        posted_within="r3600",
    )
    criteria = replace(CRITERIA, searches=(first, second))

    queries = criteria.search_queries()

    assert [(query.roles, query.location) for query in queries] == [
        (("rol a", "rol b"), "lugar a"),
        (("rol a", "rol b"), "lugar b"),
        (("rol c",), "lugar c"),
    ]
    assert queries[-1] == SearchQuery(
        roles=("rol c",),
        location="lugar c",
        modality=Modality.HYBRID,
        posted_within="r3600",
    )
    assert len(queries) == criteria.planned_searches()


@pytest.mark.parametrize(
    ("modality", "keywords"),
    [
        (Modality.REMOTE, "rol a OR rol b remote"),
        (Modality.HYBRID, "rol a OR rol b hybrid"),
        (Modality.ONSITE, "rol a OR rol b on-site"),
    ],
)
def test_query_keywords_join_roles_with_or_and_modality(
    modality: Modality, keywords: str
) -> None:
    query = SearchQuery(
        roles=("rol a", "rol b"), location="x", modality=modality, posted_within="r1"
    )

    assert query.keywords == keywords


def test_expanded_searches_cannot_exceed_the_budget() -> None:
    four = replace(SEARCH, locations=("a", "b", "c", "d"))

    _assert_rule(CRITERIA, {"searches": (four,)}, "criteria.budget", "searches")


def test_daily_limit_is_not_compared_with_run_limit() -> None:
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


@pytest.mark.parametrize(
    ("field", "cap"),
    [
        ("max_searches", HARD_MAX_SEARCHES),
        ("max_offers_opened", HARD_MAX_OFFERS_OPENED),
        ("max_offers_opened_per_day", HARD_MAX_OFFERS_OPENED_PER_DAY),
    ],
)
def test_limits_cannot_pass_the_hard_caps(field: str, cap: int) -> None:
    replace(LIMITS, **{field: cap})

    _assert_rule(LIMITS, {field: cap + 1}, "criteria.limit_exceeded", field)


def test_hard_caps_are_3_30_and_60() -> None:
    assert (HARD_MAX_SEARCHES, HARD_MAX_OFFERS_OPENED) == (3, 30)
    assert HARD_MAX_OFFERS_OPENED_PER_DAY == 60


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
    [({"minimum": -1}, "minimum"), ({"desired": -1}, "desired")],
)
def test_salary_cannot_be_negative(changes: dict, field: str) -> None:
    _assert_rule(SALARY, changes, "criteria.invalid", field)


def test_salary_minimum_cannot_pass_the_desired() -> None:
    _assert_rule(SALARY, {"minimum": 50000}, "criteria.order", "minimum")


def test_salary_accepts_equal_minimum_and_desired() -> None:
    SalaryPreference(minimum=0, desired=0)


def test_company_size_range_must_be_ordered() -> None:
    with pytest.raises(DomainError) as raised:
        CompanySizeRange(minimum=50, maximum=10)

    assert (raised.value.code, raised.value.field) == ("criteria.order", "minimum")


def test_rubric_weight_cannot_be_negative() -> None:
    _assert_rule(
        RUBRIC,
        {"stack_fit": -5, "seniority": 50},
        "criteria.invalid",
        "stack_fit",
    )


@pytest.mark.parametrize("stack_fit", [29, 31])
def test_rubric_must_sum_100(stack_fit: int) -> None:
    _assert_rule(RUBRIC, {"stack_fit": stack_fit}, "criteria.total", None)


def test_rubric_aspects_match_rubric_fields() -> None:
    names = [field.name for field in fields(Rubric)]

    assert [aspect.value for aspect in RubricAspect] == names
    assert names == [
        "stack_fit",
        "seniority",
        "modality_and_location",
        "salary",
        "company_trust",
        "company_size",
    ]
    for aspect in RubricAspect:
        assert RUBRIC.weight(aspect) == getattr(RUBRIC, aspect.value)


def test_criteria_are_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        CRITERIA.searches = ()  # type: ignore[misc]


def test_closed_vocabularies() -> None:
    assert {modality.value for modality in Modality} == {"remote", "hybrid", "onsite"}
    assert [level.value for level in Seniority] == ["junior", "mid", "senior"]
