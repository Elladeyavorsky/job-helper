"""El bloqueo persiste y protege el fichero de los enlaces simbólicos."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from job_helper.domain import RiskSignal
from job_helper.infrastructure.storage import FileRunBlocker

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def test_block_is_private_and_contains_only_signal_date_and_url(tmp_path: Path) -> None:
    path = tmp_path / "data" / "run-block"
    blocker = FileRunBlocker(path)
    assert not blocker.is_blocked()

    blocker.block(
        signal=RiskSignal.CAPTCHA,
        at=NOW,
        url="https://www.linkedin.com/checkpoint?secret=1#fragmento",
    )

    assert FileRunBlocker(path).is_blocked()
    assert path.stat().st_mode & 0o777 == 0o600
    assert json.loads(path.read_text()) == {
        "signal": "captcha",
        "blocked_at": NOW.isoformat(),
        "url": "https://www.linkedin.com/checkpoint",
    }
    path.unlink()
    assert not blocker.is_blocked()


@pytest.mark.parametrize("exists", [False, True])
def test_does_not_follow_symlink(tmp_path: Path, exists: bool) -> None:
    target = tmp_path / "target"
    if exists:
        target.write_text("original")
    path = tmp_path / "run-block"
    path.symlink_to(target)
    blocker = FileRunBlocker(path)

    assert blocker.is_blocked()
    with pytest.raises(OSError):
        blocker.block(signal=RiskSignal.CHECKPOINT, at=NOW, url="")

    assert path.is_symlink()
    assert target.exists() == exists
    if exists:
        assert target.read_text() == "original"
