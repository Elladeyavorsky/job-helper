"""Forma de la respuesta del modelo: una nota y un motivo por aspecto."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# Sin ocultar la entrada, el texto del error copiaría la respuesta del modelo.
_SCHEMA_CONFIG = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class AspectAnswer(BaseModel):
    model_config = _SCHEMA_CONFIG

    score: Annotated[int, Field(ge=0, le=100)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ScoringAnswer(BaseModel):
    """Un campo por cada valor de `RubricAspect`."""

    model_config = _SCHEMA_CONFIG

    role_fit: AspectAnswer
    stack_fit: AspectAnswer
    seniority: AspectAnswer
    modality_and_location: AspectAnswer
    salary: AspectAnswer
    company_and_sector: AspectAnswer
