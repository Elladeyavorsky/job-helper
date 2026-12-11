"""Modelo de oferta."""

from dataclasses import FrozenInstanceError, replace

import pytest

from job_helper.domain import DomainError, Offer, OfferIdentity, same_identity

REQUIRED = {
    "offer_id": "1",
    "url": "https://example.com/1",
    "title": "Puesto",
    "company": "Empresa",
    "description": "",
}


def _assert_rejected(changes: dict, code: str, field: str) -> None:
    with pytest.raises(DomainError) as raised:
        Offer(**REQUIRED | changes)

    assert raised.value.code == code
    assert raised.value.field == field


def test_offer_with_required_data_only() -> None:
    offer = Offer(**REQUIRED)

    for name in (
        "location",
        "modality",
        "seniority",
        "salary_min",
        "salary_max",
        "contract_type",
        "sector",
    ):
        assert getattr(offer, name) is None, name
    assert offer.required_languages == ()


@pytest.mark.parametrize("value", ["", "   "])
@pytest.mark.parametrize("field", ["offer_id", "url", "title", "company"])
def test_required_text_cannot_be_empty(field: str, value: str) -> None:
    _assert_rejected({field: value}, "offer.invalid", field)


@pytest.mark.parametrize("field", ["salary_min", "salary_max"])
def test_published_salary_cannot_be_negative(field: str) -> None:
    _assert_rejected({field: -1}, "offer.invalid", field)


def test_salary_minimum_cannot_exceed_maximum() -> None:
    _assert_rejected(
        {"salary_min": 2000, "salary_max": 1000}, "offer.order", "salary_min"
    )


@pytest.mark.parametrize(
    "salary",
    [
        {"salary_min": 1000},
        {"salary_max": 1000},
        {"salary_min": 0, "salary_max": 0},
    ],
)
def test_valid_published_salary(salary: dict) -> None:
    Offer(**REQUIRED | salary)


@pytest.mark.parametrize("location", [None, "Madrid"])
def test_identity_has_the_basic_data(location: str | None) -> None:
    offer = Offer(**REQUIRED, location=location)

    assert offer.identity == OfferIdentity(
        offer_id="1",
        url="https://example.com/1",
        title="Puesto",
        company="Empresa",
        location=location,
    )


IDENTITY = OfferIdentity(
    offer_id="a",
    url="https://example.com/a",
    title="Puesto",
    company="Empresa",
    location="Madrid",
)
OTHER = OfferIdentity(
    offer_id="b",
    url="https://example.com/b",
    title="Otro puesto",
    company="Otra",
    location="Villaejemplo",
)


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, False),
        ({"offer_id": " A "}, True),
        ({"url": "HTTPS://EXAMPLE.COM/a "}, True),
        ({"title": " PUESTO", "company": "empresa", "location": "madrid"}, True),
        ({"title": "Puesto", "company": "Empresa"}, False),
        ({"title": "Puesto", "location": "Madrid"}, False),
        ({"company": "Empresa", "location": "Madrid"}, False),
        ({"title": "Puesto", "company": "Empresa", "location": None}, False),
    ],
)
def test_same_identity(changes: dict, expected: bool) -> None:
    other = replace(OTHER, **changes)

    assert same_identity(IDENTITY, other) is expected
    assert same_identity(other, IDENTITY) is expected


def test_offer_is_immutable() -> None:
    offer = Offer(**REQUIRED)

    with pytest.raises(FrozenInstanceError):
        offer.title = "Otro"


def test_company_data_is_optional() -> None:
    offer = Offer(**REQUIRED)

    assert offer.company_trust_signals == ()
    assert offer.company_size is None


@pytest.mark.parametrize("size", [(-1, 5), (10, 5)])
def test_company_size_must_be_an_ordered_range(size: tuple[int, int]) -> None:
    _assert_rejected({"company_size": size}, "offer.invalid", "company_size")
