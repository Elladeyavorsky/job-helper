"""Registro de la actividad en LinkedIn en un fichero de texto."""

import os
import re
from datetime import datetime
from pathlib import Path

from job_helper.application import ActivityLog
from job_helper.domain import (
    ActivityEntry,
    ActivityEvent,
    DomainError,
    StopReason,
    fail,
)

_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"

# Fecha y hora, evento y, si lo lleva, la URL o el motivo, con un espacio entre ellos.
_LINE = re.compile(
    r"([0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}) (\S+)(?: (\S+))?"
)


class TextActivityLog(ActivityLog):
    """Un evento por línea; el fichero no se crea hasta la primera escritura."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load_entries(self) -> tuple[ActivityEntry, ...]:
        source = str(self._path)
        try:
            text = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ()
        except UnicodeDecodeError as error:
            fail("activity", "malformed", source=source, cause=error)
        # No `splitlines`, que corta también en otros caracteres además de `\n`.
        lines = text.split("\n")
        if lines[-1] == "":
            lines.pop()
        entries = []
        for number, line in enumerate(lines, start=1):
            try:
                entries.append(_to_entry(line))
            # `DomainError` es una URL o un motivo que sobra o falta.
            except (ValueError, DomainError) as error:
                fail(
                    "activity",
                    "malformed",
                    field=str(number),
                    source=source,
                    cause=error,
                )
        return tuple(entries)

    def append_entry(self, entry: ActivityEntry) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # Sin este salto, el evento se pegaría a una última línea sin terminar.
        separator = "\n" if self._lacks_final_newline() else ""
        with self._path.open("a", encoding="utf-8", newline="\n") as log:
            log.write(f"{separator}{_to_line(entry)}\n")

    def _lacks_final_newline(self) -> bool:
        """Si el registro tiene contenido y no termina en salto de línea."""
        try:
            with self._path.open("rb") as log:
                if log.seek(0, os.SEEK_END) == 0:
                    return False
                log.seek(-1, os.SEEK_END)
                return log.read(1) != b"\n"
        except FileNotFoundError:
            return False


def _to_entry(line: str) -> ActivityEntry:
    """Convierte una línea del registro; falla si no tiene la forma esperada."""
    match = _LINE.fullmatch(line)
    if match is None:
        raise ValueError("la línea no tiene la forma esperada")
    timestamp, name, detail = match.groups()
    event = ActivityEvent(name)
    is_stop = event is ActivityEvent.STOP
    return ActivityEntry(
        at=datetime.strptime(timestamp, _TIMESTAMP_FORMAT),
        event=event,
        url=None if is_stop else detail,
        reason=StopReason(detail) if is_stop and detail is not None else None,
    )


def _to_line(entry: ActivityEntry) -> str:
    """La línea de un evento, sin el salto de línea."""
    parts = (
        entry.at.strftime(_TIMESTAMP_FORMAT),
        entry.event.value,
        entry.url,
        None if entry.reason is None else entry.reason.value,
    )
    return " ".join(part for part in parts if part is not None)
