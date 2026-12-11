"""Caso de uso: leer ofertas de LinkedIn sin pasar de los topes y parando ante un riesgo."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

from job_helper.application.activity_log import ActivityLog
from job_helper.application.criteria_source import CriteriaSource
from job_helper.application.offer_board import OfferBoard, OfferReader
from job_helper.application.offer_store import OfferStore
from job_helper.application.run_blocker import RunBlocker
from job_helper.domain import (
    ActivityEntry,
    ActivityEvent,
    Criteria,
    DomainError,
    Offer,
    OfferCard,
    OfferOrigin,
    OfferStatus,
    ReadingBudget,
    Rejection,
    RiskSignal,
    StopReason,
    TrackedOffer,
    card_rejections,
    fail,
    find_linkedin,
    opened_offers_on,
    record,
)

# Oferta que no se puede leer: se salta y la lectura sigue.
_INVALID_OFFER = "offer.invalid"
_RISK = "linkedin.risk"


@dataclass(frozen=True, kw_only=True)
class ExcludedCard:
    """Tarjeta descartada antes de abrirla, con sus motivos."""

    card: OfferCard
    rejections: tuple[Rejection, ...]


@dataclass(frozen=True, kw_only=True)
class LinkedInReading:
    """Lo que dejó una lectura terminada sin riesgo.

    `opened` son las ofertas abiertas y leídas; `excluded`, las tarjetas
    descartadas sin abrir; `discovered`, las que no se abrieron por un tope.
    `stop` es la clave del motivo de la parada, o `None` si no la hubo.
    """

    opened: tuple[Offer, ...]
    excluded: tuple[ExcludedCard, ...]
    discovered: tuple[OfferCard, ...]
    searches: int
    offers_opened: int
    stop: str | None


@dataclass(kw_only=True)
class _Progress:
    """Lo leído hasta el momento; si la lectura para, es lo que se guarda."""

    budget: ReadingBudget
    opened: list[Offer] = field(default_factory=list)
    excluded: list[ExcludedCard] = field(default_factory=list)
    discovered: list[OfferCard] = field(default_factory=list)


class ReadLinkedInOffers:
    """Hace las búsquedas planificadas y abre sus resultados nuevos, anotando cada paso.

    Antes de nada comprueba el bloqueo: si existe, falla con `run.blocked` sin
    abrir el navegador. Una oferta ya conocida no se abre ni gasta tope. Cada
    intento se anota antes de la llamada, así que cuenta aunque falle.

    Ante una señal de riesgo no se hace ninguna llamada más: se crea el
    bloqueo, se anota la parada, se guardan las abiertas como
    `pending_after_risk` (y las tarjetas sin abrir y las descartadas) y se
    vuelve a lanzar `linkedin.risk`. Cualquier otro error guarda las abiertas
    como `opened` y sube sin bloquear.
    """

    def __init__(
        self,
        *,
        criteria: CriteriaSource,
        board: OfferBoard,
        offers: OfferStore,
        activity_log: ActivityLog,
        blocker: RunBlocker,
        now: Callable[[], datetime],
    ) -> None:
        self._criteria = criteria
        self._board = board
        self._offers = offers
        self._activity_log = activity_log
        self._blocker = blocker
        self._now = now

    def execute(
        self,
        *,
        criteria: Criteria | None = None,
        check_session: Callable[[], None] | None = None,
    ) -> LinkedInReading:
        if criteria is None:
            criteria = self._criteria.load_criteria()
        if self._blocker.is_blocked():
            fail("run", "blocked")
        # Antes de anotar `start`: un registro o un almacén ilegibles se quedan
        # como están.
        opened_before = opened_offers_on(
            self._activity_log.load_entries(), self._now().date()
        )
        known = self._offers.load_known_linkedin_ids()
        progress = _Progress(
            budget=ReadingBudget.from_limits(
                criteria.limits, opened_before=opened_before
            )
        )
        self._record(ActivityEvent.START)
        try:
            stop = self._read(criteria, known, progress, check_session)
        except DomainError as error:
            if error.code != _RISK:
                self._stop_after_failure(progress, StopReason.ERROR)
                raise
            try:
                self._stop_after_risk(progress, error)
            except Exception as stop_error:
                raise error from stop_error
            raise
        except KeyboardInterrupt:
            self._stop_after_failure(progress, StopReason.INTERRUPTED)
            raise
        except Exception:
            self._stop_after_failure(progress, StopReason.ERROR)
            raise
        self._record_end(stop)
        return LinkedInReading(
            opened=tuple(progress.opened),
            excluded=tuple(progress.excluded),
            discovered=tuple(progress.discovered),
            searches=progress.budget.searches,
            offers_opened=progress.budget.offers_opened,
            stop=stop.value if stop else None,
        )

    def _read(
        self,
        criteria: Criteria,
        known: frozenset[str],
        progress: _Progress,
        check_session: Callable[[], None] | None,
    ) -> StopReason | None:
        seen = set(known)
        if stop := progress.budget.stop_before_search():
            return stop
        with self._board.open_reading() as reader:
            if check_session is not None:
                check_session()
            for query in criteria.search_queries():
                stop = progress.budget.stop_before_search()
                if stop:
                    return stop
                self._record(ActivityEvent.SEARCH)
                progress.budget = progress.budget.with_search()
                cards = []
                for card in reader.search(query):
                    if card.offer_id not in seen:
                        cards.append(card)
                        seen.add(card.offer_id)
                stop = self._open_cards(
                    reader,
                    criteria,
                    cards,
                    progress,
                    search_limit=query.max_offers_opened,
                )
                if stop:
                    return stop
        return None

    def _open_cards(
        self,
        reader: OfferReader,
        criteria: Criteria,
        cards: Sequence[OfferCard],
        progress: _Progress,
        *,
        search_limit: int | None,
    ) -> StopReason | None:
        eligible = []
        for card in cards:
            rejections = card_rejections(card, criteria.exclusions)
            if rejections:
                progress.excluded.append(ExcludedCard(card=card, rejections=rejections))
            else:
                eligible.append(card)
        for position, card in enumerate(eligible):
            if stop := progress.budget.stop_before_opening():
                progress.discovered.extend(eligible[position:])
                return stop
            if search_limit is not None and position >= search_limit:
                progress.discovered.extend(eligible[position:])
                break
            try:
                self._record(ActivityEvent.OFFER_OPENED, url=card.url)
                progress.budget = progress.budget.with_offer_opened()
                try:
                    progress.opened.append(reader.open_offer(card))
                except DomainError as error:
                    if error.code != _INVALID_OFFER:
                        raise
                    self._record(ActivityEvent.OFFER_SKIPPED, url=card.url)
            except (Exception, KeyboardInterrupt):
                progress.discovered.extend(eligible[position:])
                raise
        return None

    def _stop_after_risk(self, progress: _Progress, error: DomainError) -> None:
        """Bloqueo, registro y guardado, en ese orden: el bloqueo es lo primero."""
        signal = RiskSignal(error.field)
        self._blocker.block(signal=signal, at=self._now(), url=error.source or "")
        self._record_end(StopReason(signal.value))
        self._save_partial(progress, OfferStatus.PENDING_AFTER_RISK)

    def _stop_after_failure(self, progress: _Progress, reason: StopReason) -> None:
        self._record_end(reason)
        self._save_partial(progress, OfferStatus.OPENED)

    def _save_partial(self, progress: _Progress, opened_status: OfferStatus) -> None:
        records = partial_records(
            self._offers.load_tracked_offers(),
            opened=progress.opened,
            opened_status=opened_status,
            excluded=progress.excluded,
            discovered=progress.discovered,
            today=self._now().date(),
        )
        if records:
            self._offers.save_tracked_offers(records)

    def _record_end(self, reason: StopReason | None) -> None:
        if reason:
            self._record(ActivityEvent.STOP, reason=reason)
        self._record(ActivityEvent.END)

    def _record(
        self,
        event: ActivityEvent,
        *,
        url: str | None = None,
        reason: StopReason | None = None,
    ) -> None:
        self._activity_log.append_entry(
            ActivityEntry(at=self._now(), event=event, url=url, reason=reason)
        )


def partial_records(
    tracked: Sequence[TrackedOffer],
    *,
    opened: Sequence[Offer],
    opened_status: OfferStatus,
    excluded: Sequence[ExcludedCard],
    discovered: Sequence[OfferCard],
    today: date,
) -> list[TrackedOffer]:
    """Filas de una lectura: abiertas con su detalle, descartadas y vistas sin abrir."""
    records = [
        record(
            find_linkedin(tracked, offer.offer_id),
            identity=offer.identity,
            origin=OfferOrigin.LINKEDIN,
            status=opened_status,
            today=today,
            description=offer.description,
            offer=offer,
        )
        for offer in opened
    ]
    records.extend(
        record(
            find_linkedin(tracked, item.card.offer_id),
            identity=item.card.identity,
            origin=OfferOrigin.LINKEDIN,
            status=OfferStatus.EXCLUDED,
            today=today,
        )
        for item in excluded
    )
    records.extend(
        record(
            find_linkedin(tracked, card.offer_id),
            identity=card.identity,
            origin=OfferOrigin.LINKEDIN,
            status=OfferStatus.DISCOVERED,
            today=today,
        )
        for card in discovered
    )
    return records
