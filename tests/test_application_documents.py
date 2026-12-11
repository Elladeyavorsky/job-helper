"""Candidaturas descargables con CV y ofertas ficticios y una respuesta simulada."""

import json
from pathlib import Path
from zipfile import ZipFile

import httpx
import pytest
from docx import Document
from pypdf import PdfReader
from support import make_offer, make_tracked

from job_helper.application import PrepareApplicationDocuments, SelectedAndScoredOffers
from job_helper.application.offer_summaries import ScoredOfferSummary
from job_helper.domain import DomainError, OfferOrigin, OfferStatus
from job_helper.infrastructure.documents.application_bundle_writer import (
    ApplicationBundleWriter,
)
from job_helper.infrastructure.documents.ollama_application_composer import (
    OllamaApplicationComposer,
)
from job_helper.infrastructure.storage import SqliteOfferStore
from job_helper.infrastructure.storage.markdown_curriculum_source import (
    MarkdownCurriculumSource,
)

CV = """# Candidata Ejemplo
candidata@example.com
## Experience
### Automation Specialist, 2025
Empresa anterior
- Maintained the documentation for an internal tool.
- Built workflow automation with n8n to validate incoming files.
## Skills
- n8n and REST APIs.
"""


def _selection(*ids: str) -> SelectedAndScoredOffers:
    return SelectedAndScoredOffers(
        best=tuple(
            ScoredOfferSummary(
                offer_id=offer_id,
                title=f"Puesto {offer_id}",
                company=f"Empresa {offer_id}",
                url=f"https://example.com/{offer_id}",
                total=90,
                aspects=(),
            )
            for offer_id in ids
        ),
        left_out=(),
        rejected=(),
        memory_available=True,
    )


def test_drafts_only_for_the_shortlist_and_checks_keyword_evidence(
    tmp_path: Path,
) -> None:
    base = tmp_path / "cv.md"
    base.write_text(CV, encoding="utf-8")
    store = SqliteOfferStore(tmp_path / "offers.sqlite3")
    offer = make_offer(
        "1", description="Build workflow automation with n8n and Kubernetes."
    )
    store.save_tracked_offers(
        (
            make_tracked("1", key=None, offer=offer),
            make_tracked("2", key=None, with_offer=True),
            make_tracked("3", key=None, origin=OfferOrigin.LOCAL),
        )
    )
    sent = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://127.0.0.1:11434/api/chat"
        payload = json.loads(request.content)
        assert payload["format"]["properties"]["priorities"]["items"]["enum"] == [
            3,
            4,
            6,
        ]
        guide = payload["messages"][0]["content"]
        assert "Use first person" in guide and "pick the CV project" in guide
        context = json.loads(payload["messages"][1]["content"])
        assert "candidata@example.com" not in request.content.decode()
        sent.append(context["oferta"])
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        {
                            "priorities": [3, 4],
                            "language": "en",
                            "opening": "I am applying to work on the workflow automation described in your posting.",
                            "example": "I built an n8n workflow to validate incoming files (ID 4). In my",
                            "closing": "I would welcome a conversation about the file intake requirements.",
                            "keywords": [
                                "workflow automation",
                                "N8N",
                                "Kubernetes",
                                "unsupported",
                            ],
                        }
                    )
                }
            },
        )

    use_case = PrepareApplicationDocuments(
        curriculum=MarkdownCurriculumSource(base),
        offers=store,
        composer=OllamaApplicationComposer(
            model="local", transport=httpx.MockTransport(respond)
        ),
        writer=ApplicationBundleWriter(tmp_path / "drafts"),
    )
    result = use_case.execute(_selection("3", "1"), origin="linkedin")

    (pair,) = result.documents
    assert [failure.offer_id for failure in result.failures] == ["3"]
    assert sent == [
        {"puesto": offer.title, "empresa": offer.company, "detalle": offer.description}
    ]
    assert pair.keywords.matched == ("workflow automation", "N8N")
    assert pair.keywords.review == ("Kubernetes",)
    resume = PdfReader(pair.resume)
    letter = Document(pair.letter)
    assert len(resume.pages) == 1
    resume_text = resume.pages[0].extract_text()
    assert resume_text.index(
        "Built workflow automation with n8n to validate incoming files."
    ) < resume_text.index("Maintained the documentation for an internal tool.")
    first_lines = resume.pages[0].extract_text(extraction_mode="layout").splitlines()
    assert first_lines[:2] == ["Candidata Ejemplo", "candidata@example.com"]
    assert "Candidata Ejemplocandidata@example.com" not in resume_text
    assert letter.tables == []
    assert pair.resume.stat().st_mode & 0o777 == 0o600
    assert pair.bundle.stat().st_mode & 0o777 == 0o600
    with ZipFile(pair.bundle) as bundle:
        assert bundle.testzip() is None
        assert set(bundle.namelist()) == {"Oferta.txt", "CV.pdf", "Carta.docx"}
        assert bundle.read("CV.pdf") == pair.resume.read_bytes()
        assert bundle.read("Carta.docx") == pair.letter.read_bytes()
        notice = bundle.read("Oferta.txt").decode("utf-8")
        assert notice.startswith(f"{offer.title}\n{offer.company}\n")
        assert "https://www.linkedin.com/jobs/view/1" in notice
        assert notice.endswith(f"\n\n{offer.description}\n")
    assert [paragraph.text for paragraph in letter.paragraphs][:2] == [
        "Dear recruiting team,",
        f"I'm applying for the {offer.title} role at {offer.company}.",
    ]
    assert (
        letter.paragraphs[3].text
        == "I built an n8n workflow to validate incoming files."
    )
    assert [paragraph.text for paragraph in letter.paragraphs][-2:] == [
        "Thank you for your time,",
        "Candidata Ejemplo",
    ]
    assert "Kubernetes" not in resume_text


