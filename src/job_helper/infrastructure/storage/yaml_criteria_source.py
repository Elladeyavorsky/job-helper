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

# Tipos de error de Pydantic con razón propia; los demás son `invalid`.
# `invalid_key` es una clave que no es texto, así que también sobra.
_REASONS = {
    "missing": "missing",
    "extra_forbidden": "unexpected",
    "invalid_key": "unexpected",
}
_MERGE_TAG = "tag:yaml.org,2002:merge"

# Nodo por recorrer: el nodo, su posición y si su clave repite otra del mismo mapa.
type _Entry = tuple[yaml.Node, tuple[int | str, ...], bool]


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
                field=_field_path(location),
                source=str(self._path),
                cause=error,
            )

    def _check_repeated_keys(self, text: str) -> None:
        """Rechaza una clave repetida, que `safe_load` resuelve con el último valor."""
        source = str(self._path)
        try:
            location = _repeated_key(yaml.compose(text, Loader=yaml.SafeLoader))
        except Exception as error:  # noqa: BLE001 - se traduce, no se silencia
            fail("criteria", "malformed", source=source, cause=error)
        if location is not None:
            fail("criteria", "unexpected", field=_field_path(location), source=source)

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


def _repeated_key(root: yaml.Node) -> tuple[int | str, ...] | None:
    """Posición de la primera clave, en el orden del fichero, que repite otra."""
    pending: list[_Entry] = [(root, (), False)]
    visited: set[int] = set()
    while pending:
        node, location, repeated = pending.pop()
        if repeated:
            return location
        # Un alias es el mismo nodo que su ancla: se recorre una sola vez.
        if id(node) not in visited:
            visited.add(id(node))
            pending.extend(reversed(_children(node, location)))
    return None


def _children(node: yaml.Node, location: tuple[int | str, ...]) -> list[_Entry]:
    """Hijos de un nodo, en el orden del fichero."""
    if isinstance(node, yaml.SequenceNode):
        return [
            (item, (*location, index), False) for index, item in enumerate(node.value)
        ]
    if not isinstance(node, yaml.MappingNode):
        return []
    children: list[_Entry] = []
    keys: set[tuple[str, str]] = set()
    for key, value in node.value:
        if key.tag == _MERGE_TAG:
            # Lo fusionado pasa a este mapa: sus mapas se sitúan en la misma posición.
            merged = value.value if isinstance(value, yaml.SequenceNode) else [value]
            children.extend((item, location, False) for item in merged)
        elif isinstance(key, yaml.ScalarNode):
            identity = (key.tag, key.value)
            children.append((value, (*location, key.value), identity in keys))
            keys.add(identity)
    return children


def _values(section: BaseModel) -> dict[str, Any]:
    """Campos de una sección del esquema, con las listas como tuplas."""
    return {
        name: tuple(value) if isinstance(value, list) else value
        for name, value in section
    }


def _field_path(location: tuple[int | str, ...]) -> str:
    """Convierte la posición de Pydantic en una ruta como `searches[0].modality`."""
    path = ""
    for part in location:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path += f".{part}" if path else part
    return path
