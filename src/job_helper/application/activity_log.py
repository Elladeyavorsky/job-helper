"""Puerto del registro de la actividad en LinkedIn."""

from typing import Protocol

from job_helper.domain import ActivityEntry


class ActivityLog(Protocol):
    """Donde se anotan los eventos de las lecturas de LinkedIn."""

    def load_entries(self) -> tuple[ActivityEntry, ...]:
        """Los eventos anotados, en el orden del registro.

        Lanza `DomainError` con `activity.malformed` si no se puede leer.
        """
        ...

    def append_entry(self, entry: ActivityEntry) -> None:
        """Escribe el evento en ese momento, al final del registro."""
        ...
