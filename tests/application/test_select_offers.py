"""Caso de uso SelectOffers con fuentes en memoria."""

from dataclasses import FrozenInstanceError, asdict

import pytest
from support import make_criteria

from job_helper.application import (
    CriteriaSource,
    DomainError,
    OfferSource,
    OfferSummary,
    RejectionSummary,
    SelectedOffers,
    SelectOffers,
)
from job_helper.domain import Criteria, Offer, domain_error

CRITERIA = make_criteria(**{"exclusions.title_words": ("Java",)})


def _offer(name: str, **changes: object) -> Offer:
    data = {
        "offer_id": name,
        "url": f"https://example.com/{name}",
        "title": f"Puesto {name}",
        "company": f"Empresa {name}",
        "description": f"Descripción {name}",
    }
    return Offer(**data | changes)


def _identification(name: str, title: str | None = None) -> dict[str, str]:
    return {
        "offer_id": name,
        "url": f"https://example.com/{name}",
        "title": title or f"Puesto {name}",
        "company": f"Empresa {name}",
    }


class FakeCriteriaSource(CriteriaSource):
    def __init__(self, calls: list[str], error: DomainError | None = None) -> None:
        self._calls = calls
        self._error = error

    def load_criteria(self) -> Criteria:
        self._calls.append("criteria")
        if self._error:
            raise self._error
        return CRITERIA


class FakeOfferSource(OfferSource):
    def __init__(
        self,
        calls: list[str],
        offers: tuple[Offer, ...] = (),
        error: DomainError | None = None,
    ) -> None:
        self._calls = calls
        self._offers = offers
        self._error = error

    def load_offers(self) -> tuple[Offer, ...]:
        self._calls.append("offers")
        if self._error:
            raise self._error
        return self._offers


def _execute(*offers: Offer) -> SelectedOffers:
    return SelectOffers(
        offers=FakeOfferSource([], offers), criteria=FakeCriteriaSource([])
    ).execute()


def test_returns_accepted_and_rejected_in_source_order() -> None:
    result = _execute(
        _offer("d"),
        _offer("c", title="Java", salary_max=1000, required_languages=("alemán",)),
        _offer("b", location="Villaejemplo", sector="Salud"),
        _offer("d"),
    )

    assert isinstance(result, SelectedOffers)
    # Solo la identificación y los motivos: ni descripción ni otros datos.
    assert asdict(result) == {
        "accepted": (
            _identification("d") | {"rejections": ()},
            _identification("b") | {"rejections": ()},
        ),
        "rejected": (
            _identification("c", "Java")
            | {
                "rejections": (
                    {"reason": "title_word", "detail": "Java"},
                    {"reason": "language", "detail": "alemán"},
                    {"reason": "salary", "detail": None},
                )
            },
            _identification("d")
            | {"rejections": ({"reason": "duplicate", "detail": "d"},)},
        ),
    }


def test_result_is_made_of_application_data() -> None:
    result = _execute(_offer("a"), _offer("b", title="Java"))

    (accepted,) = result.accepted
    (rejected,) = result.rejected
    (rejection,) = rejected.rejections

    assert type(accepted) is OfferSummary
    assert type(rejected) is OfferSummary
    assert type(rejection) is RejectionSummary
    # El código sale como texto, no como el enumerado del dominio.
    assert type(rejection.reason) is str


@pytest.mark.parametrize(
    ("data", "field"),
    [
        (SelectedOffers(accepted=(), rejected=()), "accepted"),
        (
            OfferSummary(offer_id="a", url="u", title="t", company="c", rejections=()),
            "title",
        ),
        (RejectionSummary(reason="salary", detail=None), "reason"),
    ],
)
def test_result_is_immutable(data: object, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(data, field, None)


def test_loads_criteria_before_offers() -> None:
    calls: list[str] = []
    use_case = SelectOffers(
        offers=FakeOfferSource(calls), criteria=FakeCriteriaSource(calls)
    )

    result = use_case.execute()

    assert result == SelectedOffers(accepted=(), rejected=())
    assert calls == ["criteria", "offers"]


def test_criteria_error_propagates_and_offers_are_not_loaded() -> None:
    calls: list[str] = []
    error = domain_error("criteria", "missing", source="criterios", field="limits")
    use_case = SelectOffers(
        offers=FakeOfferSource(calls), criteria=FakeCriteriaSource(calls, error)
    )

    with pytest.raises(DomainError) as raised:
        use_case.execute()

    assert raised.value is error
    assert calls == ["criteria"]


def test_offer_error_propagates() -> None:
    calls: list[str] = []
    error = domain_error("offer", "invalid", source="ofertas", field="[0].url")
    use_case = SelectOffers(
        offers=FakeOfferSource(calls, error=error), criteria=FakeCriteriaSource(calls)
    )

    with pytest.raises(DomainError) as raised:
        use_case.execute()

    assert raised.value is error
    assert calls == ["criteria", "offers"]
