"""Selección de ofertas contra los criterios."""

from dataclasses import replace

import pytest

from job_helper.domain import (
    Criteria,
    Exclusions,
    Limits,
    Modality,
    ModelGuidance,
    Offer,
    OfferMark,
    OfferSelection,
    Preferences,
    RejectionReason,
    Rubric,
    SalaryPreference,
    ScoringRules,
    Search,
    select_offers,
)
from job_helper.domain.offer_selection import offer_rejections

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
        hybrid_locations=("Madrid",),
        salary=SalaryPreference(minimum=30000, desired=(35000, 40000)),
        company_types=(),
        prefers_own_product=True,
        sectors=(),
        contract_preferred="indefinido",
        contract_accepted=(),
    ),
    exclusions=Exclusions(
        seniority=("director",),
        modalities=(Modality.ONSITE,),
        hybrid_outside_preferred_locations=True,
        salary_below_minimum=True,
        title_words=("Java",),
        description_words=("atención telefónica",),
        sectors=("apuestas",),
        contract_types=("prácticas",),
    ),
    accepted_languages=("español", "inglés"),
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


def _offer(name: str = "1", /, **changes: object) -> Offer:
    """Oferta que solo repite a otra si se le piden los mismos datos."""
    data = {
        "offer_id": name,
        "url": f"https://example.com/{name}",
        "title": f"Puesto {name}",
        "company": "Empresa",
        "description": "",
    }
    return Offer(**data | changes)


def _exclusions(**changes: object) -> Criteria:
    return replace(CRITERIA, exclusions=replace(CRITERIA.exclusions, **changes))


def _reasons(selection: OfferSelection) -> dict[str, list[tuple[str, str | None]]]:
    return {
        rejected.offer.offer_id: [
            (rejection.reason.value, rejection.detail)
            for rejection in rejected.rejections
        ]
        for rejected in selection.rejected
    }


def _accepted(selection: OfferSelection) -> list[str]:
    return [offer.offer_id for offer in selection.accepted]


def test_reason_values_are_stable() -> None:
    assert [reason.value for reason in RejectionReason] == [
        "duplicate",
        "applied",
        "not_interested",
        "seniority",
        "modality",
        "hybrid_location",
        "salary",
        "title_word",
        "description_word",
        "sector",
        "contract_type",
        "language",
    ]


@pytest.mark.parametrize("mark", list(OfferMark))
def test_mark_reason_before_exclusions(mark: OfferMark) -> None:
    # CB-04
    offer = _offer(title="Java", sector="apuestas")

    rejections = offer_rejections(offer, previous=(), criteria=CRITERIA, mark=mark)

    assert [(r.reason.value, r.detail) for r in rejections] == [
        (mark.value, None),
        ("title_word", "Java"),
        ("sector", "apuestas"),
    ]


def test_duplicate_reason_before_mark() -> None:
    offer = _offer(title="Java")

    rejections = offer_rejections(
        offer, previous=(_offer(),), criteria=CRITERIA, mark=OfferMark.APPLIED
    )

    assert [r.reason.value for r in rejections] == [
        "duplicate",
        "applied",
        "title_word",
    ]


def test_offer_without_vetoed_data_is_accepted() -> None:
    offer = _offer(
        location="Madrid",
        modality=Modality.HYBRID,
        seniority="Senior",
        salary_min=32000,
        salary_max=40000,
        contract_type="Indefinido",
        sector="Salud",
        required_languages=("Español",),
        description="Equipo de producto",
    )

    selection = select_offers([offer], CRITERIA)

    assert selection.accepted == (offer,)
    assert selection.rejected == ()


def test_no_offers() -> None:
    assert select_offers([], CRITERIA) == OfferSelection(accepted=(), rejected=())


def test_each_group_keeps_the_input_order() -> None:
    offers = [
        _offer("d"),
        _offer("c", title="Java"),
        _offer("b"),
        _offer("a", title="Java"),
    ]

    selection = select_offers(offers, CRITERIA)

    assert selection.accepted == (offers[0], offers[2])
    assert [item.offer for item in selection.rejected] == [offers[1], offers[3]]


def test_title_word_matches_whole_word() -> None:
    selection = select_offers(
        [
            _offer("java", title="Java Developer"),
            _offer("js", title="JavaScript Developer"),
        ],
        CRITERIA,
    )

    assert _reasons(selection) == {"java": [("title_word", "Java")]}
    assert _accepted(selection) == ["js"]


