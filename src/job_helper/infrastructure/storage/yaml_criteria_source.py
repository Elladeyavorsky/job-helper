"""Criterios leídos de un fichero YAML."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from job_helper.application import CriteriaSource
from job_helper.domain import (
    CompanySizeRange,
    Criteria,
    DomainError,
    Exclusions,
    Limits,
    Preferences,
    Rubric,
    SalaryPreference,
    ScoringRules,
    Search,
    fail,
)
from job_helper.infrastructure.storage.criteria_schema import CriteriaSchema
from job_helper.infrastructure.storage.yaml_document import load_yaml

_OUTDATED_FIELDS = (
    "preferences.levels",
    "preferences.modalities",
    "preferences.hybrid_locations",
    "preferences.salary.desired",
    "preferences.company_types",
    "preferences.prefers_own_product",
    "preferences.sectors",
    "preferences.contract_preferred",
    "preferences.contract_accepted",
    "exclusions.hybrid_outside_preferred_locations",
    "model_guidance",
    "rubric.role_fit",
    "rubric.company_and_sector",
    "rules.missing_data_does_not_penalize",
)


class YamlCriteriaSource(CriteriaSource):
    """Carga los criterios de un YAML con la estructura de la plantilla."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load_criteria(self) -> Criteria:
        schema = load_yaml(self._path, "criteria", dict, self._validate)
        return self._to_criteria(schema)

    def _validate(self, document: dict[Any, Any]) -> CriteriaSchema:
        for field in _OUTDATED_FIELDS:
            mapping = document
            *parents, key = field.split(".")
            for part in parents:
                value = mapping.get(part)
                mapping = value if isinstance(value, dict) else {}
            if key in mapping and (
                field != "preferences.salary.desired" or isinstance(mapping[key], list)
            ):
                fail("criteria", "outdated", field=field, source=str(self._path))
        return CriteriaSchema.model_validate(document)

    def _to_criteria(self, schema: CriteriaSchema) -> Criteria:
        preferences = schema.preferences
        salary = self._build(
            SalaryPreference,
            "preferences.salary",
            **_values(preferences.salary),
        )
        company_size = tuple(
            self._build(
                CompanySizeRange, f"preferences.company_size[{index}]", **_values(size)
            )
            for index, size in enumerate(preferences.company_size)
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
                **_values(preferences)
                | {"salary": salary, "company_size": company_size},
            ),
            exclusions=self._build(
                Exclusions, "exclusions", **_values(schema.exclusions)
            ),
            accepted_languages=tuple(schema.accepted_languages),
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
