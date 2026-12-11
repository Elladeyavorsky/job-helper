"""Dirección de búsqueda de LinkedIn para una `SearchQuery`; sin navegador."""

from urllib.parse import parse_qs, urlsplit

import pytest

from job_helper.domain import Modality, SearchQuery
from job_helper.infrastructure.browser.linkedin_search_url import search_url


def _query(modality: Modality = Modality.REMOTE) -> SearchQuery:
    return SearchQuery(
        roles=("ingeniero de datos", "analista"),
        location="Madrid, España",
        modality=modality,
        posted_within="r86400",
    )


def test_search_url_carries_role_location_modality_and_posted_within() -> None:
    url = search_url(_query())

    parts = urlsplit(url)
    assert parts.scheme == "https"
    assert parts.hostname == "www.linkedin.com"
    assert parts.path == "/jobs/search/"
    assert parse_qs(parts.query) == {
        "keywords": ["ingeniero de datos OR analista"],
        "location": ["Madrid, España"],
        "f_WT": ["2"],
        "f_TPR": ["r86400"],
    }
    # Los textos van codificados: sin espacios ni la «ñ» en crudo.
    assert " " not in url
    assert "Madrid%2C+Espa%C3%B1a" in url


@pytest.mark.parametrize(
    ("modality", "work_type"),
    [
        (Modality.REMOTE, "2"),
        (Modality.HYBRID, "3"),
        (Modality.ONSITE, "1"),
    ],
)
def test_search_url_maps_every_modality(modality: Modality, work_type: str) -> None:
    parts = urlsplit(search_url(_query(modality)))

    assert parse_qs(parts.query)["f_WT"] == [work_type]
