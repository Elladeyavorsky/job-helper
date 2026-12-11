"""Casos de uso MarkOffer y UnmarkOffer con un almacén y una memoria en memoria.

Las pruebas de quitar la marca también están aquí: comparten almacén y memoria.
"""

from collections.abc import Sequence
from dataclasses import FrozenInstanceError, replace
from datetime import date

import pytest

from job_helper.application import (
    DomainError,
    MarkOffer,
    OfferMarkSummary,
    OfferMemory,
    OfferStore,
    UnmarkOffer,
)
from job_helper.domain import (
    AspectScore,
    MarkedOffer,
    Offer,
    OfferIdentity,
    OfferMark,
    OfferOrigin,
    OfferStatus,
    RubricAspect,
    SimilarOffer,
    StoredScore,
    TrackedOffer,
    domain_error,
)


def _tracked(
    key: int, offer_id: str, mark: OfferMark | None = None, **changes: object
) -> TrackedOffer:
    data = {
        "key": key,
        "identity": OfferIdentity(
            offer_id=offer_id,
            url=f"https://example.com/{key}",
            title=f"Puesto {key}",
            company=f"Empresa {key}",
            location=None,
        ),
        "origin": OfferOrigin.LOCAL,
        "status": OfferStatus.SCORED,
        "mark": mark,
        "first_seen": date(2026, 1, 10),
        "last_seen": date(2026, 2, 20),
        "description": "descripción",
        "score": StoredScore(
            aspects=(
                AspectScore(aspect=RubricAspect.STACK_FIT, score=80, reason="motivo"),
            ),
            total=80,
        ),
    }
    return TrackedOffer(**data | changes)


def _entry(offer_id: str, mark: OfferMark) -> MarkedOffer:
    """La oferta que la memoria guarda para `_tracked(1, offer_id)`."""
    return MarkedOffer(
        offer_id=offer_id,
        title="Puesto 1",
        company="Empresa 1",
        location=None,
        description="descripción",
        mark=mark,
    )


class FakeStore(OfferStore):
    """Devuelve `offers` y anota las lecturas y las escrituras."""

    def __init__(self, *offers: TrackedOffer, error: DomainError | None = None) -> None:
        self.offers = offers
        self._error = error
        self.loads = 0
        self.saves: list[tuple[TrackedOffer, ...]] = []
        self.mark_saves: list[tuple[int, OfferMark | None]] = []

    def load_tracked_offers(self) -> tuple[TrackedOffer, ...]:
        self.loads += 1
        if self._error:
            raise self._error
        return self.offers

    def save_tracked_offers(self, offers: Sequence[TrackedOffer]) -> None:
        self.saves.append(tuple(offers))
        changed = {item.key: item for item in offers}
        self.offers = tuple(changed.get(item.key, item) for item in self.offers)

    def save_offer_mark(self, key: int, mark: OfferMark | None) -> None:
        self.mark_saves.append((key, mark))
        self.offers = tuple(
            replace(item, mark=mark) if item.key == key else item
            for item in self.offers
        )


class FakeOfferMemory(OfferMemory):
    """Memoria en un diccionario; con `error`, cada operación lanza ese error."""

    def __init__(
        self,
        *,
        error: DomainError | None = None,
        entries: Sequence[MarkedOffer] = (),
    ) -> None:
        self._error = error
        self.entries: dict[str, MarkedOffer] = {item.offer_id: item for item in entries}
        self.calls: list[str] = []

    def _touch(self, call: str) -> None:
        self.calls.append(call)
        if self._error:
            raise self._error

    def remembered_marks(self) -> dict[str, OfferMark]:
        self._touch("marks")
        return {offer_id: item.mark for offer_id, item in self.entries.items()}

    def remember(self, offer: MarkedOffer) -> None:
        self._touch(f"remember {offer.offer_id}")
        self.entries[offer.offer_id] = offer

    def forget(self, offer_id: str) -> None:
        self._touch(f"forget {offer_id}")
        self.entries.pop(offer_id, None)

    def find_similar(self, offer: Offer, *, limit: int) -> tuple[SimilarOffer, ...]:
        self._touch("similar")
        return ()


