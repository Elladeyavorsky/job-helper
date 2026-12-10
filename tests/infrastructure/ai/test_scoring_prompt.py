"""Petición al modelo: qué datos lleva y cuáles deja fuera."""

import re
from dataclasses import replace

import pytest
from langchain_core.messages import HumanMessage, SystemMessage

from job_helper.domain import (
    Criteria,
    Exclusions,
    Limits,
    Modality,
    ModelGuidance,
    Offer,
    OfferMark,
    Preferences,
    Profile,
    Rubric,
    RubricAspect,
    SalaryPreference,
    ScoringRules,
    Search,
    SimilarOffer,
)
from job_helper.infrastructure.ai.scoring_prompt import build_scoring_messages

PROFILE = Profile(
    summary="perfil-resumen",
    experience="perfil-experiencia",
    education="perfil-formacion",
    stack_mastered="perfil-dominado",
    stack_learning="perfil-aprendiendo",
    languages="perfil-idiomas",
    looking_for="perfil-busco",
    not_wanted="perfil-no-quiero",
    ideal_offer_examples="perfil-ideales",
    rejected_offer_examples="perfil-rechazadas",
)
OFFER = Offer(
    offer_id="oferta-1",
    url="https://example.com/oferta-1",
    title="oferta-titulo",
    company="oferta-empresa",
    description="oferta-descripcion",
    location="oferta-lugar",
)


def _criteria(*, missing_data_does_not_penalize: bool = True) -> Criteria:
    return Criteria(
        searches=(
            Search(
                roles=("rol",),
                locations=("lugar",),
                modality=Modality.REMOTE,
                posted_within="r86400",
            ),
        ),
        # El umbral y los pesos usan números que no aparecen en ningún otro dato.
        limits=Limits(
            max_searches=1,
            max_offers_opened=1,
            max_offers_opened_per_day=1,
            fit_threshold=73,
        ),
        preferences=Preferences(
            levels=("pref-nivel",),
            modalities=(Modality.REMOTE,),
            hybrid_locations=("pref-lugar",),
            salary=SalaryPreference(minimum=30000, desired=(35000, 40000)),
            company_types=("pref-empresa",),
            prefers_own_product=True,
            sectors=("pref-sector",),
            contract_preferred="pref-contrato",
            contract_accepted=("pref-aceptado",),
        ),
        exclusions=Exclusions(
            seniority=(),
            modalities=(),
            hybrid_outside_preferred_locations=False,
            salary_below_minimum=True,
            title_words=(),
            description_words=(),
            sectors=(),
            contract_types=(),
        ),
        accepted_languages=("español",),
        model_guidance=ModelGuidance(penalize=("matiz-uno", "matiz-dos")),
        rubric=Rubric(
            role_fit=37,
            stack_fit=23,
            seniority=13,
            modality_and_location=11,
            salary=9,
            company_and_sector=7,
        ),
        rules=ScoringRules(
            missing_data_does_not_penalize=missing_data_does_not_penalize
        ),
    )


def _text(criteria: Criteria) -> str:
    messages = build_scoring_messages(offer=OFFER, profile=PROFILE, criteria=criteria)
    return "\n".join(message.content for message in messages)


def test_messages_contain_inputs() -> None:
    # Escenario 14
    system, user = build_scoring_messages(
        offer=OFFER, profile=PROFILE, criteria=_criteria()
    )

    assert isinstance(system, SystemMessage)
    assert isinstance(user, HumanMessage)
    for aspect in RubricAspect:
        assert aspect.value in system.content
    for value in (
        *vars(PROFILE).values(),
        "oferta-titulo",
        "oferta-empresa",
        "oferta-descripcion",
        "oferta-lugar",
        "pref-nivel",
        "remote",
        "pref-lugar",
        "30000",
        "35000",
        "40000",
        "pref-empresa",
        "pref-sector",
        "pref-contrato",
        "pref-aceptado",
        "matiz-uno",
        "matiz-dos",
    ):
        assert value in user.content


def _modalities_line(modalities: tuple[Modality, ...]) -> str:
    criteria = _criteria()
    preferences = replace(criteria.preferences, modalities=modalities)
    text = _text(replace(criteria, preferences=preferences))
    (line,) = [line for line in text.splitlines() if line.startswith("- Modalidades")]
    return line


@pytest.mark.parametrize(
    "modalities",
    [(Modality.HYBRID, Modality.REMOTE), (Modality.REMOTE, Modality.HYBRID)],
)
def test_modalities_are_numbered_by_preference(
    modalities: tuple[Modality, ...],
) -> None:
    # Escenario 2 y RF-02 de la revisión
    label, value = _modalities_line(modalities).split(": ", 1)

    assert "de más a menos preferida" in label
    first, second = (modality.value for modality in modalities)
    assert re.findall(r"(\d+)\. (\w+)", value) == [("1", first), ("2", second)]


