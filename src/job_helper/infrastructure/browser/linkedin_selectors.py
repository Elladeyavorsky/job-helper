"""Selectores y fragmentos de ruta o de texto con los que el adaptador lee LinkedIn.

Es el único módulo del adaptador con valores que dependen de la página de LinkedIn.
"""

import re

from job_helper.domain import Modality

LINKEDIN_HOST = "linkedin.com"

# Rutas a las que LinkedIn redirige cuando no hay sesión.
LOGIN_PATHS = ("/login", "/uas/login", "/authwall")
# Iframes visibles y contenedor del desafío.
CAPTCHA_SELECTOR = "iframe[src*='captcha' i]:visible, iframe[title*='captcha' i]:visible, #captcha-internal"

SEARCH_BASE_URL = "https://www.linkedin.com/jobs/search/"
FEED_URL = "https://www.linkedin.com/feed/"
OFFER_URL_TEMPLATE = "https://www.linkedin.com/jobs/view/{offer_id}"
QUERY_SELECTOR = (
    'input[data-testid="typeahead-input"][componentkey="jobSearchBox"]:visible, '
    'input[data-testid="typeahead-input"][componentkey="semanticSearchBox"]:visible'
)
RESULTS_URL_GLOB = "**/jobs/search-results/**"
LOCATION_TRIGGER = (
    '[role="button"][aria-label^="Ubicación "]:visible, '
    '[role="button"][aria-label^="Location "]:visible'
)
LOCATION_INPUT = '[componentkey="LocationTypeahead_TextEditor"][role="textbox"]:visible'
LOCATION_OPTION = 'a[href*="geoId="]:visible, [role="option"]:visible'
# Algunas vistas muestran las sugerencias como enlaces o botones del desplegable.
LOCATION_POPUP = (
    "xpath=ancestor::*[self::div or self::section or self::aside]"
    '[@role="dialog" or @popover or .//*['
    'normalize-space(text())="Location" or normalize-space(text())="Ubicación"]][1]'
)
LOCATION_POPUP_OPTION = 'a:visible, button:visible, [role="button"]:visible, li:visible, [tabindex="0"]:visible'
ALL_FILTERS = 'button[componentkey="SearchResults_AllFiltersButton"]:visible'
FILTER_PANEL = 'aside, [role="dialog"]'
SHOW_RESULTS = re.compile(r"^(Mostrar resultados|Show results)$", re.IGNORECASE)
DATE_LABELS = {
    "r86400": ("Últimas 24 horas", "Past 24 hours"),
    "r604800": ("Última semana", "Past week"),
    "r2592000": ("Último mes", "Past month"),
}
UPDATING_TEXT = re.compile(
    r"Actualizando tu búsqueda|Updating your search", re.IGNORECASE
)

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
OLD_CARD_ID = "data-occludable-job-id"
OLD_CARD_SELECTOR = f"li[{OLD_CARD_ID}]"
OLD_INTERFACE_SELECTOR = f"input.jobs-search-box__text-input, {OLD_CARD_SELECTOR}"
OFFER_LINK = "a[href*='/jobs/view/']:visible"
OFFER_CONTAINER = (
    "xpath=ancestor::*[self::li or self::article or self::div or self::section][1]"
)
OLD_CARD_COMPANY = (
    ".job-card-container__primary-description, .artdeco-entity-lockup__subtitle"
)
OLD_CARD_LOCATION = (
    ".job-card-container__metadata-item, .artdeco-entity-lockup__caption"
)

RESULTS_HEADER_SELECTOR = (
    "[componentkey='searchResultsHeaderComponent'], .jobs-search-results-list__subtitle"
)
RESULTS_COUNT_PATTERN = re.compile(r"\d+(?:[.,]\d{3})*\+?")
RESULTS_READY_SELECTOR = (
    f"{CARD_SELECTOR}, {OLD_CARD_SELECTOR}, {OFFER_LINK}, {RESULTS_HEADER_SELECTOR}"
)
SEARCH_WAIT_MS = 20_000
LOCATION_ATTEMPTS = 12
STABILITY_ATTEMPTS = 20
SCROLL_STEPS = 3
SCROLL_PIXELS = 800

# Ruta de una oferta: el número final, con o sin texto antes (`titulo-4001`).
OFFER_PATH_PATTERN = re.compile(r"/jobs/view/(?:[^/]*-)?(\d+)/?$")

# Detalle de una oferta. LinkedIn ya no publica `h1` ni clases estables en esta
# página (las clases son códigos que cambian), así que el título sale del `<title>`
# de la página y el resto de atributos y del texto que ve la persona.
DETAIL_TITLE_PATTERN = re.compile(
    r"^(?:\(\d+\)\s*)?(?P<title>.+) \| [^|]+ \| LinkedIn$"
)
DETAIL_COMPANY_SELECTOR = (
    "main a[href*='/company/'], .job-details-jobs-unified-top-card__company-name"
)
DETAIL_DESCRIPTION_SELECTOR = "[data-testid='expandable-text-box'], #job-details"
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
