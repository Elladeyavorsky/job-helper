"""Carga validada de un fichero YAML."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from job_helper.domain import fail
from job_helper.infrastructure.storage.yaml_keys import field_path, repeated_key

# Tipos de error de Pydantic con razón propia; los demás son `invalid`.
# `invalid_key` es una clave que no es texto, así que también sobra.
_REASONS = {
    "missing": "missing",
    "extra_forbidden": "unexpected",
    "invalid_key": "unexpected",
}


def load_yaml[Schema](
    path: Path, label: str, root_type: type, validate: Callable[[Any], Schema]
) -> Schema:
    """Lee el YAML, lo valida con el esquema y rechaza las claves repetidas.

    `label` es la etiqueta de los errores de dominio y `root_type`, el tipo que
    debe tener la raíz del documento.
    """
    source = str(path)
    try:
        text = path.read_text(encoding="utf-8")
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError) as error:
        fail(label, "not_found", source=source, cause=error)
    except UnicodeDecodeError as error:
        fail(label, "malformed", source=source, cause=error)

    # Al construir los valores, PyYAML también lanza excepciones que no son
    # YAMLError (KeyError, ValueError, RecursionError...).
    try:
        content = yaml.safe_load(text)
    except Exception as error:  # noqa: BLE001 - se traduce, no se silencia
        fail(label, "malformed", source=source, cause=error)
    if not isinstance(content, root_type):
        fail(label, "malformed", source=source)

    try:
        schema = validate(content)
    except ValidationError as error:
        first = error.errors()[0]
        location = first["loc"]
        if first["type"] == "invalid_key":
            location = (*location[:-1], str(location[-1]))
        fail(
            label,
            _REASONS.get(first["type"], "invalid"),
            field=field_path(location),
            source=source,
            cause=error,
        )

    # `safe_load` resuelve una clave repetida con el último valor.
    try:
        repeated = repeated_key(yaml.compose(text, Loader=yaml.SafeLoader))
    except Exception as error:  # noqa: BLE001 - se traduce, no se silencia
        fail(label, "malformed", source=source, cause=error)
    if repeated is not None:
        fail(label, "unexpected", field=field_path(repeated), source=source)

    return schema
