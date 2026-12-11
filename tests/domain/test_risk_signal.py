"""Señales de riesgo de una página de LinkedIn."""

import pytest

from job_helper.domain import RiskSignal, detect_risk, is_telemetry_frame

FEED = "https://www.linkedin.com/jobs/search-results/?keywords=x"
TITLE = "(3) Empleos | LinkedIn"


def test_normal_page_has_no_signal() -> None:
    assert detect_risk(url=FEED, title=TITLE) is None


@pytest.mark.parametrize(
    ("url", "title", "signal"),
    [
        (
            "https://www.linkedin.com/checkpoint/challenge/x",
            TITLE,
            RiskSignal.CHECKPOINT,
        ),
        ("https://www.linkedin.com/jobs?uc=scraping", TITLE, RiskSignal.CAPTCHA),
        (FEED, "Security Verification | CAPTCHA", RiskSignal.CAPTCHA),
        (FEED, "LinkedIn Checkpoint", RiskSignal.CHECKPOINT),
        (FEED, "We've detected unusual activity", RiskSignal.UNUSUAL_ACTIVITY),
        (FEED, "Suspicious activity | LinkedIn", RiskSignal.UNUSUAL_ACTIVITY),
        (FEED, "Your account has been restricted", RiskSignal.RESTRICTED),
        (FEED, "Cuenta restringida | LinkedIn", RiskSignal.RESTRICTED),
        ("https://www.linkedin.com/login?x=1", TITLE, RiskSignal.SESSION_CLOSED),
        ("https://www.linkedin.com/uas/login", TITLE, RiskSignal.SESSION_CLOSED),
        ("https://www.linkedin.com/authwall?trk=x", TITLE, RiskSignal.SESSION_CLOSED),
        (FEED, "Sign In | LinkedIn", RiskSignal.SESSION_CLOSED),
        (FEED, "Inicia sesión | LinkedIn", RiskSignal.SESSION_CLOSED),
    ],
)
def test_url_and_title_markers(url: str, title: str, signal: RiskSignal) -> None:
    assert detect_risk(url=url, title=title) is signal


def test_url_markers_come_before_title_markers() -> None:
    signal = detect_risk(
        url="https://www.linkedin.com/checkpoint/x", title="Sign in | LinkedIn"
    )

    assert signal is RiskSignal.CHECKPOINT


@pytest.mark.parametrize(
    "frame",
    [
        "https://www.linkedin.com/checkpoint/frame",
        "https://challenge.example/captcha?x",
        "https://x.example/?uc=scraping",
        "HTTPS://X.EXAMPLE/CAPTCHA",
    ],
)
def test_visible_challenge_frame_stops(frame: str) -> None:
    assert detect_risk(url=FEED, title=TITLE, visible_frame_urls=[frame]) is (
        RiskSignal.CHALLENGE_FRAME
    )


@pytest.mark.parametrize(
    "frame",
    [
        "https://li.protechts.net/index.html?uc=scraping",
        "https://cs.ns1p.net/captcha",
        "https://merchantpool1.linkedin.com/checkpoint",
        "https://www.google.com/recaptcha/enterprise/anchor?k=1",
    ],
)
def test_telemetry_frames_never_stop(frame: str) -> None:
    assert is_telemetry_frame(frame)
    assert detect_risk(url=FEED, title=TITLE, visible_frame_urls=[frame]) is None


def test_frame_without_marker_does_not_stop() -> None:
    frames = ["https://www.linkedin.com/ads/frame", "about:blank"]

    assert detect_risk(url=FEED, title=TITLE, visible_frame_urls=frames) is None


def test_captcha_element_stops() -> None:
    assert detect_risk(url=FEED, title=TITLE, captcha_present=True) is (
        RiskSignal.CAPTCHA
    )


def test_signal_values_are_stable() -> None:
    assert [signal.value for signal in RiskSignal] == [
        "captcha",
        "checkpoint",
        "challenge_frame",
        "unusual_activity",
        "restricted",
        "session_closed",
    ]
