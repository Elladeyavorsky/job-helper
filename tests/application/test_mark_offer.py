"""Casos de uso MarkOffer y UnmarkOffer con un almacén en memoria."""

from collections.abc import Sequence
from dataclasses import FrozenInstanceError, replace
from datetime import date

import pytest

from job_helper.application import (
    DomainError,
    MarkOffer,
    OfferMarkSummary,
    OfferStore,
    UnmarkOffer,
)
from job_helper.domain import (
    AspectScore,
    OfferIdentity,
    OfferMark,
    OfferStatus,
    RubricAspect,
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
        "status": OfferStatus.SCORED,
        "mark": mark,
        "first_seen": date(2026, 1, 10),
        "last_seen": date(2026, 2, 20),
        "score": StoredScore(
            aspects=(
                AspectScore(aspect=RubricAspect.ROLE_FIT, score=80, reason="motivo"),
            ),
            total=80.0,
            fingerprint="huella",
        ),
    }
    return TrackedOffer(**data | changes)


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


def _mark(store: FakeStore, offer_id: str) -> OfferMarkSummary:
    return MarkOffer(store=store).execute(offer_id=offer_id, mark="applied")


def _unmark(store: FakeStore, offer_id: str) -> OfferMarkSummary:
    return UnmarkOffer(store=store).execute(offer_id=offer_id)


def _summary(mark: str | None) -> OfferMarkSummary:
    return OfferMarkSummary(
        offer_id="a",
        url="https://example.com/1",
        title="Puesto 1",
        company="Empresa 1",
        mark=mark,
    )


@pytest.mark.parametrize("mark", ["applied", "not_interested"])
def test_marks_offer(mark: str) -> None:
    target, other = _tracked(1, "a"), _tracked(2, "b")
    store = FakeStore(target, other)

    summary = MarkOffer(store=store).execute(offer_id="a", mark=mark)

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

    summary = MarkOffer(store=store).execute(offer_id="a", mark="not_interested")

    assert summary == _summary("not_interested")
    assert store.offers == (replace(target, mark=OfferMark.NOT_INTERESTED),)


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


@pytest.mark.parametrize("change", [_mark, _unmark], ids=["mark", "unmark"])
@pytest.mark.parametrize("offer_id", ["otra-oferta", ""], ids=["unknown", "empty"])
def test_unknown_offer_id(change, offer_id: str) -> None:
    store = FakeStore(_tracked(1, "a"))

    with pytest.raises(DomainError) as raised:
        change(store, offer_id)

    assert raised.value.code == "mark.unknown"
    assert raised.value.field == "offer_id"
    assert "otra-oferta" not in str(raised.value)
    assert store.saves == []
    assert store.mark_saves == []


@pytest.mark.parametrize("mark", ["descartada", "", "Applied"])
def test_invalid_mark(mark: str) -> None:
    store = FakeStore(_tracked(1, "a"))

    with pytest.raises(DomainError) as raised:
        MarkOffer(store=store).execute(offer_id="a", mark=mark)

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


@pytest.mark.parametrize("change", [_mark, _unmark], ids=["mark", "unmark"])
def test_store_error_is_raised(change) -> None:
    error = domain_error("store", "malformed")
    store = FakeStore(error=error)

    with pytest.raises(DomainError) as raised:
        change(store, "a")

    assert raised.value is error
    assert store.saves == []
    assert store.mark_saves == []
