"""Selección de ofertas contra los criterios."""

from dataclasses import replace

import pytest
from support import make_criteria, make_offer

from job_helper.domain import (
    Criteria,
    Modality,
    Offer,
    OfferMark,
    OfferSelection,
    RejectionReason,
    SalaryPreference,
    select_offers,
)
from job_helper.domain.offer_selection import exclusion_rejections, offer_rejections

CRITERIA = make_criteria(
    **{
        "preferences.locations": ("Madrid",),
        "preferences.salary": SalaryPreference(minimum=30000, desired=40000),
        "exclusions.seniority": ("director",),
        "exclusions.modalities": (Modality.ONSITE,),
        "exclusions.title_words": ("Java",),
        "exclusions.description_words": ("atención telefónica",),
        "exclusions.sectors": ("apuestas",),
        "exclusions.contract_types": ("prácticas",),
    }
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
        "title_word",
        "description_word",
        "technology",
        "seniority",
        "company",
        "sector",
        "contract_type",
        "language",
        "modality",
        "outside_location",
        "salary",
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
            _offer("presencial", modality=Modality.ONSITE, location="Madrid"),
            _offer("remota", modality=Modality.REMOTE),
        ],
        CRITERIA,
    )

    assert _reasons(selection) == {"presencial": [("modality", "onsite")]}
    assert _accepted(selection) == ["remota"]


def test_outside_location_covers_hybrid_and_onsite() -> None:
    criteria = _exclusions(modalities=())
    offers = [
        _offer("dentro", modality=Modality.HYBRID, location="MADRID, España"),
        _offer("fuera", modality=Modality.HYBRID, location="Villaejemplo"),
        _offer("pegada", modality=Modality.HYBRID, location="Madridejos"),
        _offer("presencial-fuera", modality=Modality.ONSITE, location="Villaejemplo"),
        _offer("presencial-dentro", modality=Modality.ONSITE, location="Madrid"),
        # Sin lugar no se puede saber si está en uno preferido: se excluye,
        # como en venturars.
        _offer("sin-lugar", modality=Modality.HYBRID),
        _offer("remota", modality=Modality.REMOTE, location="Villaejemplo"),
        _offer("sin-modalidad", location="Villaejemplo"),
    ]

    selection = select_offers(offers, criteria)

    assert _reasons(selection) == {
        "fuera": [("outside_location", None)],
        "pegada": [("outside_location", None)],
        "presencial-fuera": [("outside_location", None)],
        "sin-lugar": [("outside_location", None)],
    }
    assert _accepted(selection) == [
        "dentro",
        "presencial-dentro",
        "remota",
        "sin-modalidad",
    ]

    disabled = select_offers(
        offers, _exclusions(modalities=(), outside_preferred_locations=False)
    )

    assert disabled.accepted == tuple(offers)


def test_outside_location_without_preferred_places() -> None:
    criteria = make_criteria(**{"preferences.locations": ()})

    selection = select_offers(
        [_offer("con-lugar", modality=Modality.HYBRID, location="Madrid")], criteria
    )

    assert _reasons(selection) == {"con-lugar": [("outside_location", None)]}


def test_configured_remote_locations_can_filter_remote_offers() -> None:
    criteria = make_criteria(
        **{
            "preferences.locations": ("Barcelona",),
            "preferences.remote_locations": ("Europe",),
            "exclusions.require_known_modality": True,
        }
    )
    selection = select_offers(
        [
            make_offer("spain", location="Madrid, España"),
            make_offer("outside", location="United States"),
            make_offer("unknown", location="Barcelona", modality=None),
            make_offer("hybrid", location="Madrid, España", modality=Modality.HYBRID),
        ],
        criteria,
    )

    assert _accepted(selection) == ["spain"]
    assert _reasons(selection) == {
        "outside": [("outside_location", None)],
        "unknown": [("modality", "no publicada")],
        "hybrid": [("outside_location", None)],
    }


def test_technology_in_title_or_description() -> None:
    criteria = _exclusions(technologies=("cobol",))

    selection = select_offers(
        [
            _offer("titulo", title="COBOL dev"),
            _offer("texto", description="Mantenimiento en Cobol"),
            _offer("nada", description="Python"),
        ],
        criteria,
    )

    assert _reasons(selection) == {
        "titulo": [("technology", "cobol")],
        "texto": [("technology", "cobol")],
    }


def test_excluded_company() -> None:
    criteria = _exclusions(companies=("Ejemplo Selección",))

    selection = select_offers(
        [_offer("x", company="EJEMPLO seleccion S.A."), _offer("y")], criteria
    )

    assert _reasons(selection) == {"x": [("company", "Ejemplo Selección")]}


def test_language_named_in_the_text() -> None:
    selection = select_offers(
        [
            _offer("titulo", title="Dev con alemán"),
            _offer("texto", description="Se requiere French"),
            _offer("aceptado", description="Inglés B2"),
        ],
        CRITERIA,
    )

    assert _reasons(selection) == {
        "titulo": [("language", "alemán")],
        "texto": [("language", "francés")],
    }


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
            _offer("a", required_languages=("Inglés",)),
            _offer("b", required_languages=("alemán",)),
            _offer("c"),
            _offer("d", required_languages=("Francés", " INGLES ", "Alemán")),
            _offer("e", required_languages=("inglés B2",)),
        ],
        CRITERIA,
    )

    assert _reasons(selection) == {
        "b": [("language", "alemán")],
        "d": [("language", "Francés"), ("language", "Alemán")],
        "e": [("language", "inglés B2")],
    }
    assert _accepted(selection) == ["a", "c"]


def test_missing_data_keeps_offer() -> None:
    offer = _offer()

    assert select_offers([offer], CRITERIA).accepted == (offer,)


def test_empty_exclusions() -> None:
    criteria = _exclusions(
        seniority=(),
        modalities=(),
        outside_preferred_locations=False,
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


def test_all_reasons_in_venturars_order() -> None:
    criteria = _exclusions(
        seniority=("director", "senior"),
        modalities=(Modality.HYBRID,),
        title_words=("Java", "Becario"),
        description_words=("atención telefónica", "turnos"),
        technologies=("cobol",),
        companies=("Otra",),
        sectors=("apuestas", "juego"),
        contract_types=("prácticas", "temporal"),
    )
    offers = [
        _offer("original"),
        _offer(
            "original",
            company="Otra S.L.",
            title="Becario Java",
            description="Turnos de atención telefónica en Cobol; alemán",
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
        ("title_word", "Java"),
        ("title_word", "Becario"),
        ("description_word", "atención telefónica"),
        ("description_word", "turnos"),
        ("technology", "cobol"),
        ("seniority", "director"),
        ("seniority", "senior"),
        ("company", "Otra"),
        ("sector", "apuestas"),
        ("sector", "juego"),
        ("contract_type", "prácticas"),
        ("contract_type", "temporal"),
        ("language", "alemán"),
        ("language", "alemán"),
        ("language", "francés"),
        ("modality", "hybrid"),
        ("outside_location", None),
        ("salary", None),
    ]


def test_exclusion_rejections_are_public_for_linkedin_offers() -> None:
    offer = make_offer(title="Java dev")

    assert [r.reason for r in exclusion_rejections(offer, CRITERIA)] == [
        RejectionReason.TITLE_WORD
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
