"""Caso de uso: iniciar sesión en LinkedIn a mano."""

from job_helper.application.linkedin_session import LinkedInSession


class LogInToLinkedIn:
    """Abre el navegador para que la persona inicie sesión y espera a que lo cierre."""

    def __init__(self, *, session: LinkedInSession) -> None:
        self._session = session

    def execute(self) -> None:
        self._session.log_in()
