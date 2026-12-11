"""Presupuesto de una lectura de LinkedIn: topes y los intentos ya gastados."""

from dataclasses import dataclass, replace
from typing import Self

from job_helper.domain.criteria import (
    HARD_MAX_OFFERS_OPENED,
    HARD_MAX_OFFERS_OPENED_PER_DAY,
    HARD_MAX_SEARCHES,
    Limits,
)
from job_helper.domain.linkedin_activity import StopReason


@dataclass(frozen=True, kw_only=True)
class ReadingBudget:
    """Topes de una lectura y los intentos que ya ha gastado."""

    max_searches: int
    max_offers_opened: int
    max_offers_opened_per_day: int
    # Ofertas abiertas hoy antes de esta ejecución.
    opened_before: int
    searches: int = 0
    offers_opened: int = 0

    @classmethod
    def from_limits(cls, limits: Limits, *, opened_before: int) -> Self:
        """Presupuesto de una ejecución que aún no ha hecho ningún intento."""
        return cls(
            max_searches=limits.max_searches,
            max_offers_opened=limits.max_offers_opened,
            max_offers_opened_per_day=limits.max_offers_opened_per_day,
            opened_before=opened_before,
        )

    def __post_init__(self) -> None:
        # Defensa adicional: un presupuesto creado a mano tampoco pasa de los
        # topes duros, aunque los criterios ya los validan.
        object.__setattr__(
            self, "max_searches", _clamp(self.max_searches, HARD_MAX_SEARCHES)
        )
        object.__setattr__(
            self,
            "max_offers_opened",
            _clamp(self.max_offers_opened, HARD_MAX_OFFERS_OPENED),
        )
        object.__setattr__(
            self,
            "max_offers_opened_per_day",
            _clamp(self.max_offers_opened_per_day, HARD_MAX_OFFERS_OPENED_PER_DAY),
        )

    def stop_before_search(self) -> StopReason | None:
        """Tope que impide la siguiente búsqueda; el diario va primero."""
        if self._daily_limit_reached():
            return StopReason.MAX_OFFERS_OPENED_PER_DAY
        if self.searches >= self.max_searches:
            return StopReason.MAX_SEARCHES
        return None

    def stop_before_opening(self) -> StopReason | None:
        """Tope que impide abrir la siguiente oferta; el diario va primero."""
        if self._daily_limit_reached():
            return StopReason.MAX_OFFERS_OPENED_PER_DAY
        if self.offers_opened >= self.max_offers_opened:
            return StopReason.MAX_OFFERS_OPENED
        return None

    def with_search(self) -> Self:
        """El presupuesto con un intento de búsqueda más."""
        return replace(self, searches=self.searches + 1)

    def with_offer_opened(self) -> Self:
        """El presupuesto con un intento de abrir una oferta más."""
        return replace(self, offers_opened=self.offers_opened + 1)

    def _daily_limit_reached(self) -> bool:
        return self.opened_before + self.offers_opened >= self.max_offers_opened_per_day


def _clamp(value: int, cap: int) -> int:
    return max(0, min(value, cap))
