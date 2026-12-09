"""Criterios de búsqueda, descarte y puntuación de ofertas."""

from dataclasses import asdict, dataclass
from enum import StrEnum

from job_helper.domain.errors import fail
from job_helper.domain.modality import Modality


@dataclass(frozen=True, kw_only=True)
class Search:
    """Búsqueda de unos roles en unos lugares."""

    roles: tuple[str, ...]
    locations: tuple[str, ...]
    modality: Modality
    posted_within: str

    def __post_init__(self) -> None:
        if not self.roles:
            fail("criteria", "invalid", field="roles")
        if not self.locations:
            fail("criteria", "invalid", field="locations")


@dataclass(frozen=True, kw_only=True)
class SearchQuery:
    """Una pareja de rol y lugar de una búsqueda."""

    role: str
    location: str
    modality: Modality
    posted_within: str


@dataclass(frozen=True, kw_only=True)
class Limits:
    """Topes de cada ejecución y tope diario de ofertas abiertas."""

    max_searches: int
    max_offers_opened: int
    max_offers_opened_per_day: int
    fit_threshold: int

    def __post_init__(self) -> None:
        if self.max_searches < 1:
            fail("criteria", "invalid", field="max_searches")
        if self.max_offers_opened < 1:
            fail("criteria", "invalid", field="max_offers_opened")
        if self.max_offers_opened_per_day < 1:
            fail("criteria", "invalid", field="max_offers_opened_per_day")
        if not 0 <= self.fit_threshold <= 100:
            fail("criteria", "invalid", field="fit_threshold")


@dataclass(frozen=True, kw_only=True)
class SalaryPreference:
    """Salario en euros brutos al año; el rango deseado va de menor a mayor."""

    minimum: float
    desired: tuple[float, float]

    def __post_init__(self) -> None:
        if self.minimum < 0:
            fail("criteria", "invalid", field="minimum")
        low, high = self.desired
        if low < 0 or high < 0:
            fail("criteria", "invalid", field="desired")
        if low > high:
            fail("criteria", "order", field="desired")


@dataclass(frozen=True, kw_only=True)
class Preferences:
    """Preferencias con las que se puntúa una oferta."""

    levels: tuple[str, ...]
    modalities: tuple[Modality, ...]
    hybrid_locations: tuple[str, ...]
    salary: SalaryPreference
    company_types: tuple[str, ...]
    prefers_own_product: bool
    sectors: tuple[str, ...]
    contract_preferred: str
    contract_accepted: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class Exclusions:
    """Filtros que descartan una oferta."""

    seniority: tuple[str, ...]
    modalities: tuple[Modality, ...]
    hybrid_outside_preferred_locations: bool
    salary_below_minimum: bool
    title_words: tuple[str, ...]
    description_words: tuple[str, ...]
    sectors: tuple[str, ...]
    contract_types: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class ModelGuidance:
    """Indicaciones en texto para el modelo que puntúa."""

    penalize: tuple[str, ...]


class RubricAspect(StrEnum):
    """Aspectos que se puntúan, en el orden de la rúbrica; sus claves son estables."""

    ROLE_FIT = "role_fit"
    STACK_FIT = "stack_fit"
    SENIORITY = "seniority"
    MODALITY_AND_LOCATION = "modality_and_location"
    SALARY = "salary"
    COMPANY_AND_SECTOR = "company_and_sector"


@dataclass(frozen=True, kw_only=True)
class Rubric:
    """Peso de cada aspecto en la puntuación, sobre 100."""

    role_fit: int
    stack_fit: int
    seniority: int
    modality_and_location: int
    salary: int
    company_and_sector: int

    def __post_init__(self) -> None:
        weights = asdict(self)
        for name, weight in weights.items():
            if weight < 0:
                fail("criteria", "invalid", field=name)
        if sum(weights.values()) != 100:
            fail("criteria", "total")

    def weight(self, aspect: RubricAspect) -> int:
        """Peso de ese aspecto."""
        return getattr(self, aspect.value)


@dataclass(frozen=True, kw_only=True)
class ScoringRules:
    """Reglas generales de la puntuación."""

    missing_data_does_not_penalize: bool


@dataclass(frozen=True, kw_only=True)
class Criteria:
    """Todos los criterios de la persona."""

    searches: tuple[Search, ...]
    limits: Limits
    preferences: Preferences
    exclusions: Exclusions
    accepted_languages: tuple[str, ...]
    model_guidance: ModelGuidance
    rubric: Rubric
    rules: ScoringRules

    def __post_init__(self) -> None:
        if not self.searches:
            fail("criteria", "invalid", field="searches")
        if not self.accepted_languages:
            fail("criteria", "invalid", field="accepted_languages")
        if self.planned_searches() > self.limits.max_searches:
            fail("criteria", "budget", field="searches")

    def planned_searches(self) -> int:
        """Cada pareja de rol y lugar de una búsqueda cuenta como una."""
        return sum(
            len(search.roles) * len(search.locations) for search in self.searches
        )

    def search_queries(self) -> tuple[SearchQuery, ...]:
        """Las búsquedas en orden: cada rol de una búsqueda en cada uno de sus lugares."""
        return tuple(
            SearchQuery(
                role=role,
                location=location,
                modality=search.modality,
                posted_within=search.posted_within,
            )
            for search in self.searches
            for role in search.roles
            for location in search.locations
        )
