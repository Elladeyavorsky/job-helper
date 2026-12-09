"""Selectores y fragmentos de ruta o de texto con los que el adaptador lee LinkedIn.

Es el único módulo del adaptador con valores que dependen de la página de LinkedIn.
"""

import re

from job_helper.domain import Modality

LINKEDIN_HOST = "linkedin.com"

# Rutas a las que LinkedIn redirige cuando no hay sesión.
LOGIN_PATHS = ("/login", "/uas/login", "/authwall")
# Fragmentos de la ruta de una verificación de cuenta.
VERIFICATION_PATH_PARTS = ("/checkpoint",)
# Elemento que aparece cuando la página pide resolver un captcha.
CAPTCHA_SELECTOR = (
    "iframe[src*='captcha'], iframe[title*='captcha' i], #captcha-internal"
)

SEARCH_BASE_URL = "https://www.linkedin.com/jobs/search/"
OFFER_URL_TEMPLATE = "https://www.linkedin.com/jobs/view/{offer_id}/"

CARD_SELECTOR = "li[data-occludable-job-id], div.job-card-container[data-job-id]"
CARD_ID_ATTRIBUTES = ("data-occludable-job-id", "data-job-id")
TITLE_SELECTOR = "a.job-card-list__title, a.job-card-container__link"
COMPANY_SELECTOR = (
    ".artdeco-entity-lockup__subtitle, .job-card-container__primary-description"
)
LOCATION_SELECTOR = (
    ".artdeco-entity-lockup__caption, .job-card-container__metadata-wrapper"
)

# Ruta de una oferta: el número final, con o sin texto antes (`titulo-4001`).
OFFER_PATH_PATTERN = re.compile(r"/jobs/view/(?:[^/]*-)?(\d+)/?$")

DETAIL_TITLE_SELECTOR = (
    "h1.top-card-layout__title, h1.t-24, .job-details-jobs-unified-top-card__job-title"
)
DETAIL_COMPANY_SELECTOR = (
    ".job-details-jobs-unified-top-card__company-name, "
    ".topcard__org-name-link, .top-card-layout__card a.topcard__org-name-link"
)
DETAIL_LOCATION_SELECTOR = (
    ".job-details-jobs-unified-top-card__bullet, .topcard__flavor--bullet"
)
DETAIL_MODALITY_SELECTOR = (
    ".job-details-fit-level-preferences button, "
    ".job-details-jobs-unified-top-card__workplace-type"
)
DETAIL_SENIORITY_SELECTOR = (
    ".description__job-criteria-item:nth-child(1) .description__job-criteria-text"
)
DETAIL_CONTRACT_TYPE_SELECTOR = (
    ".description__job-criteria-item:nth-child(2) .description__job-criteria-text"
)
DETAIL_SECTOR_SELECTOR = (
    ".description__job-criteria-item:nth-child(4) .description__job-criteria-text"
)
DETAIL_DESCRIPTION_SELECTOR = (
    "#job-details, .jobs-description__content, .show-more-less-html__markup"
)

# Palabras de la modalidad publicada (en minúsculas) y su valor.
MODALITY_WORDS = {
    "remoto": Modality.REMOTE,
    "remote": Modality.REMOTE,
    "híbrido": Modality.HYBRID,
    "hibrido": Modality.HYBRID,
    "hybrid": Modality.HYBRID,
    "presencial": Modality.ONSITE,
    "on-site": Modality.ONSITE,
    "onsite": Modality.ONSITE,
}
