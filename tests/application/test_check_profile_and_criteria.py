"""Caso de uso CheckProfileAndCriteria con fuentes en memoria."""

from dataclasses import asdict

import pytest

from job_helper.application import (
    CheckProfileAndCriteria,
    CriteriaSource,
    DomainError,
    ProfileAndCriteriaCheck,
    ProfileSource,
)
from job_helper.domain import (
    Criteria,
    Exclusions,
    Limits,
    Modality,
    ModelGuidance,
    Preferences,
    Profile,
    Rubric,
    SalaryPreference,
    ScoringRules,
    Search,
    domain_error,
)

PROFILE = Profile(
    summary="resumen",
    experience="experiencia",
    education="formación",
    stack_mastered="dominado",
    stack_learning="en aprendizaje",
    languages="idiomas",
    looking_for="busco",
    not_wanted="no quiero",
    ideal_offer_examples="ideales",
    rejected_offer_examples="rechazadas",
)

# Tres búsquedas planificadas (2 roles x 1 lugar + 1 rol x 1 lugar) de un máximo de 5.
CRITERIA = Criteria(
    searches=(
        Search(
            roles=("rol a", "rol b"),
            locations=("lugar a",),
            modality=Modality.REMOTE,
            posted_within="r86400",
        ),
        Search(
            roles=("rol c",),
            locations=("lugar b",),
            modality=Modality.HYBRID,
            posted_within="r86400",
        ),
    ),
    limits=Limits(
        max_searches=5,
        max_offers_opened=30,
        max_offers_opened_per_day=60,
        fit_threshold=70,
    ),
    preferences=Preferences(
        levels=(),
        modalities=(),
        hybrid_locations=(),
        salary=SalaryPreference(minimum=1000, desired=(2000, 3000)),
        company_types=(),
        prefers_own_product=True,
        sectors=(),
        contract_preferred="indefinido",
        contract_accepted=(),
    ),
    exclusions=Exclusions(
        seniority=(),
        modalities=(),
        hybrid_outside_preferred_locations=True,
        salary_below_minimum=True,
        title_words=(),
        description_words=(),
        sectors=(),
        contract_types=(),
    ),
    accepted_languages=("español",),
    model_guidance=ModelGuidance(penalize=()),
    rubric=Rubric(
        role_fit=30,
        stack_fit=20,
        seniority=15,
        modality_and_location=10,
        salary=10,
        company_and_sector=15,
    ),
    rules=ScoringRules(missing_data_does_not_penalize=True),
)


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
    # Solo estos dos números: ningún texto del perfil ni de los criterios.
    assert asdict(result) == {"planned_searches": 3, "max_searches": 5}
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