def test_empty_shortlist_needs_no_curriculum_or_output(tmp_path: Path) -> None:
    use_case = PrepareApplicationDocuments(
        curriculum=MarkdownCurriculumSource(tmp_path / "absent.md"),
        offers=SqliteOfferStore(tmp_path / "offers.sqlite3"),
        composer=OllamaApplicationComposer(model="local"),
        writer=ApplicationBundleWriter(tmp_path / "drafts"),
    )
    assert use_case.execute(_selection(), origin="linkedin").documents == ()
    assert list(tmp_path.iterdir()) == []


def test_prepares_a_saved_linkedin_offer_outside_the_shortlist(tmp_path: Path) -> None:
    base = tmp_path / "cv.md"
    base.write_text(CV, encoding="utf-8")
    store = SqliteOfferStore(tmp_path / "offers.sqlite3")
    offer = make_offer("1", description="Automate file validation with n8n.")
    store.save_tracked_offers(
        (
            make_tracked("1", key=None, offer=offer, status=OfferStatus.EXCLUDED),
            make_tracked(
                "2", key=None, status=OfferStatus.DISCOVERED, description=None
            ),
            make_tracked("3", key=None, with_offer=True, origin=OfferOrigin.LOCAL),
        )
    )
    before = store.load_tracked_offers()
    attempts = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        messages = json.loads(request.content)["messages"]
        assert (
            json.loads(messages[1]["content"])["oferta"]["detalle"] == offer.description
        )
        opening = "I start by understanding how the team validates files"
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        {
                            "priorities": [],
                            "language": "en",
                            "opening": opening + ("." if attempts == 2 else ""),
                            "example": "I built an n8n workflow to validate incoming files.",
                            "closing": "I would welcome a conversation about the file intake requirements.",
                            "keywords": ["n8n"],
                        }
                    )
                }
            },
        )

    use_case = PrepareApplicationDocuments(
        curriculum=MarkdownCurriculumSource(base),
        offers=store,
        composer=OllamaApplicationComposer(
            model="local", transport=httpx.MockTransport(respond)
        ),
        writer=ApplicationBundleWriter(tmp_path / "drafts"),
    )

    assert use_case.saved_linkedin_offers() == (before[0].identity,)
    application = use_case.execute_saved_linkedin_offer("1")
    assert attempts == 2
    assert application.keywords.matched == ("n8n",)
    with ZipFile(application.bundle) as bundle:
        assert bundle.testzip() is None
        assert set(bundle.namelist()) == {"Oferta.txt", "CV.pdf", "Carta.docx"}
        assert offer.description in bundle.read("Oferta.txt").decode("utf-8")
    assert store.load_tracked_offers() == before


def test_curriculum_rejects_an_invalid_priority(tmp_path: Path) -> None:
    base = tmp_path / "cv.md"
    base.write_text(CV, encoding="utf-8")
    cv = MarkdownCurriculumSource(base).load_curriculum()
    with pytest.raises(DomainError, match="document.invalid"):
        cv.prioritize((1,))
