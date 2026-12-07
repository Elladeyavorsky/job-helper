"""Criterios leídos de un fichero YAML."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from job_helper.application import CriteriaSource
from job_helper.domain import (
    Criteria,
    DomainError,
    Exclusions,
    Limits,
    ModelGuidance,
    Preferences,
    Rubric,
    SalaryPreference,
    ScoringRules,
    Search,
)
from job_helper.infrastructure.storage.criteria_schema import CriteriaSchema
from job_helper.infrastructure.storage.yaml_document import load_yaml


class YamlCriteriaSource(CriteriaSource):
    """Carga los criterios de un YAML con la estructura de la plantilla."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load_criteria(self) -> Criteria:
        schema = load_yaml(self._path, "criteria", dict, CriteriaSchema.model_validate)
        return self._to_criteria(schema)

    def _to_criteria(self, schema: CriteriaSchema) -> Criteria:
        preferences = schema.preferences
        salary = self._build(
            SalaryPreference,
            "preferences.salary",
            **_values(preferences.salary),
        )
        return self._build(
            Criteria,
            None,
            searches=tuple(
                self._build(Search, f"searches[{index}]", **_values(search))
                for index, search in enumerate(schema.searches)
            ),
            limits=self._build(Limits, "limits", **_values(schema.limits)),
            preferences=self._build(
                Preferences,
                "preferences",
                **_values(preferences) | {"salary": salary},
            ),
            exclusions=self._build(
                Exclusions, "exclusions", **_values(schema.exclusions)
            ),
            accepted_languages=tuple(schema.accepted_languages),
            model_guidance=self._build(
                ModelGuidance, "model_guidance", **_values(schema.model_guidance)
            ),
            rubric=self._build(Rubric, "rubric", **_values(schema.rubric)),
            rules=self._build(ScoringRules, "rules", **_values(schema.rules)),
        )

    def _build[Part](
        self, part: Callable[..., Part], prefix: str | None, /, **values: Any
    ) -> Part:
        """Crea una parte de los criterios y sitúa en el fichero la regla que falle."""
        try:
            return part(**values)
        except DomainError as error:
            raise error.located(source=str(self._path), prefix=prefix)


def _values(section: BaseModel) -> dict[str, Any]:
    """Campos de una sección del esquema, con las listas como tuplas."""
    return {
        name: tuple(value) if isinstance(value, list) else value
        for name, value in section
    }
