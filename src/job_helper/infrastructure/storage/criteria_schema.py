"""Forma de `criteria.yaml`: sus claves y el tipo de cada valor."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from job_helper.domain import CompanyTrustSignal, Modality, Seniority

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
PostedWithin = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^r[1-9][0-9]*$")
]
# En modo estricto un enum exige una instancia, y YAML entrega texto.
ModalityName = Annotated[Modality, Field(strict=False)]


# Configuración común de los esquemas de los ficheros de la persona.
SCHEMA_CONFIG = ConfigDict(
    extra="forbid",
    strict=True,
    hide_input_in_errors=True,
    allow_inf_nan=False,
)


class _Section(BaseModel):
    model_config = SCHEMA_CONFIG


class SearchSchema(_Section):
    roles: list[Text]
    locations: list[Text]
    modality: ModalityName
    posted_within: PostedWithin
    max_offers_opened: int | None = None


class LimitsSchema(_Section):
    max_searches: int
    max_offers_opened: int
    max_offers_opened_per_day: int
    fit_threshold: int
    hybrid_stack_threshold: int | None = None


class SalaryPreferenceSchema(_Section):
    minimum: float
    desired: float


class CompanySizeRangeSchema(_Section):
    minimum: int
    maximum: int


CompanyTrustName = Annotated[CompanyTrustSignal, Field(strict=False)]
SeniorityName = Annotated[Seniority, Field(strict=False)]


class PreferencesSchema(_Section):
    locations: list[Text]
    remote_locations: list[Text] = Field(default_factory=list)
    desired_seniority: SeniorityName
    salary: SalaryPreferenceSchema
    company_size: list[CompanySizeRangeSchema]
    company_trust_signals: list[CompanyTrustName]


class ExclusionsSchema(_Section):
    seniority: list[Text]
    modalities: list[ModalityName]
    require_known_modality: bool = False
    outside_preferred_locations: bool
    salary_below_minimum: bool
    title_words: list[Text]
    description_words: list[Text]
    technologies: list[Text]
    companies: list[Text]
    sectors: list[Text]
    contract_types: list[Text]


class RubricSchema(_Section):
    stack_fit: int
    seniority: int
    modality_and_location: int
    salary: int
    company_trust: int
    company_size: int


class ScoringRulesSchema(_Section):
    missing_salary_does_not_penalize: bool


class CriteriaSchema(_Section):
    searches: list[SearchSchema]
    limits: LimitsSchema
    preferences: PreferencesSchema
    exclusions: ExclusionsSchema
    accepted_languages: list[Text]
    rubric: RubricSchema
    rules: ScoringRulesSchema
