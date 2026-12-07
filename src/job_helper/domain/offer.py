"""Oferta de empleo."""

from dataclasses import dataclass

from job_helper.domain.errors import fail
from job_helper.domain.modality import Modality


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
