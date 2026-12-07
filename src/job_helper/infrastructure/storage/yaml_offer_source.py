"""Ofertas leídas de un fichero YAML."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from job_helper.application import OfferSource
from job_helper.domain import DomainError, Offer, fail
from job_helper.infrastructure.storage.offer_schema import OFFERS_SCHEMA, OfferSchema
from job_helper.infrastructure.storage.yaml_keys import field_path, repeated_key

# Tipos de error de Pydantic con razón propia; los demás son `invalid`.
# `invalid_key` es una clave que no es texto, así que también sobra.
_REASONS = {
    "missing": "missing",
    "extra_forbidden": "unexpected",
    "invalid_key": "unexpected",
}


class YamlOfferSource(OfferSource):
    """Carga las ofertas de un YAML con la estructura de la plantilla."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load_offers(self) -> tuple[Offer, ...]:
        text = self._read()
        schemas = self._validate(self._parse(text))
        self._check_repeated_keys(text)
        return tuple(
            self._to_offer(index, schema) for index, schema in enumerate(schemas)
        )

    def _read(self) -> str:
        source = str(self._path)
        try:
            return self._path.read_text(encoding="utf-8")
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError) as error:
            fail("offer", "not_found", source=source, cause=error)
        except UnicodeDecodeError as error:
            fail("offer", "malformed", source=source, cause=error)

    def _parse(self, text: str) -> list[Any]:
        source = str(self._path)
        # Al construir los valores, PyYAML también lanza excepciones que no son
        # YAMLError (KeyError, ValueError, RecursionError...).
        try:
            content = yaml.safe_load(text)
        except Exception as error:  # noqa: BLE001 - se traduce, no se silencia
            fail("offer", "malformed", source=source, cause=error)
        if not isinstance(content, list):
            fail("offer", "malformed", source=source)
        return content

    def _validate(self, content: list[Any]) -> list[OfferSchema]:
        try:
            return OFFERS_SCHEMA.validate_python(content)
        except ValidationError as error:
            first = error.errors()[0]
            location = first["loc"]
            if first["type"] == "invalid_key":
                location = (*location[:-1], str(location[-1]))
            fail(
                "offer",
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
            fail("offer", "malformed", source=source, cause=error)
        if location is not None:
            fail("offer", "unexpected", field=field_path(location), source=source)

    def _to_offer(self, index: int, schema: OfferSchema) -> Offer:
        """Crea la oferta y sitúa en el fichero la regla que falle."""
        languages = tuple(schema.required_languages or ())
        try:
            return Offer(**dict(schema) | {"required_languages": languages})
        except DomainError as error:
            raise error.located(source=str(self._path), prefix=f"[{index}]")
