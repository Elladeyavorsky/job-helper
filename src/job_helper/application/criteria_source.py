"""Puerto de carga de los criterios."""

from typing import Protocol

from job_helper.domain import Criteria


class CriteriaSource(Protocol):
    """Origen de los criterios de la persona."""

    def load_criteria(self) -> Criteria:
        """Carga los criterios o lanza `DomainError`."""
        ...
