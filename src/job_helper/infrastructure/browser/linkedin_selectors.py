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

# Detalle de una oferta. LinkedIn ya no publica `h1` ni clases estables en esta
# página (las clases son códigos que cambian), así que el título sale del `<title>`
# de la página y el resto de atributos y del texto que ve la persona.
DETAIL_TITLE_PATTERN = re.compile(
    r"^(?:\(\d+\)\s*)?(?P<title>.+) \| [^|]+ \| LinkedIn$"
)
DETAIL_COMPANY_SELECTOR = "main a[href*='/company/']"
DETAIL_DESCRIPTION_SELECTOR = "[data-testid='expandable-text-box']"
# Línea con el lugar, la fecha y los solicitantes, separados por «·»; el lugar va primero.
DETAIL_LOCATION_SELECTOR = "main p:has(> span + span)"
LOCATION_SEPARATOR = "·"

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

# Etiquetas de la cabecera (como «Hybrid» o «Full-time»), que son el único texto de su elemento.
# La expresión de la modalidad sale de `MODALITY_WORDS`, anclada a la etiqueta entera.
MODALITY_LABEL_PATTERN = (
    "^(" + "|".join(re.escape(word) for word in MODALITY_WORDS) + ")$"
)
DETAIL_MODALITY_SELECTOR = f"main :text-matches('{MODALITY_LABEL_PATTERN}', 'i')"
DETAIL_CONTRACT_TYPE_SELECTOR = (
    "main :text-matches('^(full-time|part-time|contract|temporary|internship|"
    "jornada completa|media jornada|contrato|temporal|prácticas)$', 'i')"
)
# Milisegundos que se espera a que la página pinte la descripción.
DETAIL_WAIT_MS = 15_000
