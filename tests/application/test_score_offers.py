"""La puntuación sin almacenamiento da un resultado estable."""

from fakes import FakeSources
from support import make_criteria, make_offer

from job_helper.application import ScoreOffers


def test_shortlist_is_limited_stable_and_deterministic() -> None:
    events: list[str] = []
    sources = FakeSources(events, make_criteria(**{"limits.fit_threshold": 0}))
    sources.offers = tuple(make_offer(str(number)) for number in range(7))
    use_case = ScoreOffers(profiles=sources, criteria=sources, offers=sources)

    result = use_case.execute()

    assert events == ["profile", "criteria", "offers"]
    assert [offer.offer_id for offer in result.best] == ["0", "1", "2", "3", "4"]
    assert all(
        type(item.total) is int and len(item.aspects) == 6 for item in result.best
    )
    assert all(aspect.reason for item in result.best for aspect in item.aspects)
    assert result == use_case.execute()