def test_no_modalities_means_no_preference() -> None:
    # RF-02
    assert _modalities_line(()).endswith(": sin preferencia")


def test_missing_data_rule_changes_the_request() -> None:
    assert _text(_criteria(missing_data_does_not_penalize=True)) != _text(
        _criteria(missing_data_does_not_penalize=False)
    )


def test_messages_leave_out_threshold() -> None:
    # RF-03: ni el umbral ni los pesos
    text = _text(_criteria())

    assert "fit_threshold" not in text
    for number in (73, 37, 23, 13, 11, 9, 7):
        assert not re.search(rf"\b{number}\b", text)


def test_searched_roles_are_sent_once() -> None:
    # Escenario 5, RF-03, RNF-03 y CB-03 de la revisión
    criteria = _criteria()
    searches = (
        Search(
            roles=("rol-zeta", "rol-beta"),
            locations=("busqueda-lugar-uno",),
            modality=Modality.ONSITE,
            posted_within="r604800",
        ),
        # Repite un rol y añade dos; el que solo cambia en mayúsculas es otro.
        Search(
            roles=("rol-zeta", "rol-alfa", "Rol-beta"),
            locations=("busqueda-lugar-dos",),
            modality=Modality.ONSITE,
            posted_within="r604800",
        ),
    )
    limits = replace(criteria.limits, max_searches=5)
    system, user = build_scoring_messages(
        offer=OFFER,
        profile=PROFILE,
        criteria=replace(criteria, searches=searches, limits=limits),
    )

    (line,) = [line for line in user.content.splitlines() if "rol-zeta" in line]
    _, value = line.split(": ", 1)
    assert value.split(", ") == ["rol-zeta", "rol-beta", "rol-alfa", "Rol-beta"]
    text = f"{system.content}\n{user.content}"
    assert text.count("rol-zeta") == 1
    for left_out in ("busqueda-lugar", Modality.ONSITE.value, "r604800"):
        assert left_out not in text

    # `role_fit` nombra esos roles además del perfil.
    (meaning,) = [
        line
        for line in system.content.splitlines()
        if line.startswith(f"- {RubricAspect.ROLE_FIT.value}:")
    ]
    assert "roles" in meaning
    assert "perfil" in meaning


SIMILAR = (
    SimilarOffer(
        offer_id="parecida-1",
        mark=OfferMark.APPLIED,
        title="parecida-titulo-uno",
        company="parecida-empresa-uno",
    ),
    SimilarOffer(
        offer_id="parecida-2",
        mark=OfferMark.NOT_INTERESTED,
        title="parecida-titulo-dos",
        company="parecida-empresa-dos",
    ),
    SimilarOffer(
        offer_id="parecida-3",
        mark=OfferMark.APPLIED,
        title="parecida-titulo-tres",
        company="parecida-empresa-tres",
    ),
)


def test_similar_offers_block() -> None:
    # Escenario 5 (lado del prompt): cada parecida lleva su marca, título y
    # empresa, y ninguna descripción llega al modelo.
    system, user = build_scoring_messages(
        offer=OFFER, profile=PROFILE, criteria=_criteria(), similar=SIMILAR
    )

    assert isinstance(system, SystemMessage)
    assert isinstance(user, HumanMessage)
    assert user.content.count("# Ofertas parecidas que la persona ya marcó") == 1
    block = user.content.split("# Ofertas parecidas que la persona ya marcó", 1)[1]
    block = block.split("# Oferta\n", 1)[0]
    lines = [line for line in block.splitlines() if line.startswith("- ")]
    assert lines == [
        "- applied (la persona se postuló): parecida-titulo-uno, parecida-empresa-uno",
        (
            "- not_interested (a la persona no le interesó): "
            "parecida-titulo-dos, parecida-empresa-dos"
        ),
        "- applied (la persona se postuló): parecida-titulo-tres, parecida-empresa-tres",
    ]
    assert "applied sube la nota" in block
    assert "parecida a una marcada como not_interested" in block
    assert "oferta-descripcion" in user.content
    assert "parecida-descripcion" not in user.content


def test_without_similar_messages_unchanged() -> None:
    # Escenario 6: sin parecidas, los mensajes son los de siempre, sin bloque
    # nuevo, y pasar una lista vacía no cambia nada.
    default = build_scoring_messages(offer=OFFER, profile=PROFILE, criteria=_criteria())
    empty = build_scoring_messages(
        offer=OFFER, profile=PROFILE, criteria=_criteria(), similar=()
    )

    assert [type(message) for message in empty] == [
        type(message) for message in default
    ]
    assert [message.content for message in empty] == [
        message.content for message in default
    ]
    for message in default:
        assert "Ofertas parecidas" not in message.content
        assert "applied sube la nota" not in message.content
