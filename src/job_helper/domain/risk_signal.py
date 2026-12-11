"""Señales de riesgo de una página de LinkedIn: si aparece una, la ejecución para.

Se reconocen por la URL, el título de la pestaña, los iframes visibles y la
presencia de un captcha. Los marcadores son los de venturars/job-helper; las
señales están más detalladas y cada una corresponde a una de las suyas
(ver docs/REFERENCIA.md). No se lee el contenido de la página.
"""

from collections.abc import Iterable
from enum import StrEnum


class RiskSignal(StrEnum):
    """Motivo de la parada; sus valores se escriben en el registro y en el bloqueo."""

    CAPTCHA = "captcha"
    CHECKPOINT = "checkpoint"
    CHALLENGE_FRAME = "challenge_frame"
    UNUSUAL_ACTIVITY = "unusual_activity"
    RESTRICTED = "restricted"
    SESSION_CLOSED = "session_closed"


# Marcadores, en minúsculas, en el orden en que se comprueban.
_URL_MARKERS = (
    ("/checkpoint", RiskSignal.CHECKPOINT),
    ("uc=scraping", RiskSignal.CAPTCHA),
)
_TITLE_MARKERS = (
    ("captcha", RiskSignal.CAPTCHA),
    ("checkpoint", RiskSignal.CHECKPOINT),
)
CHALLENGE_FRAME_MARKERS = ("/checkpoint", "captcha", "uc=scraping")
# Frames de telemetría de LinkedIn que nunca frenan, aunque lleven un marcador.
TELEMETRY_FRAME_MARKERS = (
    "li.protechts.net",
    "cs.ns1p.net",
    "merchantpool1.linkedin.com",
    "www.google.com/recaptcha/enterprise/anchor",
)
_ACCOUNT_TITLE_MARKERS = (
    ("unusual activity", RiskSignal.UNUSUAL_ACTIVITY),
    ("suspicious activity", RiskSignal.UNUSUAL_ACTIVITY),
    ("restricted", RiskSignal.RESTRICTED),
    ("restringida", RiskSignal.RESTRICTED),
)
_SESSION_URL_MARKERS = ("/login", "/authwall")
_SESSION_TITLE_MARKERS = ("sign in", "inicia sesión")


def is_telemetry_frame(frame_url: str) -> bool:
    """Si el frame es de telemetría conocida, que nunca frena."""
    lowered = frame_url.casefold()
    return any(marker in lowered for marker in TELEMETRY_FRAME_MARKERS)


def detect_risk(
    *,
    url: str,
    title: str,
    visible_frame_urls: Iterable[str] = (),
    captcha_present: bool = False,
) -> RiskSignal | None:
    """La primera señal de riesgo de la página, o `None` si no hay ninguna.

    `visible_frame_urls` son los iframes visibles; quien llama cuenta como
    visible un frame cuya visibilidad no puede leer. Las URLs de los frames no
    se guardan.
    """
    lowered_url = url.casefold()
    lowered_title = title.casefold()
    for marker, signal in _URL_MARKERS:
        if marker in lowered_url:
            return signal
    for marker, signal in _TITLE_MARKERS:
        if marker in lowered_title:
            return signal
    for frame_url in visible_frame_urls:
        if is_telemetry_frame(frame_url):
            continue
        lowered_frame = frame_url.casefold()
        if any(marker in lowered_frame for marker in CHALLENGE_FRAME_MARKERS):
            return RiskSignal.CHALLENGE_FRAME
    if captcha_present:
        return RiskSignal.CAPTCHA
    for marker, signal in _ACCOUNT_TITLE_MARKERS:
        if marker in lowered_title:
            return signal
    if any(marker in lowered_url for marker in _SESSION_URL_MARKERS):
        return RiskSignal.SESSION_CLOSED
    if any(marker in lowered_title for marker in _SESSION_TITLE_MARKERS):
        return RiskSignal.SESSION_CLOSED
    return None