def _mark(
    store: FakeStore, offer_id: str, memory: FakeOfferMemory | None = None
) -> OfferMarkSummary:
    memory = FakeOfferMemory() if memory is None else memory
    return MarkOffer(store=store, memory=memory).execute(
        offer_id=offer_id, mark="applied"
    )


def _unmark(
    store: FakeStore, offer_id: str, memory: FakeOfferMemory | None = None
) -> OfferMarkSummary:
    memory = FakeOfferMemory() if memory is None else memory
    return UnmarkOffer(store=store, memory=memory).execute(offer_id=offer_id)


def _summary(mark: str | None, *, memory_updated: bool = True) -> OfferMarkSummary:
    return OfferMarkSummary(
        offer_id="a",
        url="https://example.com/1",
        title="Puesto 1",
        company="Empresa 1",
        mark=mark,
        memory_updated=memory_updated,
    )


@pytest.mark.parametrize("mark", ["applied", "not_interested"])
def test_marks_offer(mark: str) -> None:
    target, other = _tracked(1, "a"), _tracked(2, "b")
    store = FakeStore(target, other)

    summary = MarkOffer(store=store, memory=FakeOfferMemory()).execute(
        offer_id="a", mark=mark
    )

    assert summary == _summary(mark)
    assert type(summary.mark) is str
    # Solo se guarda la marca de esa oferta, no la fila entera.
    assert store.mark_saves == [(1, OfferMark(mark))]
    assert store.saves == []
    assert store.offers[1] == other


def test_summary_is_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        _summary(None).mark = "applied"


def test_marking_again_replaces_mark() -> None:
    target = _tracked(1, "a", OfferMark.APPLIED, status=OfferStatus.REJECTED)
    store = FakeStore(target)

    summary = MarkOffer(store=store, memory=FakeOfferMemory()).execute(
        offer_id="a", mark="not_interested"
    )

    assert summary == _summary("not_interested")
    assert store.offers == (replace(target, mark=OfferMark.NOT_INTERESTED),)


def test_mark_remembers_offer() -> None:
    # Escenario 1
    store = FakeStore(_tracked(1, "a"))
    memory = FakeOfferMemory()

    summary = _mark(store, "a", memory)

    assert summary.memory_updated is True
    assert memory.entries == {"a": _entry("a", OfferMark.APPLIED)}


def test_mark_change_replaces_entry() -> None:
    # Escenario 2
    store = FakeStore(_tracked(1, "a", OfferMark.APPLIED))
    memory = FakeOfferMemory(entries=[_entry("a", OfferMark.APPLIED)])

    summary = MarkOffer(store=store, memory=memory).execute(
        offer_id="a", mark="not_interested"
    )

    assert summary.memory_updated is True
    assert memory.entries == {"a": _entry("a", OfferMark.NOT_INTERESTED)}
    assert memory.calls == ["remember a"]


def test_mark_saved_when_memory_unreachable() -> None:
    # Escenario 10
    store = FakeStore(_tracked(1, "a"))
    memory = FakeOfferMemory(error=domain_error("memory", "unreachable"))

    summary = _mark(store, "a", memory)

    assert summary.memory_updated is False
    assert store.mark_saves == [(1, OfferMark.APPLIED)]


def test_mark_other_memory_error_is_raised() -> None:
    # CB-07: solo la memoria que no responde se traduce; el resto sube.
    error = domain_error("store", "malformed")
    store = FakeStore(_tracked(1, "a"))

    with pytest.raises(DomainError) as raised:
        _mark(store, "a", FakeOfferMemory(error=error))

    assert raised.value is error


@pytest.mark.parametrize(
    "mark", [OfferMark.APPLIED, OfferMark.NOT_INTERESTED, None], ids=str
)
def test_unmarks_offer(mark: OfferMark | None) -> None:
    target = _tracked(1, "a", mark, status=OfferStatus.REJECTED)
    store = FakeStore(target)

    summary = _unmark(store, "a")

    assert summary == _summary(None)
    assert store.mark_saves == [(1, None)]
    assert store.saves == []


