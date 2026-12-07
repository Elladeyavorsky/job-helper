"""Puerto de carga del perfil."""

from typing import Protocol

from job_helper.domain import Profile


class ProfileSource(Protocol):
    """Origen del perfil de la persona."""

    def load_profile(self) -> Profile:
        """Carga el perfil o lanza `DomainError`."""
        ...
