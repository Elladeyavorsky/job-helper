"""Oferta de empleo."""

from dataclasses import dataclass

from job_helper.domain.company import CompanyTrustSignal
from job_helper.domain.errors import fail
from job_helper.domain.modality import Modality
from job_helper.domain.text_match import same_text


@dataclass(frozen=True, kw_only=True)
class OfferIdentity:
    """Datos básicos con los que se reconoce una oferta."""

    offer_id: str
    url: str
    title: str
    company: str
    location: str | None


def same_identity(a: OfferIdentity, b: OfferIdentity) -> bool:
    """Mismo identificador o dirección, o mismo título, empresa y ubicación."""
    if same_text(a.offer_id, b.offer_id) or same_text(a.url, b.url):
        return True
    # Sin ubicación no se puede saber si es el mismo puesto.
    if a.location is None or b.location is None:
        return False
    return (
        same_text(a.title, b.title)
        and same_text(a.company, b.company)
        and same_text(a.location, b.location)
    )


@dataclass(frozen=True, kw_only=True)
class Offer:
    """Oferta publicada; lo que puede no publicar es opcional."""

    offer_id: str
    url: str
    title: str
    company: str
    description: str
    location: str | None = None
    modality: Modality | None = None
    seniority: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    contract_type: str | None = None
    sector: str | None = None
    required_languages: tuple[str, ...] = ()
    company_trust_signals: tuple[CompanyTrustSignal, ...] = ()
    # Empleados de la empresa: desde y hasta, iguales si se publica un solo número.
    company_size: tuple[int, int] | None = None

    @property
    def identity(self) -> OfferIdentity:
        """Datos básicos de la oferta."""
        return OfferIdentity(
            offer_id=self.offer_id,
            url=self.url,
            title=self.title,
            company=self.company,
            location=self.location,
        )

    def __post_init__(self) -> None:
        for name in ("offer_id", "url", "title", "company"):
            if not getattr(self, name).strip():
                fail("offer", "invalid", field=name)
        if self.salary_min is not None and self.salary_min < 0:
            fail("offer", "invalid", field="salary_min")
        if self.salary_max is not None and self.salary_max < 0:
            fail("offer", "invalid", field="salary_max")
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            fail("offer", "order", field="salary_min")
        if self.company_size is not None:
            low, high = self.company_size
            if low < 0 or low > high:
                fail("offer", "invalid", field="company_size")
