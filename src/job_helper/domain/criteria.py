"""Criterios de búsqueda, descarte y puntuación de ofertas."""

from dataclasses import asdict, dataclass
from enum import StrEnum

from job_helper.domain.company import CompanySizeRange, CompanyTrustSignal
from job_helper.domain.errors import fail
from job_helper.domain.modality import Modality
from job_helper.domain.seniority import Seniority

# Topes duros: ningún criterio puede pasar de ellos.
HARD_MAX_SEARCHES = 3
HARD_MAX_OFFERS_OPENED = 30
HARD_MAX_OFFERS_OPENED_PER_DAY = 60

# Texto de la modalidad que se añade a la consulta de una búsqueda.
_MODALITY_QUERY_WORDS = {
    Modality.REMOTE: "remote",
    Modality.HYBRID: "hybrid",
    Modality.ONSITE: "on-site",
}


@dataclass(frozen=True, kw_only=True)
class Search:
    """Búsqueda de unos roles en unos lugares; cada lugar es una búsqueda en LinkedIn."""

    roles: tuple[str, ...]
    locations: tuple[str, ...]
    modality: Modality
    posted_within: str
    max_offers_opened: int | None = None

    def __post_init__(self) -> None:
        if not self.roles:
            fail("criteria", "invalid", field="roles")
        if not self.locations:
            fail("criteria", "invalid", field="locations")
        if self.max_offers_opened is not None:
            if self.max_offers_opened < 1:
                fail("criteria", "invalid", field="max_offers_opened")
            if self.max_offers_opened > HARD_MAX_OFFERS_OPENED:
                fail("criteria", "limit_exceeded", field="max_offers_opened")


@dataclass(frozen=True, kw_only=True)
class SearchQuery:
    """Una búsqueda en LinkedIn: todos los roles de una búsqueda en uno de sus lugares."""

    roles: tuple[str, ...]
    location: str
    modality: Modality
    posted_within: str
    max_offers_opened: int | None = None

    @property
    def keywords(self) -> str:
        """Texto que se escribe en el buscador: los roles unidos con OR y la modalidad."""
        return f"{' OR '.join(self.roles)} {_MODALITY_QUERY_WORDS[self.modality]}"


@dataclass(frozen=True, kw_only=True)
class Limits:
    """Topes de cada ejecución y tope diario de ofertas abiertas."""

    max_searches: int
    max_offers_opened: int
    max_offers_opened_per_day: int
    fit_threshold: int
    hybrid_stack_threshold: int | None = None

    def __post_init__(self) -> None:
        caps = {
            "max_searches": HARD_MAX_SEARCHES,
            "max_offers_opened": HARD_MAX_OFFERS_OPENED,
            "max_offers_opened_per_day": HARD_MAX_OFFERS_OPENED_PER_DAY,
        }
        for name, cap in caps.items():
            value = getattr(self, name)
            if value < 1:
                fail("criteria", "invalid", field=name)
            if value > cap:
                fail("criteria", "limit_exceeded", field=name)
        if not 0 <= self.fit_threshold <= 100:
            fail("criteria", "invalid", field="fit_threshold")
        if self.hybrid_stack_threshold is not None and not (
            0 <= self.hybrid_stack_threshold <= 100
        ):
            fail("criteria", "invalid", field="hybrid_stack_threshold")


@dataclass(frozen=True, kw_only=True)
class SalaryPreference:
    """Salario en euros brutos al año: el mínimo aceptable y el deseado."""

    minimum: float
    desired: float

    def __post_init__(self) -> None:
        if self.minimum < 0:
            fail("criteria", "invalid", field="minimum")
        if self.desired < 0:
            fail("criteria", "invalid", field="desired")
        if self.minimum > self.desired:
            fail("criteria", "order", field="minimum")


@dataclass(frozen=True, kw_only=True)
class Preferences:
    """Preferencias con las que se puntúa una oferta."""

    locations: tuple[str, ...]
    desired_seniority: Seniority
    salary: SalaryPreference
    company_size: tuple[CompanySizeRange, ...]
    company_trust_signals: tuple[CompanyTrustSignal, ...]
    remote_locations: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class Exclusions:
    """Filtros que descartan una oferta."""

    seniority: tuple[str, ...]
    modalities: tuple[Modality, ...]
    outside_preferred_locations: bool
    salary_below_minimum: bool
    title_words: tuple[str, ...]
    description_words: tuple[str, ...]
    technologies: tuple[str, ...]
    companies: tuple[str, ...]
    sectors: tuple[str, ...]
    contract_types: tuple[str, ...]
    require_known_modality: bool = False


class RubricAspect(StrEnum):
    """Aspectos que se puntúan, en el orden de la rúbrica; sus claves son estables."""

    STACK_FIT = "stack_fit"
    SENIORITY = "seniority"
    MODALITY_AND_LOCATION = "modality_and_location"
    SALARY = "salary"
    COMPANY_TRUST = "company_trust"
    COMPANY_SIZE = "company_size"


@dataclass(frozen=True, kw_only=True)
class Rubric:
    """Peso de cada aspecto en la puntuación, sobre 100."""

    stack_fit: int
    seniority: int
    modality_and_location: int
    salary: int
    company_trust: int
    company_size: int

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
    """Reglas para los datos que la oferta no publica."""

    missing_salary_does_not_penalize: bool


@dataclass(frozen=True, kw_only=True)
class Criteria:
    """Todos los criterios de la persona."""

    searches: tuple[Search, ...]
    limits: Limits
    preferences: Preferences
    exclusions: Exclusions
    accepted_languages: tuple[str, ...]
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
        """Cada lugar de una búsqueda cuenta como una búsqueda en LinkedIn."""
        return sum(len(search.locations) for search in self.searches)

    def search_queries(self) -> tuple[SearchQuery, ...]:
        """Las búsquedas en orden: todos los roles de una búsqueda en cada lugar."""
        return tuple(
            SearchQuery(
                roles=search.roles,
                location=location,
                modality=search.modality,
                posted_within=search.posted_within,
                max_offers_opened=search.max_offers_opened,
            )
            for search in self.searches
            for location in search.locations
        )
