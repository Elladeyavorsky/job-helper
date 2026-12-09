"""Selectores y fragmentos de ruta o de texto con los que el adaptador lee LinkedIn.

Es el único módulo del adaptador con valores que dependen de la página de LinkedIn.
"""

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
