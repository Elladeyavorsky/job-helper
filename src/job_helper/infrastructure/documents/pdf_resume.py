"""Exporta el CV adaptado como PDF de texto con el diseño original."""

import re
from functools import lru_cache, partial
from html import escape
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    HRFlowable,
    PageTemplate,
    Paragraph,
    Table,
)

from job_helper.domain.application_documents import Curriculum, ResumeBlock

_FONTS = Path(__file__).with_name("fonts")
_TEAL = colors.HexColor("#437776")
_LEFT, _RIGHT = 59.5, 44.5
_TOP, _BOTTOM = 25.5, 30
_WIDTH = A4[0] - _LEFT - _RIGHT
_PHOTO_SIZE = 130
_SECTION_LABELS = {"summary": "Professional Summary", "projects": "Personal Project"}
_DATED_ENTRY = re.compile(
    r"(?P<title>.+?),\s*(?P<date>(?:\d{1,2}/)?\d{4}"
    r"(?:\s*[-–—]\s*(?:(?:\d{1,2}/)?\d{4}|now|present))?)"
    r"(?:\. (?P<detail>.+))?$",
    re.IGNORECASE,
)
_CONTACT_LINE = re.compile(r"@|(?:^\+?[\d\s()-]{6,}$)|(?:https?://)|(?:www\.)")
_NO_PADDING = [
    (f"{edge}PADDING", (0, 0), (-1, -1), 0)
    for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT")
]


@lru_cache(maxsize=1)
def _register_inter() -> None:
    for style in ("Regular", "Bold", "BoldItalic"):
        name = f"Inter-{style}"
        pdfmetrics.registerFont(TTFont(name, str(_FONTS / f"{name}.ttf")))


def _styles() -> dict[str, ParagraphStyle]:
    body = ParagraphStyle(
        "CV body", fontName="Inter-Regular", fontSize=10.4, leading=13.45
    )
    bold = ParagraphStyle(
        "CV entry", parent=body, fontName="Inter-Bold", keepWithNext=True, spaceBefore=4
    )
    return {
        "body": body,
        "summary": ParagraphStyle("CV summary", parent=body, fontSize=10),
        "bullet": ParagraphStyle(
            "CV bullet",
            parent=body,
            leftIndent=16,
            bulletIndent=5,
            bulletFontName="Inter-Regular",
        ),
        "bold": bold,
        "education": ParagraphStyle("CV education", parent=bold, keepWithNext=False),
        "label": ParagraphStyle("CV label", parent=bold, spaceBefore=0),
        "date": ParagraphStyle(
            "CV date", parent=bold, alignment=TA_RIGHT, spaceBefore=0
        ),
        "section": ParagraphStyle(
            "CV section",
            parent=bold,
            fontSize=12.8,
            leading=15,
            textColor=_TEAL,
            spaceBefore=9,
            spaceAfter=2,
        ),
        "name": ParagraphStyle(
            "CV name",
            parent=bold,
            fontSize=35,
            leading=40,
            textColor=_TEAL,
            spaceBefore=0,
        ),
        "headline": ParagraphStyle(
            "CV headline",
            parent=bold,
            fontName="Inter-BoldItalic",
            fontSize=13.5,
            leading=19,
            spaceBefore=1,
            rightIndent=30,
        ),
        "contact": ParagraphStyle("CV contact", parent=body, leading=14.5),
    }


def _paragraph(
    text: str, style: ParagraphStyle, *, bullet: str | None = None
) -> Paragraph:
    return Paragraph(escape(text, quote=False), style, bulletText=bullet)


