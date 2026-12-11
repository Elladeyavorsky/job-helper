"""Forma de `offers.yaml`: las claves de cada oferta y el tipo de cada valor."""

from pydantic import BaseModel, ConfigDict, TypeAdapter

from job_helper.infrastructure.storage.criteria_schema import (
    SCHEMA_CONFIG,
    CompanyTrustName,
    ModalityName,
    Text,
)


class OfferSchema(BaseModel):
    model_config = SCHEMA_CONFIG

    offer_id: Text
    url: Text
    title: Text
    company: Text
    description: str
    location: Text | None = None
    modality: ModalityName | None = None
    seniority: Text | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    contract_type: Text | None = None
    sector: Text | None = None
    required_languages: list[Text] | None = None


# La raíz del fichero es una lista. Sin su propia configuración, el texto del
# error de Pydantic copiaría los valores de las ofertas.
OFFERS_SCHEMA = TypeAdapter(
    list[OfferSchema],
    config=ConfigDict(strict=True, hide_input_in_errors=True),
)


class OfferSnapshotSchema(OfferSchema):
    """Detalle guardado para reevaluar una oferta abierta de LinkedIn."""

    required_languages: tuple[Text, ...] = ()
    company_trust_signals: tuple[CompanyTrustName, ...] = ()
    company_size: tuple[int, int] | None = None
