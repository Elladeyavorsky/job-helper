"""Puertos en memoria para probar la aplicación de extremo a extremo."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime

from support import CRITERIA, PROFILE, TODAY, make_offer

from job_helper.domain import (
    ActivityEntry,
    Criteria,
    DomainError,
    MarkedOffer,
    Offer,
    OfferCard,
    OfferMark,
    Profile,
    RiskSignal,
    SearchQuery,
    SimilarOffer,
    TrackedOffer,
    known_linkedin_ids,
)

NOW = datetime.combine(TODAY, datetime.min.time())


class FakeSources:
    def __init__(self, events: list[str], criteria: Criteria = CRITERIA) -> None:
        self.events = events
        self.criteria = criteria
        self.offers: tuple[Offer, ...] = ()

    def load_profile(self) -> Profile:
        self.events.append("profile")
        return PROFILE

    def load_criteria(self) -> Criteria:
        self.events.append("criteria")
        return self.criteria

    def load_offers(self) -> tuple[Offer, ...]:
        self.events.append("offers")
        return self.offers


class FakeSession:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def check(self) -> None:
        self.events.append("session")


class FakeBoard:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.results: list[tuple[OfferCard, ...] | DomainError] = []
        self.details: dict[str, Offer | DomainError] = {}

    @contextmanager
    def open_reading(self) -> Iterator["FakeBoard"]:
        self.events.append("board")
        yield self

    def search(self, query: SearchQuery) -> tuple[OfferCard, ...]:
        self.events.append("search")
        result = self.results.pop(0) if self.results else ()
        if isinstance(result, DomainError):
            raise result
        return result

    def open_offer(self, card: OfferCard) -> Offer:
        self.events.append(f"open {card.offer_id}")
        result = self.details.get(card.offer_id, make_offer(card.offer_id))
        if isinstance(result, DomainError):
            raise result
        return result


class FakeStore:
    def __init__(self, events: list[str], *offers: TrackedOffer) -> None:
        self.events = events
        self.offers = list(offers)
        self.writes: list[tuple[TrackedOffer, ...]] = []
        self.error: Exception | None = None

    def load_tracked_offers(self) -> tuple[TrackedOffer, ...]:
        return tuple(self.offers)

    def load_known_linkedin_ids(self) -> frozenset[str]:
        return known_linkedin_ids(self.offers)

    def save_tracked_offers(self, offers: Sequence[TrackedOffer]) -> None:
        self.events.append("save")
        if self.error is not None:
            raise self.error
        self.writes.append(tuple(offers))
        for offer in offers:
            if offer.key is None:
                key = max((item.key or 0 for item in self.offers), default=0) + 1
                self.offers.append(replace(offer, key=key))
            else:
                index = next(
                    i for i, item in enumerate(self.offers) if item.key == offer.key
                )
                self.offers[index] = offer


class FakeLog:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.entries: list[ActivityEntry] = []

    def load_entries(self) -> tuple[ActivityEntry, ...]:
        return tuple(self.entries)

    def append_entry(self, entry: ActivityEntry) -> None:
        self.entries.append(entry)
        self.events.append(entry.reason.value if entry.reason else entry.event.value)


class FakeBlocker:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.blocked = False
        self.details: tuple[RiskSignal, datetime, str] | None = None

    def is_blocked(self) -> bool:
        self.events.append("is_blocked")
        return self.blocked

    def block(self, *, signal: RiskSignal, at: datetime, url: str) -> None:
        self.events.append("block")
        self.blocked = True
        self.details = (signal, at, url)


class FakeMemory:
    def __init__(self) -> None:
        self.marks: dict[str, OfferMark] = {}
        self.lookups: list[str] = []
        self.similar: tuple[SimilarOffer, ...] = ()
        self.error: DomainError | None = None

    def remembered_marks(self) -> dict[str, OfferMark]:
        if self.error is not None:
            raise self.error
        return self.marks

    def remember(self, offer: MarkedOffer) -> None:
        self.marks[offer.offer_id] = offer.mark

    def forget(self, offer_id: str) -> None:
        del self.marks[offer_id]

    def find_similar(self, offer: Offer, *, limit: int) -> tuple[SimilarOffer, ...]:
        self.lookups.append(offer.offer_id)
        return self.similar[:limit]
