"""Tarjeta de resultados y regla de descarte antes de abrirla."""

from datetime import date

import pytest

from job_helper.domain import (
    DiscardReason,
    DomainError,
    Exclusions,
    OfferCard,
    OfferIdentity,
    OfferStatus,
    TrackedOffer,
    discard_reason,
)

URL = "https://www.linkedin.com/jobs/view/1/"


def _card(**changes: str | None) -> OfferCard:
    data: dict[str, str | None] = {
        "offer_id": "1",
        "url": URL,
        "title": "Puesto",
        "company": "Empresa",
        "location": "Madrid",
    }
    return OfferCard(**(data | changes))


def _exclusions(*title_words: str) -> Exclusions:
    return Exclusions(
        seniority=(),
        modalities=(),
        hybrid_outside_preferred_locations=False,
        salary_below_minimum=False,
        title_words=title_words,
        description_words=(),
        sectors=(),
        contract_types=(),
    )


def _tracked(identity: OfferIdentity) -> TrackedOffer:
    return TrackedOffer(
        key=1,
        identity=identity,
        status=OfferStatus.SEEN,
        mark=None,
        first_seen=date(2026, 3, 10),
        last_seen=date(2026, 3, 10),
        score=None,
    )


def test_offer_card_rejects_empty_required_fields() -> None:
    # Escenario 10
    for name in ("offer_id", "url", "title", "company"):
        for value in ("", "   "):
            with pytest.raises(DomainError) as raised:
                _card(**{name: value})

            assert raised.value.code == "offer.invalid", name
            assert raised.value.field == name


def test_offer_card_location_is_optional() -> None:
    card = OfferCard(offer_id="1", url=URL, title="Puesto", company="Empresa")

    assert card.location is None


def test_offer_card_identity_carries_the_card_data() -> None:
    card = _card()

    assert card.identity == OfferIdentity(
        offer_id="1", url=URL, title="Puesto", company="Empresa", location="Madrid"
    )


def test_discard_reason_is_none_for_a_new_card() -> None:
    assert discard_reason(_card(), _exclusions("Senior"), ()) is None


def test_title_word_discards_the_card() -> None:
    card = _card(title="Senior developer")

    assert discard_reason(card, _exclusions("senior"), ()) == DiscardReason.TITLE_WORD


def test_title_word_matches_with_accents_and_spaces() -> None:
    card = _card(title="  Desarrollador   Sénior  ")

    assert discard_reason(card, _exclusions("senior"), ()) == DiscardReason.TITLE_WORD


def test_title_word_inside_another_word_does_not_discard() -> None:
    # CB-02
    card = _card(title="Seniority manager")

    assert discard_reason(card, _exclusions("Senior"), ()) is None


def test_empty_title_words_discard_nothing_without_saved_offers() -> None:
    # CB-03
    card = _card(title="Senior")

    assert discard_reason(card, _exclusions(), ()) is None


def test_saved_offer_with_same_id_or_url_discards_the_card() -> None:
    card = _card()
    by_id = _tracked(
        OfferIdentity(offer_id="1", url="otra", title="x", company="y", location=None)
    )
    by_url = _tracked(
        OfferIdentity(offer_id="2", url=URL, title="x", company="y", location=None)
    )

    assert discard_reason(card, _exclusions(), (by_id,)) == DiscardReason.ALREADY_SAVED
    assert discard_reason(card, _exclusions(), (by_url,)) == DiscardReason.ALREADY_SAVED


def test_saved_offer_with_same_title_company_and_location_discards_the_card() -> None:
    card = _card(offer_id="1", url=URL)
    saved = _tracked(
        OfferIdentity(
            offer_id="9",
            url="https://www.linkedin.com/jobs/view/9/",
            title="puesto",
            company="EMPRESA",
            location="madrid",
        )
    )

    assert discard_reason(card, _exclusions(), (saved,)) == DiscardReason.ALREADY_SAVED


def test_card_without_location_is_not_the_same_as_a_saved_offer() -> None:
    # CB-04
    card = _card(offer_id="1", url=URL, location=None)
    saved = _tracked(
        OfferIdentity(
            offer_id="9",
            url="https://www.linkedin.com/jobs/view/9/",
            title="Puesto",
            company="Empresa",
            location=None,
        )
    )

    assert discard_reason(card, _exclusions(), (saved,)) is None


def test_title_word_is_checked_before_saved_offer() -> None:
    card = _card(title="Senior")
    saved = _tracked(card.identity)

    assert discard_reason(card, _exclusions("senior"), (saved,)) == (
        DiscardReason.TITLE_WORD
    )
