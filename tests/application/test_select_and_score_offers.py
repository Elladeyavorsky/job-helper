"""Las ofertas locales se vuelven a puntuar y la memoria solo informa."""

import pytest
from fakes import FakeMemory, FakeSources, FakeStore
from support import TODAY, make_criteria, make_offer, make_tracked

from job_helper.application import SelectAndScoreOffers
from job_helper.domain import OfferMark, OfferOrigin, SimilarOffer, domain_error


@pytest.mark.parametrize("origin", [OfferOrigin.LOCAL, OfferOrigin.LEGACY])
def test_rescores_local_offer_unless_marked_in_any_origin(origin: OfferOrigin) -> None:
    events: list[str] = []
    sources = FakeSources(events, make_criteria(**{"limits.fit_threshold": 0}))
    sources.offers = (make_offer("a"), make_offer("b"))
    store = FakeStore(
        events,
        make_tracked("a", origin=origin),
        make_tracked("b", key=2, origin=origin, mark=OfferMark.NOT_INTERESTED),
    )
    use_case = SelectAndScoreOffers(
        profiles=sources,
        criteria=sources,
        offers=sources,
        store=store,
        memory=FakeMemory(),
        today=lambda: TODAY,
    )

    first = use_case.execute()
    second = use_case.execute()

    assert first == second
    assert first.best[0].offer_id == "a"
    assert first.rejected[0].rejections[0].reason == "not_interested"
    assert len(store.writes) == 2
    assert all(
        len(batch) == 1 and batch[0].origin is OfferOrigin.LOCAL
        for batch in store.writes
    )
    if origin is OfferOrigin.LEGACY:
        assert store.offers[0].origin is OfferOrigin.LEGACY


def test_memory_looks_up_only_shortlist_and_does_not_change_score() -> None:
    sources = FakeSources([], make_criteria(**{"limits.fit_threshold": 0}))
    sources.offers = tuple(make_offer(str(number)) for number in range(7))
    memory = FakeMemory()
    memory.similar = (
        SimilarOffer(
            offer_id="remembered",
            title="Puesto",
            company="Empresa",
            mark=OfferMark.APPLIED,
        ),
    )
    use_case = SelectAndScoreOffers(
        profiles=sources,
        criteria=sources,
        offers=sources,
        store=FakeStore([]),
        memory=memory,
        today=lambda: TODAY,
    )

    first = use_case.execute()
    assert memory.lookups == ["0", "1", "2", "3", "4"]
    assert first.best[0].similar[0].offer_id == "remembered"

    memory.error = domain_error("memory", "unreachable")
    second = use_case.execute()

    assert not second.memory_available
    assert second.best[0].similar == ()
    assert [item.total for item in first.best] == [item.total for item in second.best]
