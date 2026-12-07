"""Criterios leídos de un fichero YAML."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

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
    fail,
)
from job_helper.infrastructure.storage.criteria_schema import CriteriaSchema
from job_helper.infrastructure.storage.yaml_keys import field_path, repeated_key

# Tipos de error de Pydantic con razón propia; los demás son `invalid`.
# `invalid_key` es una clave que no es texto, así que también sobra.
_REASONS = {
    "missing": "missing",
    "extra_forbidden": "unexpected",
    "invalid_key": "unexpected",
}


class YamlCriteriaSource(CriteriaSource):
    """Carga los criterios de un YAML con la estructura de la plantilla."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load_criteria(self) -> Criteria:
        text = self._read()
        schema = self._validate(self._parse(text))
        self._check_repeated_keys(text)
        return self._to_criteria(schema)

    def _read(self) -> str:
        source = str(self._path)
        try:
            return self._path.read_text(encoding="utf-8")
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError) as error:
            fail("criteria", "not_found", source=source, cause=error)
        except UnicodeDecodeError as error:
            fail("criteria", "malformed", source=source, cause=error)

    def _parse(self, text: str) -> dict[Any, Any]:
        source = str(self._path)
        # Al construir los valores, PyYAML también lanza excepciones que no son
        # YAMLError (KeyError, ValueError, RecursionError...).
        try:
            content = yaml.safe_load(text)
        except Exception as error:  # noqa: BLE001 - se traduce, no se silencia
            fail("criteria", "malformed", source=source, cause=error)
        if not isinstance(content, dict):
            fail("criteria", "malformed", source=source)
        return content

    def _validate(self, content: dict[Any, Any]) -> CriteriaSchema:
        try:
            return CriteriaSchema.model_validate(content)
        except ValidationError as error:
            first = error.errors()[0]
            location = first["loc"]
            if first["type"] == "invalid_key":
                location = (*location[:-1], str(location[-1]))
            fail(
                "criteria",
                _REASONS.get(first["type"], "invalid"),
                field=field_path(location),
                source=str(self._path),
                cause=error,
            )

    def _check_repeated_keys(self, text: str) -> None:
        """Rechaza una clave repetida, que `safe_load` resuelve con el último valor."""
        source = str(self._path)
        try:
            location = repeated_key(yaml.compose(text, Loader=yaml.SafeLoader))
        except Exception as error:  # noqa: BLE001 - se traduce, no se silencia
            fail("criteria", "malformed", source=source, cause=error)
        if location is not None:
            fail("criteria", "unexpected", field=field_path(location), source=source)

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