class _ResumeHeader(Flowable):
    """Escribe la cabecera como líneas de texto y coloca la foto a la derecha."""

    def __init__(
        self,
        curriculum: Curriculum,
        styles: dict[str, ParagraphStyle],
        portrait: Path | None,
    ) -> None:
        super().__init__()
        self._portrait = (
            portrait if portrait is not None and portrait.is_file() else None
        )
        fields = [(curriculum.name, styles["name"])]
        header = curriculum.header
        if header and not _CONTACT_LINE.search(header[0]):
            fields.append((header[0], styles["headline"]))
            header = header[1:]
        fields.extend((line, styles["contact"]) for line in header)

        self.width = _WIDTH
        text_width = _WIDTH - _PHOTO_SIZE - 15 if self._portrait else _WIDTH
        self._lines = []
        height = 0.0
        for value, style in fields:
            height += style.spaceBefore
            lines = simpleSplit(
                value, style.fontName, style.fontSize, text_width - style.rightIndent
            )
            for line in lines:
                self._lines.append((line, style, height + style.fontSize))
                height += style.leading
        self.height = max(height, _PHOTO_SIZE) if self._portrait else height

    def draw(self) -> None:
        text = self.canv.beginText()
        for line, style, offset in self._lines:
            text.setTextOrigin(0, self.height - offset)
            text.setFont(style.fontName, style.fontSize, style.leading)
            text.setFillColor(style.textColor)
            # Algunos lectores juntan líneas de distinto tamaño si están muy próximas.
            text.textLine(f"{line} ")
        self.canv.drawText(text)
        if self._portrait:
            self.canv.drawImage(
                str(self._portrait),
                self.width - _PHOTO_SIZE,
                self.height - _PHOTO_SIZE,
                width=_PHOTO_SIZE,
                height=_PHOTO_SIZE,
            )


def _entry(
    text: str, styles: dict[str, ParagraphStyle], *, keep_with_next: bool
) -> list[Flowable]:
    style = styles["bold"] if keep_with_next else styles["education"]
    match = _DATED_ENTRY.fullmatch(text)
    if match is None:
        return [_paragraph(text, style)]

    date = match["date"]
    date_width = (
        pdfmetrics.stringWidth(date, "Inter-Bold", styles["date"].fontSize) + 10
    )
    heading = Table(
        [
            [
                _paragraph(match["title"], styles["label"]),
                _paragraph(date, styles["date"]),
            ]
        ],
        colWidths=[_WIDTH - date_width, date_width],
        style=[*_NO_PADDING, ("VALIGN", (0, 0), (-1, -1), "TOP")],
        spaceBefore=style.spaceBefore,
    )
    heading.keepWithNext = keep_with_next or bool(match["detail"])
    result: list[Flowable] = [heading]
    if match["detail"]:
        result.append(_paragraph(match["detail"], styles["body"]))
    return result


def _body(
    blocks: tuple[ResumeBlock, ...], styles: dict[str, ParagraphStyle]
) -> list[Flowable]:
    story = []
    section = previous_kind = ""
    for block in blocks:
        if block.kind == "section":
            under_skills = block.text.casefold() == "languages" and section == "skills"
            section = block.text.casefold()
            label = _SECTION_LABELS.get(section, block.text)
            if under_skills:
                story.append(_paragraph(label, styles["bold"]))
            else:
                story.append(_paragraph(label.upper(), styles["section"]))
                rule = HRFlowable(
                    width="100%", thickness=0.55, color=_TEAL, spaceAfter=3
                )
                rule.keepWithNext = True
                story.append(rule)
        elif block.kind == "heading" or (
            section == "education" and block.kind == "bullet"
        ):
            story.extend(
                _entry(block.text, styles, keep_with_next=block.kind == "heading")
            )
        elif section == "skills" and block.kind == "bullet" and ":" in block.text:
            label, details = block.text.split(":", 1)
            story.extend(
                [
                    _paragraph(label, styles["bold"]),
                    _paragraph(details.strip(), styles["body"]),
                ]
            )
        elif block.kind == "bullet":
            story.append(_paragraph(block.text, styles["bullet"], bullet="•"))
        else:
            if previous_kind == "heading":
                style = styles["label"]
            else:
                style = styles["summary"] if section == "summary" else styles["body"]
            story.append(_paragraph(block.text, style))
        previous_kind = block.kind
    return story


def render_resume(curriculum: Curriculum, *, portrait: Path | None) -> bytes:
    _register_inter()
    styles = _styles()
    stream = BytesIO()
    doc = BaseDocTemplate(
        stream, pagesize=A4, title=f"CV - {curriculum.name}", author=""
    )
    frame = Frame(
        _LEFT,
        _BOTTOM,
        _WIDTH,
        A4[1] - _TOP - _BOTTOM,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    doc.addPageTemplates(PageTemplate("CV", [frame]))
    doc.build(
        [
            _ResumeHeader(curriculum, styles, portrait),
            *_body(curriculum.blocks, styles),
        ],
        canvasmaker=partial(Canvas, initialFontName="Inter-Regular"),
    )
    return stream.getvalue()
