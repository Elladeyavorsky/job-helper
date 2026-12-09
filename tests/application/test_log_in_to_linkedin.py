"""Caso de uso LogInToLinkedIn con una sesión simulada."""

from job_helper.application import LogInToLinkedIn


class FakeSession:
    def __init__(self) -> None:
        self.log_in_calls = 0
        self.check_calls = 0

    def log_in(self) -> None:
        self.log_in_calls += 1

    def check(self) -> None:
        self.check_calls += 1


def test_execute_calls_log_in() -> None:
    session = FakeSession()

    LogInToLinkedIn(session=session).execute()

    assert session.log_in_calls == 1


def test_execute_does_not_check_the_session() -> None:
    session = FakeSession()

    LogInToLinkedIn(session=session).execute()

    assert session.check_calls == 0
