"""Caso de uso: leer ofertas de LinkedIn y seleccionarlas y puntuarlas."""

from collections.abc import Callable
from dataclasses import dataclass

from job_helper.application.linkedin_session import LinkedInSession
from job_helper.application.offer_source import OfferSource
from job_helper.application.profile_source import ProfileSource
from job_helper.application.read_linkedin_offers import ReadLinkedInOffers
from job_helper.application.select_and_score_offers import (
    SelectAndScoreOffers,
    SelectedAndScoredOffers,
)
from job_helper.domain import Offer


@dataclass(frozen=True, kw_only=True)
class LinkedInSelection:
    """Las cuatro listas de la selección y los datos de la lectura.

    `stop` es la clave del motivo de la parada de la lectura, o `None` si no la
    hubo.
    """

    selection: SelectedAndScoredOffers
    searches: int
    offers_opened: int
    offers_read: int
    stop: str | None


class _ReadOffers(OfferSource):
    """Origen en memoria con las ofertas leídas, en su orden."""

    def __init__(self, offers: tuple[Offer, ...]) -> None:
        self._offers = offers

    def load_offers(self) -> tuple[Offer, ...]:
        return self._offers


class ReadAndSelectLinkedInOffers:
    """Carga el perfil, comprueba la sesión, lee las ofertas y las selecciona.

    El perfil se carga antes de abrir Chrome: un error del perfil sube sin
    comprobar la sesión, sin leer y sin anotar nada en el registro de
    actividad. La selección vuelve a cargar el perfil con su propio origen.
    La sesión se comprueba antes de leer: sin sesión, el error sube y no se lee
    nada. Una lectura parada por un tope, un captcha o una verificación pasa lo
    leído a la selección. Ningún error se captura.
    """

    def __init__(
        self,
        *,
        profiles: ProfileSource,
        session: LinkedInSession,
        read_offers: ReadLinkedInOffers,
        select_offers: Callable[[OfferSource], SelectAndScoreOffers],
    ) -> None:
        self._profiles = profiles
        self._session = session
        self._read_offers = read_offers
        self._select_offers = select_offers

    def execute(self) -> LinkedInSelection:
        self._profiles.load_profile()
        self._session.check()
        reading = self._read_offers.execute()
        selection = self._select_offers(_ReadOffers(reading.offers)).execute()
        return LinkedInSelection(
            selection=selection,
            searches=reading.searches,
            offers_opened=reading.offers_opened,
            offers_read=len(reading.offers),
            stop=reading.stop,
        )
