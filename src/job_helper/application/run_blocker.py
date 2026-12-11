"""Puerto del bloqueo que deja una señal de riesgo de LinkedIn."""

from datetime import datetime
from typing import Protocol

from job_helper.domain import RiskSignal


class RunBlocker(Protocol):
    """Bloqueo persistente: mientras exista, ninguna ejecución abre LinkedIn.

    Solo la persona lo quita, a mano.
    """

    def is_blocked(self) -> bool:
        """Si hay un bloqueo de una ejecución anterior."""
        ...

    def block(self, *, signal: RiskSignal, at: datetime, url: str) -> None:
        """Deja el bloqueo con la señal, el momento y la URL sin parámetros."""
        ...