def test_description_phrase_ignores_case_accents_and_spaces() -> None:
    offer = _offer(description="Incluye  ATENCION \n  Telefonica a clientes.")

    selection = select_offers([offer], CRITERIA)

    assert _reasons(selection) == {"1": [("description_word", "atención telefónica")]}


@pytest.mark.parametrize(
    ("field", "matching", "glued", "reason", "term"),
    [
        ("seniority", "Senior Director", "Subdirector", "seniority", "director"),
        (
            "sector",
            "Juego y APUESTAS online",
            "Multiapuestas",
            "sector",
            "apuestas",
        ),
        (
            "contract_type",
            "Contrato en practicas",
            "Prácticas2",
            "contract_type",
            "prácticas",
        ),
    ],
)
def test_field_contains_vetoed_term(
    field: str, matching: str, glued: str, reason: str, term: str
) -> None:
    selection = select_offers(
        [_offer("veta", **{field: matching}), _offer("pegado", **{field: glued})],
        CRITERIA,
    )

    assert _reasons(selection) == {"veta": [(reason, term)]}
    assert _accepted(selection) == ["pegado"]


def test_excluded_modality() -> None:
    selection = select_offers(
        [
            _offer("presencial", modality=Modality.ONSITE),
            _offer("remota", modality=Modality.REMOTE),
        ],
        CRITERIA,
    )

    assert _reasons(selection) == {"presencial": [("modality", "onsite")]}
    assert _accepted(selection) == ["remota"]


def test_hybrid_location() -> None:
    offers = [
        _offer("dentro", modality=Modality.HYBRID, location="MADRID, España"),
        _offer("fuera", modality=Modality.HYBRID, location="Villaejemplo"),
        _offer("pegada", modality=Modality.HYBRID, location="Madridejos"),
        _offer("sin-lugar", modality=Modality.HYBRID),
        _offer("remota", modality=Modality.REMOTE, location="Villaejemplo"),
        _offer("sin-modalidad", location="Villaejemplo"),
    ]

    selection = select_offers(offers, CRITERIA)

    assert _reasons(selection) == {
        "fuera": [("hybrid_location", None)],
        "pegada": [("hybrid_location", None)],
    }
    assert _accepted(selection) == ["dentro", "sin-lugar", "remota", "sin-modalidad"]

    disabled = select_offers(
        offers, _exclusions(hybrid_outside_preferred_locations=False)
    )

    assert disabled.accepted == tuple(offers)


def test_hybrid_location_without_preferred_cities() -> None:
    # CB-05: sin ciudades preferidas, toda híbrida con ubicación está fuera.
    criteria = replace(
        CRITERIA, preferences=replace(CRITERIA.preferences, hybrid_locations=())
    )

    selection = select_offers(
        [
            _offer("con-lugar", modality=Modality.HYBRID, location="Madrid"),
            _offer("sin-lugar", modality=Modality.HYBRID),
        ],
        criteria,
    )

    assert _reasons(selection) == {"con-lugar": [("hybrid_location", None)]}
    assert _accepted(selection) == ["sin-lugar"]


def test_salary_below_minimum() -> None:
    offers = [
        _offer("baja", salary_max=29999),
        _offer("justa", salary_max=30000),
        _offer("rango", salary_min=20000, salary_max=35000),
        _offer("solo-minimo", salary_min=20000),
    ]

    selection = select_offers(offers, CRITERIA)

    assert _reasons(selection) == {"baja": [("salary", None)]}
    assert _accepted(selection) == ["justa", "rango", "solo-minimo"]

    disabled = select_offers(offers, _exclusions(salary_below_minimum=False))

    assert disabled.accepted == tuple(offers)


def test_required_languages() -> None:
    selection = select_offers(
        [
            _offer("ingles", required_languages=("Inglés",)),
            _offer("aleman", required_languages=("alemán",)),
            _offer("ninguno"),
            _offer("varios", required_languages=("Francés", " INGLES ", "Alemán")),
            _offer("nivel", required_languages=("inglés B2",)),
        ],
        CRITERIA,
    )

    assert _reasons(selection) == {
        "aleman": [("language", "alemán")],
        "varios": [("language", "Francés"), ("language", "Alemán")],
        "nivel": [("language", "inglés B2")],
    }
    assert _accepted(selection) == ["ingles", "ninguno"]


def test_missing_data_keeps_offer() -> None:
    offer = _offer()

    assert select_offers([offer], CRITERIA).accepted == (offer,)


