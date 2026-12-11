"""Lee el CV base editable que sirve de fuente a las candidaturas."""

from pathlib import Path

from job_helper.domain import fail
from job_helper.domain.application_documents import (
    Curriculum,
    ResumeBlock,
    ResumeBlockKind,
)


class MarkdownCurriculumSource:
    """Lee un encabezado con el nombre y secciones con párrafos y viñetas."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load_curriculum(self) -> Curriculum:
        source = str(self._path)
        try:
            text = self._path.read_text(encoding="utf-8")
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError) as error:
            fail("cv", "not_found", source=source, cause=error)
        except UnicodeDecodeError as error:
            fail("cv", "malformed", source=source, cause=error)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines or not lines[0].startswith("# "):
            fail("cv", "malformed", source=source, field="name")
        first_section = next(
            (index for index, line in enumerate(lines) if line.startswith("## ")), None
        )
        if first_section is None or first_section == len(lines) - 1:
            fail("cv", "malformed", source=source, field="sections")
        return Curriculum(
            name=lines[0][2:],
            header=tuple(lines[1:first_section]),
            blocks=tuple(_block(line) for line in lines[first_section:]),
        )


_PREFIXES: tuple[tuple[str, ResumeBlockKind], ...] = (
    ("## ", "section"),
    ("### ", "heading"),
    ("- ", "bullet"),
)


def _block(line: str) -> ResumeBlock:
    for prefix, kind in _PREFIXES:
        if line.startswith(prefix):
            return ResumeBlock(kind=kind, text=line.removeprefix(prefix))
    return ResumeBlock(kind="body", text=line)
