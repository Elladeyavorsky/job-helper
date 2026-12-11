"""Señales de confianza y tamaño de empresa: paridad con venturars/job-helper."""

from pathlib import Path

import pytest

from job_helper.domain import (
    CompanyDetails,
    CompanyTrustSignal,
    company_details,
    company_details_in_text,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "linkedin"
S = CompanyTrustSignal


def test_fixture_detail_signals_outside_description_and_hiring_team() -> None:
    details = company_details((FIXTURES / "job_detail.html").read_text())

    # «consultora» y «5000 empleados» van en la descripción y no cuentan; la
    # agencia va en el equipo de contratación y tampoco; lo oculto no cuenta.
    assert details == CompanyDetails(
        trust_signals=(S.VERIFIED_PAGE, S.EMPLOYEE_COUNT, S.COMPANY_AGE, S.REPOST),
        size=(51, 200),
    )


def test_fixture_detail_without_signals() -> None:
    html = (FIXTURES / "job_detail_no_signals.html").read_text()

    assert company_details(html) == CompanyDetails()


@pytest.mark.parametrize(
    ("text", "signal"),
    [
        ("Página verificada", S.VERIFIED_PAGE),
        ("Verified page", S.VERIFIED_PAGE),
        ("11-50 empleados", S.EMPLOYEE_COUNT),
        ("Fundada en 1999", S.COMPANY_AGE),
        ("Agencia de selección de talento", S.RECRUITMENT_AGENCY_OR_CONSULTANCY),
        ("Somos una consultora", S.RECRUITMENT_AGENCY_OR_CONSULTANCY),
        ("Republicada hace 3 días", S.REPOST),
        ("Reposted 2 days ago", S.REPOST),
    ],
)
def test_each_signal_alone(text: str, signal: CompanyTrustSignal) -> None:
    assert company_details_in_text(text).trust_signals == (signal,)


def test_all_signals_in_their_order() -> None:
    text = "reposted · consultora · Fundada en 2001 · 5 empleados · verified"

    assert company_details_in_text(text).trust_signals == tuple(CompanyTrustSignal)


@pytest.mark.parametrize(
    ("text", "size"),
    [
        ("11-50 empleados", (11, 50)),
        ("1.001-5.000 empleados", (1001, 5000)),
        ("10.001+ empleados", None),
        ("5 empleados", (5, 5)),
        ("2,500 empleados", (2500, 2500)),
        ("51 – 200 empleados", (51, 200)),
        ("51 - 200 EMPLEADOS", (51, 200)),
        ("sin datos", None),
        ("empleadosx 5", None),
        ("11-50 empleados y luego 201-500 empleados", (11, 50)),
    ],
)
def test_company_size_formats(text: str, size: tuple[int, int] | None) -> None:
    assert company_details_in_text(text).size == size


def test_founded_needs_four_digits_and_a_word_boundary() -> None:
    assert company_details_in_text("Fundada en 20155").trust_signals == ()
    assert company_details_in_text("refundada en 2015").trust_signals == ()


def test_signal_words_inside_other_words_do_not_count() -> None:
    assert company_details_in_text("consultoras inverificadas").trust_signals == ()


def test_english_section_headings_are_skipped_too() -> None:
    html = (
        "<h2>About the job</h2><p>consultora</p>"
        "<h2>Meet the hiring team</h2><p>verified</p>"
        "<h2>About the company</h2><p>Fundada en 2001</p>"
    )

    assert company_details(html).trust_signals == (S.COMPANY_AGE,)


def test_role_heading_counts_as_heading() -> None:
    html = '<div role="heading">Descripción</div><p>consultora</p><h2>Otra</h2><p>x</p>'

    assert company_details(html).trust_signals == ()


def test_empty_html() -> None:
    assert company_details("") == CompanyDetails()
