"""Datos de la empresa de una oferta con los que se mide la confianza y el tamaño."""

from dataclasses import dataclass
from enum import StrEnum

from job_helper.domain.errors import fail


class CompanyTrustSignal(StrEnum):
    """Señales de confianza que se buscan en el detalle, en su orden de detección."""

    VERIFIED_PAGE = "verified_page"
    EMPLOYEE_COUNT = "employee_count"
    COMPANY_AGE = "company_age"
    RECRUITMENT_AGENCY_OR_CONSULTANCY = "recruitment_agency_or_consultancy"
    REPOST = "repost"


@dataclass(frozen=True, kw_only=True)
class CompanySizeRange:
    """Rango de empleados que interesa, con los dos extremos incluidos."""

    minimum: int
    maximum: int

    def __post_init__(self) -> None:
        if self.minimum < 0:
            fail("criteria", "invalid", field="minimum")
        if self.minimum > self.maximum:
            fail("criteria", "order", field="minimum")
