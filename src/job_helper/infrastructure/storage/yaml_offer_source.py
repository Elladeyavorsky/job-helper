"""Ofertas leídas de un fichero YAML."""

from pathlib import Path

from job_helper.application import OfferSource
from job_helper.domain import DomainError, Offer
from job_helper.infrastructure.storage.offer_schema import OFFERS_SCHEMA, OfferSchema
from job_helper.infrastructure.storage.yaml_document import load_yaml


class YamlOfferSource(OfferSource):
    """Carga las ofertas de un YAML con la estructura de la plantilla."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load_offers(self) -> tuple[Offer, ...]:
        schemas = load_yaml(self._path, "offer", list, OFFERS_SCHEMA.validate_python)
        return tuple(
            self._to_offer(index, schema) for index, schema in enumerate(schemas)
        )

    def _to_offer(self, index: int, schema: OfferSchema) -> Offer:
        """Crea la oferta y sitúa en el fichero la regla que falle."""
        languages = tuple(schema.required_languages or ())
        try:
            return Offer(**dict(schema) | {"required_languages": languages})
        except DomainError as error:
            raise error.located(source=str(self._path), prefix=f"[{index}]")
