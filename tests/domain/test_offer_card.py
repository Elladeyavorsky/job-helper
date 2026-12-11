"""Tarjeta de resultados y descartes antes de abrirla."""

from dataclasses import replace

import pytest
from support import EXCLUSIONS, make_card

from job_helper.domain import DomainError, RejectionReason, card_rejections


def _reasons(card, **exclusions) -> list[tuple[str, str | None]]:
    return [
        (item.reason.value, item.detail)
        for item in card_rejections(card, replace(EXCLUSIONS, **exclusions))
    ]


@pytest.mark.parametrize("field", ["offer_id", "url", "title", "company"])
def test_offer_card_rejects_empty_required_fields(field: str) -> None:
    with pytest.raises(DomainError) as raised:
        make_card(**{field: "  "})

    assert (raised.value.code, raised.value.field) == ("offer.invalid", field)


def test_offer_card_location_is_optional() -> None:
    assert make_card(location=None).location is None


def test_offer_card_identity_carries_the_card_data() -> None:
    card = make_card("7")

    assert card.identity.offer_id == "7"
    assert card.identity.url == card.url
    assert card.identity.location == "Villaejemplo"


def test_new_card_is_not_discarded() -> None:
    assert _reasons(make_card()) == []


def test_title_word_discards_the_card() -> None:
    card = make_card(title="Prácticas  Backend")

    assert _reasons(card, title_words=("practicas",)) == [("title_word", "practicas")]


def test_title_word_inside_another_word_does_not_discard() -> None:
    assert _reasons(make_card(title="JavaScript"), title_words=("Java",)) == []


def test_excluded_company_discards_the_card() -> None:
    card = make_card(company="Ejemplo Selección S.A.")

    assert _reasons(card, companies=("ejemplo seleccion",)) == [
        ("company", "ejemplo seleccion")
    ]


def test_technology_in_the_title_discards_the_card() -> None:
    card = make_card(title="COBOL Developer")

    assert _reasons(card, technologies=("cobol",)) == [("technology", "cobol")]


def test_seniority_in_the_title_discards_the_card() -> None:
    card = make_card(title="Senior Automation Engineer")
    assert _reasons(card, seniority=("senior",)) == [("seniority", "senior")]


def test_rules_in_order() -> None:
    card = make_card(title="Java cobol", company="Mala")

    assert [
        reason
        for reason, _ in _reasons(
            card, title_words=("java",), companies=("mala",), technologies=("cobol",)
        )
    ] == [
        RejectionReason.TITLE_WORD.value,
        RejectionReason.COMPANY.value,
        RejectionReason.TECHNOLOGY.value,
    ]
