"""Bloqueo persistente de la lectura de LinkedIn tras una señal de riesgo."""

import json
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from job_helper.application import RunBlocker
from job_helper.domain import RiskSignal


class FileRunBlocker(RunBlocker):
    """Mientras exista la entrada run-block, la lectura queda bloqueada."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def is_blocked(self) -> bool:
        return os.path.lexists(self._path)

    def block(self, *, signal: RiskSignal, at: datetime, url: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        clean_url = urlsplit(url)._replace(query="", fragment="").geturl()
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
        with os.fdopen(
            os.open(self._path, flags, 0o600), "w", encoding="utf-8"
        ) as file:
            os.fchmod(file.fileno(), 0o600)
            json.dump(
                {
                    "signal": signal.value,
                    "blocked_at": at.isoformat(),
                    "url": clean_url,
                },
                file,
            )
            file.write("\n")
