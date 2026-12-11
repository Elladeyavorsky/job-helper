"""Caso de uso: leer y evaluar las ofertas de LinkedIn."""

from dataclasses import dataclass

from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.linkedin_session import LinkedInSession
from job_helper.application.profile_source import ProfileSource
from job_helper.application.read_linkedin_offers import ReadLinkedInOffers
from job_helper.application.select_linkedin_offers import SelectLinkedInOffers
from job_helper.application.shortlist_result import SelectedAndScoredOffers
from job_helper.domain import profile_terms


@dataclass(frozen=True, kw_only=True)
class LinkedInSelection:
    """Selección, actividad de la lectura y número de ofertas pendientes evaluadas."""

    selection: SelectedAndScoredOffers
    searches: int
    offers_opened: int
    offers_read: int
    stop: str | None
    pending_reviewed: int


class ReadAndSelectLinkedInOffers:
    """Valida las entradas, comprueba el bloqueo y la sesión, lee y evalúa."""

    def __init__(
        self,
        *,
        profiles: ProfileSource,
        criteria: CriteriaSource,
        session: LinkedInSession,
        read_offers: ReadLinkedInOffers,
        select_offers: SelectLinkedInOffers,
    ) -> None:
        self._profiles = profiles
        self._criteria = criteria
        self._session = session
        self._read_offers = read_offers
        self._select_offers = select_offers

    def execute(self) -> LinkedInSelection:
        terms = profile_terms(self._profiles.load_profile())
        criteria = self._criteria.load_criteria()
        reading = self._read_offers.execute(
            criteria=criteria, check_session=self._session.check
        )
        selection, pending_reviewed = self._select_offers.execute(
            reading, criteria, terms
        )
        return LinkedInSelection(
            selection=selection,
            searches=reading.searches,
            offers_opened=reading.offers_opened,
            offers_read=len(reading.opened),
            stop=reading.stop,
            pending_reviewed=pending_reviewed,
        )
