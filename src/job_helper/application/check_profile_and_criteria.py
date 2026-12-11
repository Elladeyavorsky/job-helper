"""Caso de uso: comprobar que el perfil y los criterios se pueden cargar."""

from dataclasses import dataclass

from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.profile_source import ProfileSource
from job_helper.domain import profile_terms


@dataclass(frozen=True, kw_only=True)
class ProfileAndCriteriaCheck:
    """Resumen de la comprobación, sin texto del perfil ni de los criterios."""

    planned_searches: int
    max_searches: int
    dominated_terms: int
    learning_terms: int


class CheckProfileAndCriteria:
    """Carga el perfil y después los criterios; los errores de dominio suben."""

    def __init__(self, *, profiles: ProfileSource, criteria: CriteriaSource) -> None:
        self._profiles = profiles
        self._criteria = criteria

    def execute(self) -> ProfileAndCriteriaCheck:
        terms = profile_terms(self._profiles.load_profile())
        criteria = self._criteria.load_criteria()
        return ProfileAndCriteriaCheck(
            planned_searches=criteria.planned_searches(),
            max_searches=criteria.limits.max_searches,
            dominated_terms=len(terms.dominated),
            learning_terms=len(terms.learning),
        )
