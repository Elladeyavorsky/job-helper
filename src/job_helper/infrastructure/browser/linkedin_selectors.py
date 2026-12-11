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

# LinkedIn redirige `SEARCH_BASE_URL` a su buscador `/jobs/search-results`, cuyas
# clases son códigos generados que cambian; la tarjeta y la cabecera se reconocen
# por su rol, sus atributos y la posición de sus párrafos.
SEARCH_BASE_URL = "https://www.linkedin.com/jobs/search/"
OFFER_URL_TEMPLATE = "https://www.linkedin.com/jobs/view/{offer_id}/"

# Tarjeta de una oferta en los resultados.
CARD_SELECTOR = "div[role='button'][componentkey^='job-card-component-ref-']"
# Atributo de la tarjeta con el identificador de la oferta: su número final.
CARD_ID_ATTRIBUTE = "componentkey"
CARD_ID_PATTERN = re.compile(r"job-card-component-ref-(\d+)")
# Párrafos de la tarjeta: el título, la empresa y el lugar, en este orden.
CARD_PARAGRAPH_SELECTOR = "p"
CARD_TITLE_POSITION = 0
CARD_COMPANY_POSITION = 1
CARD_LOCATION_POSITION = 2
# Título dentro de su párrafo: el `span` visible, sin el sufijo « (Verified job)» ni
# el prefijo de la tarjeta seleccionada, que van en otro `span` para lectores de pantalla.
CARD_TITLE_SELECTOR = ":scope > span[aria-hidden='true']"
# Cabecera de los resultados, con el número de ofertas («99+ results»).
RESULTS_HEADER_SELECTOR = "[componentkey='searchResultsHeaderComponent'] p"
# Primer número de la cabecera; si es 0, la búsqueda no tiene resultados («99+» cuenta como 99).
RESULTS_COUNT_PATTERN = re.compile(r"\d+")
# Lo que indica que la página ya pintó los resultados: una tarjeta o la cabecera.
RESULTS_READY_SELECTOR = f"{CARD_SELECTOR}, {RESULTS_HEADER_SELECTOR}"
# Milisegundos que se espera a que la página pinte los resultados.
SEARCH_WAIT_MS = 15_000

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
