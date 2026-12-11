"""Dirección de la búsqueda de empleos de LinkedIn para una `SearchQuery`."""

from urllib.parse import urlencode

from job_helper.domain import Modality, SearchQuery
from job_helper.infrastructure.browser.linkedin_selectors import SEARCH_BASE_URL

_WORK_TYPE = {Modality.ONSITE: "1", Modality.REMOTE: "2", Modality.HYBRID: "3"}


def search_url(query: SearchQuery) -> str:
    """Búsqueda con el rol, el lugar, la modalidad (`f_WT`) y la antigüedad (`f_TPR`)."""
    params = {
        "keywords": " OR ".join(query.roles),
        "location": query.location,
        "f_WT": _WORK_TYPE[query.modality],
        "f_TPR": query.posted_within,
    }
    return f"{SEARCH_BASE_URL}?{urlencode(params)}"
