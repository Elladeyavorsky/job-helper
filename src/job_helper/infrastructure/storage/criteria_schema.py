"""Forma de `criteria.yaml`: sus claves y el tipo de cada valor."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from job_helper.domain import Modality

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


class LimitsSchema(_Section):
    max_searches: int
    max_offers_opened: int
    max_offers_opened_per_day: int
    fit_threshold: int


class SalaryPreferenceSchema(_Section):
    minimum: float
    desired: Annotated[list[float], Field(min_length=2, max_length=2)]


class PreferencesSchema(_Section):
    levels: list[Text]
    modalities: list[ModalityName]
    hybrid_locations: list[Text]
    salary: SalaryPreferenceSchema
    company_types: list[Text]
    prefers_own_product: bool
    sectors: list[Text]
    contract_preferred: Text
    contract_accepted: list[Text]


class ExclusionsSchema(_Section):
    seniority: list[Text]
    modalities: list[ModalityName]
    hybrid_outside_preferred_locations: bool
    salary_below_minimum: bool
    title_words: list[Text]
    description_words: list[Text]
    sectors: list[Text]
    contract_types: list[Text]


class ModelGuidanceSchema(_Section):
    penalize: list[Text]


class RubricSchema(_Section):
    role_fit: int
    stack_fit: int
    seniority: int
    modality_and_location: int
    salary: int
    company_and_sector: int


class ScoringRulesSchema(_Section):
    missing_data_does_not_penalize: bool


class CriteriaSchema(_Section):
    searches: list[SearchSchema]
    limits: LimitsSchema
    preferences: PreferencesSchema
    exclusions: ExclusionsSchema
    accepted_languages: list[Text]
    model_guidance: ModelGuidanceSchema
    rubric: RubricSchema
    rules: ScoringRulesSchema
