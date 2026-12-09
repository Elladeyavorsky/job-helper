"""Caso de uso SelectOffers con fuentes en memoria."""

from dataclasses import FrozenInstanceError, asdict

import pytest

from job_helper.application import (
    CriteriaSource,
    DomainError,
    OfferSource,
    OfferSummary,
    RejectionSummary,
    SelectedOffers,
    SelectOffers,
)
from job_helper.domain import (
    Criteria,
    Exclusions,
    Limits,
    Modality,
    ModelGuidance,
    Offer,
    Preferences,
    Rubric,
    SalaryPreference,
    ScoringRules,
    Search,
    domain_error,
)

CRITERIA = Criteria(
    searches=(
        Search(
            roles=("rol",),
            locations=("lugar",),
            modality=Modality.REMOTE,
            posted_within="r86400",
        ),
    ),
    limits=Limits(
        max_searches=1,
        max_offers_opened=1,
        max_offers_opened_per_day=1,
        fit_threshold=70,
    ),
    preferences=Preferences(
        levels=(),
        modalities=(),
        hybrid_locations=(),
        salary=SalaryPreference(minimum=30000, desired=(35000, 40000)),
        company_types=(),
        prefers_own_product=True,
        sectors=(),
        contract_preferred="indefinido",
        contract_accepted=(),
    ),
    exclusions=Exclusions(
        seniority=(),
        modalities=(),
        hybrid_outside_preferred_locations=False,
        salary_below_minimum=True,
        title_words=("Java",),
        description_words=(),
        sectors=(),
        contract_types=(),
    ),
    accepted_languages=("español",),
    model_guidance=ModelGuidance(penalize=()),
    rubric=Rubric(
        role_fit=30,
        stack_fit=20,
        seniority=15,
        modality_and_location=10,
        salary=10,
        company_and_sector=15,
    ),
    rules=ScoringRules(missing_data_does_not_penalize=True),
)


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
                    {"reason": "salary", "detail": None},
                    {"reason": "title_word", "detail": "Java"},
                    {"reason": "language", "detail": "alemán"},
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