def test_unmark_forgets_offer() -> None:
    # Escenario 3
    store = FakeStore(_tracked(1, "a", OfferMark.APPLIED))
    memory = FakeOfferMemory(entries=[_entry("a", OfferMark.APPLIED)])

    summary = _unmark(store, "a", memory)

    assert summary.memory_updated is True
    assert "a" not in memory.entries
    assert memory.calls == ["forget a"]


def test_unmark_without_mark_does_not_call_memory() -> None:
    store = FakeStore(_tracked(1, "a"))
    memory = FakeOfferMemory()

    summary = _unmark(store, "a", memory)

    assert summary.memory_updated is True
    assert memory.calls == []


def test_unmark_saved_when_memory_unreachable() -> None:
    # Escenario 10
    store = FakeStore(_tracked(1, "a", OfferMark.APPLIED))
    memory = FakeOfferMemory(
        error=domain_error("memory", "unreachable"),
        entries=[_entry("a", OfferMark.APPLIED)],
    )

    summary = _unmark(store, "a", memory)

    assert summary.memory_updated is False
    assert store.mark_saves == [(1, None)]


@pytest.mark.parametrize("change", [_mark, _unmark], ids=["mark", "unmark"])
@pytest.mark.parametrize("offer_id", ["otra-oferta", ""], ids=["unknown", "empty"])
def test_unknown_offer_id(change, offer_id: str) -> None:
    store = FakeStore(_tracked(1, "a"))
    memory = FakeOfferMemory()

    with pytest.raises(DomainError) as raised:
        change(store, offer_id, memory)

    assert raised.value.code == "mark.unknown"
    assert raised.value.field == "offer_id"
    assert "otra-oferta" not in str(raised.value)
    assert store.saves == []
    assert store.mark_saves == []
    assert memory.calls == []


@pytest.mark.parametrize("mark", ["descartada", "", "Applied"])
def test_invalid_mark(mark: str) -> None:
    store = FakeStore(_tracked(1, "a"))

    with pytest.raises(DomainError) as raised:
        MarkOffer(store=store, memory=FakeOfferMemory()).execute(
            offer_id="a", mark=mark
        )

    assert raised.value.code == "mark.invalid"
    assert raised.value.field == "mark"
    if mark:
        assert mark not in str(raised.value)
    # La marca se comprueba antes de leer las guardadas.
    assert store.loads == 0
    assert store.saves == []
    assert store.mark_saves == []


@pytest.mark.parametrize("change", [_mark, _unmark], ids=["mark", "unmark"])
def test_offer_id_compares_as_text_and_takes_first_saved(change) -> None:
    first = _tracked(1, "Oferta  Única", OfferMark.NOT_INTERESTED)
    second = _tracked(2, "oferta unica", OfferMark.NOT_INTERESTED)
    store = FakeStore(first, second)

    summary = change(store, " OFERTA ÚNICA ")

    assert summary.offer_id == "Oferta  Única"
    assert [key for key, _ in store.mark_saves] == [1]
    assert store.offers[1] == second


def test_listing_saved_offers_uses_the_same_record_as_marking() -> None:
    store = FakeStore(
        _tracked(1, "Oferta única", OfferMark.APPLIED),
        _tracked(2, "oferta unica", OfferMark.NOT_INTERESTED),
        _tracked(3, "Otra oferta"),
    )
    memory = FakeOfferMemory()

    saved = MarkOffer(store=store, memory=memory).saved_offers()

    assert [(item.offer_id, item.mark) for item in saved] == [
        ("Otra oferta", None),
        ("Oferta única", "applied"),
    ]
    assert store.mark_saves == []
    assert memory.calls == []


@pytest.mark.parametrize("change", [_mark, _unmark], ids=["mark", "unmark"])
def test_store_error_is_raised(change) -> None:
    error = domain_error("store", "malformed")
    store = FakeStore(error=error)

    with pytest.raises(DomainError) as raised:
        change(store, "a")

    assert raised.value is error
    assert store.saves == []
    assert store.mark_saves == []
