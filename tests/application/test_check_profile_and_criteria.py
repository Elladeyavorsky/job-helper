"""Caso de uso CheckProfileAndCriteria con fuentes en memoria."""

from dataclasses import asdict

import pytest
from support import CRITERIA, PROFILE

from job_helper.application import (
    CheckProfileAndCriteria,
    CriteriaSource,
    DomainError,
    ProfileAndCriteriaCheck,
    ProfileSource,
)
from job_helper.domain import Criteria, Profile, domain_error


class FakeProfileSource(ProfileSource):
    def __init__(self, calls: list[str], error: DomainError | None = None) -> None:
        self._calls = calls
        self._error = error

    def load_profile(self) -> Profile:
        self._calls.append("profile")
        if self._error:
            raise self._error
        return PROFILE


class FakeCriteriaSource(CriteriaSource):
    def __init__(self, calls: list[str], error: DomainError | None = None) -> None:
        self._calls = calls
        self._error = error

    def load_criteria(self) -> Criteria:
        self._calls.append("criteria")
        if self._error:
            raise self._error
        return CRITERIA


def test_returns_summary_after_loading_profile_then_criteria() -> None:
    calls: list[str] = []
    use_case = CheckProfileAndCriteria(
        profiles=FakeProfileSource(calls), criteria=FakeCriteriaSource(calls)
    )

    result = use_case.execute()

    assert isinstance(result, ProfileAndCriteriaCheck)
    assert asdict(result) == {
        "planned_searches": 1,
        "max_searches": 3,
        "dominated_terms": 2,
        "learning_terms": 1,
    }
    assert calls == ["profile", "criteria"]


def test_profile_error_propagates_and_criteria_are_not_loaded() -> None:
    calls: list[str] = []
    error = domain_error("profile", "not_found", source="perfil")
    use_case = CheckProfileAndCriteria(
        profiles=FakeProfileSource(calls, error), criteria=FakeCriteriaSource(calls)
    )

    with pytest.raises(DomainError) as raised:
        use_case.execute()

    assert raised.value is error
    assert calls == ["profile"]


def test_criteria_error_propagates() -> None:
    calls: list[str] = []
    error = domain_error("criteria", "missing", source="criterios", field="limits")
    use_case = CheckProfileAndCriteria(
        profiles=FakeProfileSource(calls), criteria=FakeCriteriaSource(calls, error)
    )

    with pytest.raises(DomainError) as raised:
        use_case.execute()

    assert raised.value is error
    assert calls == ["profile", "criteria"]
