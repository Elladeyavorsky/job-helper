"""Puerto de la sesión de LinkedIn."""

from typing import Protocol


class LinkedInSession(Protocol):
    """Sesión de la persona en LinkedIn, guardada en el perfil del navegador."""

    def log_in(self) -> None:
        """Abre la página de login y vuelve cuando la persona cierra la ventana."""
        ...

    def check(self) -> None:
        """Comprueba la sesión, sin reintentar ni iniciarla.

        Lanza `DomainError` con `linkedin.session` si no hay sesión.
        """
        ...
