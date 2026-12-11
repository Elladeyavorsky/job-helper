"""Exporta ambos borradores como documentos Word editables de texto nativo."""

import os
import re
from io import BufferedWriter, BytesIO
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from docx.document import Document as WordDocument
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor

from job_helper.domain import OfferIdentity, fail
from job_helper.domain.application_documents import ApplicationDocumentDraft, Curriculum

_LETTER_TEXT = {
    "en": (
        "Application for {title}",
        "Dear recruiting team,",
        "I'm applying for the {title} role at {company}.",
        "Thank you for your time,",
    ),
    "es": (
        "Candidatura para {title}",
        "Hola, equipo de selección:",
        "Me gustaría presentar mi candidatura al puesto de {title} en {company}.",
        "Gracias por vuestro tiempo,",
    ),
    "fr": (
        "Candidature au poste de {title}",
        "Bonjour,",
        "Je vous écris pour postuler au poste de {title} chez {company}.",
        "Merci pour votre temps,",
    ),
}
_CV_STYLES = {
    "section": "Heading 1",
    "heading": "Heading 2",
    "body": "Normal",
    "bullet": "List Bullet",
}


class WordApplicationDocumentWriter:
    """Guarda los borradores y empaqueta el detalle de la oferta con ellos."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def save(
        self,
        *,
        offer: OfferIdentity,
        description: str,
        curriculum: Curriculum,
        draft: ApplicationDocumentDraft,
    ) -> tuple[Path, Path, Path]:
        resume = _resume(curriculum)
        letter = _letter(curriculum, draft, title=offer.title, company=offer.company)
        details = "\n".join(
            filter(None, (offer.title, offer.company, offer.location, offer.url))
        )
        offer_text = f"{details}\n\n{description.strip()}\n"
        folder = None
        try:
            self._path.mkdir(mode=0o700, parents=True, exist_ok=True)
            label = (
                re.sub(r"[^a-zA-Z0-9_-]+", "-", offer.offer_id).strip("-_")[:40]
                or "oferta"
            )
            folder = Path(mkdtemp(prefix=f"{label}-", dir=self._path))
            resume_path = folder / "CV.docx"
            letter_path = folder / "Carta.docx"
            bundle_path = folder / f"Candidatura-{label}.zip"
            for path, content in ((resume_path, resume), (letter_path, letter)):
                with _private_file(path) as file:
                    file.write(content)
            with (
                _private_file(bundle_path) as file,
                ZipFile(file, "w", ZIP_DEFLATED) as archive,
            ):
                archive.writestr("Oferta.txt", offer_text)
                archive.writestr(resume_path.name, resume)
                archive.writestr(letter_path.name, letter)
        except OSError as error:
            if folder is not None:
                rmtree(folder, ignore_errors=True)
            fail("document", "write_failed", source=str(self._path), cause=error)
        return resume_path, letter_path, bundle_path


def _private_file(path: Path) -> BufferedWriter:
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    return os.fdopen(fd, "wb")


def _document(*, cv: bool) -> WordDocument:
    document = Document()
    section = document.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = section.bottom_margin = Inches(0.7 if cv else 1)
    section.left_margin = section.right_margin = Inches(0.8 if cv else 1)
    for name in ("Normal", "Title", "Heading 1", "Heading 2", "List Bullet"):
        style = document.styles[name]
        style.font.name = "Times New Roman"
        style.font.color.rgb = RGBColor.from_string("000000")
        style.font.size = Pt(11 if cv else 12)
        paragraph = style.paragraph_format
        paragraph.space_before = Pt(0)
        paragraph.space_after = Pt(3 if cv else 7)
        paragraph.line_spacing = 1.05 if cv else 1.15
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{attr}"), None)
    title = document.styles["Title"]
    title.font.size = Pt(19)
    title.font.bold = True
    title.paragraph_format.keep_with_next = True
    for border in title.element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    for name, size in (
        ("Heading 1", 13 if cv else 15),
        ("Heading 2", 11.5 if cv else 13),
    ):
        heading = document.styles[name]
        heading.font.size = Pt(size)
        heading.font.bold = True
        heading.font.italic = False
        heading.paragraph_format.space_before = Pt(6)
        heading.paragraph_format.keep_with_next = True
    document.core_properties.author = ""
    return document


def _resume(curriculum: Curriculum) -> bytes:
    document = _document(cv=True)
    document.core_properties.title = "Curriculum vitae"
    document.add_paragraph(curriculum.name, style="Title")
    for line in curriculum.header:
        document.add_paragraph(line)
    for block in curriculum.blocks:
        document.add_paragraph(block.text, style=_CV_STYLES[block.kind])
    return _bytes(document)


def _letter(
    curriculum: Curriculum, draft: ApplicationDocumentDraft, *, title: str, company: str
) -> bytes:
    document = _document(cv=False)
    subject, greeting, opening, closing = _LETTER_TEXT[draft.language]
    document.core_properties.title = subject.format(title=title)
    document.add_paragraph(greeting)
    document.add_paragraph(opening.format(title=title, company=company))
    for paragraph in draft.paragraphs:
        document.add_paragraph(paragraph)
    document.add_paragraph(closing)
    document.add_paragraph(curriculum.name)
    return _bytes(document)


def _bytes(document: WordDocument) -> bytes:
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()