def test_empty_exclusions() -> None:
    criteria = _exclusions(
        seniority=(),
        modalities=(),
        title_words=(),
        description_words=(),
        sectors=(),
        contract_types=(),
    )
    offer = _offer(
        title="Java",
        description="atención telefónica",
        modality=Modality.ONSITE,
        seniority="director",
        sector="apuestas",
        contract_type="prácticas",
    )

    assert select_offers([offer], criteria).accepted == (offer,)


def test_all_reasons_in_order() -> None:
    criteria = _exclusions(
        seniority=("director", "senior"),
        modalities=(Modality.HYBRID,),
        title_words=("Java", "Becario"),
        description_words=("atención telefónica", "turnos"),
        sectors=("apuestas", "juego"),
        contract_types=("prácticas", "temporal"),
    )
    # Cada texto nombra sus términos al revés que los criterios.
    offers = [
        _offer("original"),
        _offer(
            "original",
            title="Becario Java",
            description="Turnos de atención telefónica",
            location="Villaejemplo",
            modality=Modality.HYBRID,
            seniority="Senior Director",
            salary_max=1000,
            contract_type="Temporal en prácticas",
            sector="Juego y apuestas",
            required_languages=("alemán", "inglés", "francés"),
        ),
    ]

    selection = select_offers(offers, criteria)

    assert selection.accepted == (offers[0],)
    assert [
        (rejection.reason.value, rejection.detail)
        for rejection in selection.rejected[0].rejections
    ] == [
        ("duplicate", "original"),
        ("seniority", "director"),
        ("seniority", "senior"),
        ("modality", "hybrid"),
        ("hybrid_location", None),
        ("salary", None),
        ("title_word", "Java"),
        ("title_word", "Becario"),
        ("description_word", "atención telefónica"),
        ("description_word", "turnos"),
        ("sector", "apuestas"),
        ("sector", "juego"),
        ("contract_type", "prácticas"),
        ("contract_type", "temporal"),
        ("language", "alemán"),
        ("language", "francés"),
    ]


FIRST = {
    "offer_id": "Ref-Á",
    "url": "https://example.com/oferta",
    "title": "Programación Python",
    "company": "Compañía Ejemplo",
    "location": "Villaejemplo",
}


@pytest.mark.parametrize(
    "repeated",
    [
        {"offer_id": " ref-a "},
        {"url": "HTTPS://EXAMPLE.COM/oferta "},
        {
            "title": "  programacion   PYTHON",
            "company": "compania  ejemplo",
            "location": "VILLAEJEMPLO ",
        },
    ],
    ids=["offer_id", "url", "title_company_location"],
)
def test_duplicates(repeated: dict) -> None:
    first = Offer(**FIRST, description="")
    second = _offer("2", **repeated)

    selection = select_offers([first, second], CRITERIA)

    assert selection.accepted == (first,)
    assert _reasons(selection) == {second.offer_id: [("duplicate", "Ref-Á")]}


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ({"location": "Madrid"}, {"location": "Villaejemplo"}),
        # CB-03: sin ubicación no hay regla de título y empresa.
        ({}, {}),
        ({"location": "Madrid"}, {}),
        ({}, {"location": "Madrid"}),
    ],
)
def test_same_title_and_company_is_not_duplicate(first: dict, second: dict) -> None:
    offers = [
        _offer("1", title="Puesto", **first),
        _offer("2", title="Puesto", **second),
    ]

    assert select_offers(offers, CRITERIA).accepted == tuple(offers)


def test_duplicates_keep_the_first_offer() -> None:
    # CB-04: la tercera coincide con las dos anteriores.
    offers = [
        _offer("a"),
        _offer("b", url="https://example.com/a"),
        _offer("c", url="https://example.com/a"),
    ]

    selection = select_offers(offers, CRITERIA)

    assert _accepted(selection) == ["a"]
    assert _reasons(selection) == {
        "b": [("duplicate", "a")],
        "c": [("duplicate", "a")],
    }


def test_duplicate_of_a_duplicate_names_the_first_it_matches() -> None:
    # CB-04: la tercera solo coincide con la segunda, que ya era duplicada.
    offers = [
        _offer("a"),
        _offer("b", url="https://example.com/a"),
        _offer("b", url="https://example.com/otra"),
    ]

    selection = select_offers(offers, CRITERIA)

    assert [item.rejections[0].detail for item in selection.rejected] == ["a", "b"]


def test_duplicate_of_an_excluded_offer() -> None:
    offers = [_offer("a", title="Java"), _offer("a")]

    selection = select_offers(offers, CRITERIA)

    assert selection.accepted == ()
    assert [
        [(r.reason.value, r.detail) for r in item.rejections]
        for item in selection.rejected
    ] == [[("title_word", "Java")], [("duplicate", "a")]]
