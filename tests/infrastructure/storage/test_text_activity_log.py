"""Registro de actividad en un fichero de texto, siempre sobre `tmp_path`."""

import re
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from job_helper.application import (
    DomainError,
    LinkedInReading,
    OfferBoard,
    ReadLinkedInOffers,
)
from job_helper.domain import (
    ActivityEntry,
    ActivityEvent,
    Offer,
    OfferCard,
    SearchQuery,
    StopReason,
    domain_error,
    opened_offers_on,
)
from job_helper.infrastructure.storage import (
    FileRunBlocker,
    SqliteOfferStore,
    TextActivityLog,
    YamlCriteriaSource,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CRITERIA_EXAMPLE = REPOSITORY_ROOT / "criteria.example.yaml"
NOW = datetime(2026, 3, 10, 9, 5, 7, 654321)
SECOND = NOW.replace(microsecond=0)
STAMP = "2026-03-10 09:05:07"
URL = "https://example.com/jobs/1?q=a&b=%20#desc"
OTHER_URL = "https://example.com/jobs/programación"
SECRET = "valor-que-no-debe-copiarse"


def _path(tmp_path: Path) -> Path:
    return tmp_path / "data" / "linkedin_activity.log"


def _written(tmp_path: Path, content: str | bytes) -> Path:
    path = tmp_path / "linkedin_activity.log"
    path.write_bytes(content.encode() if isinstance(content, str) else content)
    return path


def _entry(
    event: ActivityEvent, *, at: datetime = NOW, **detail: object
) -> ActivityEntry:
    return ActivityEntry(at=at, event=event, **detail)


def _every_event(at: datetime) -> tuple[ActivityEntry, ...]:
    return (
        _entry(ActivityEvent.START, at=at),
        _entry(ActivityEvent.SEARCH, at=at),
        _entry(ActivityEvent.OFFER_OPENED, at=at, url=URL),
        _entry(ActivityEvent.OFFER_OPENED, at=at, url=OTHER_URL),
        _entry(ActivityEvent.STOP, at=at, reason=StopReason.CAPTCHA),
        _entry(ActivityEvent.END, at=at),
    )


class FakeBoard(OfferBoard):
    """Devuelve las mismas URL en cada búsqueda y ofertas con textos reconocibles."""

    def __init__(self, *urls: str) -> None:
        self.calls = 0
        self._urls = urls

    @contextmanager
    def open_reading(self):
        yield self

    def search(self, query: SearchQuery) -> tuple[OfferCard, ...]:
        self.calls += 1
        return tuple(
            OfferCard(offer_id=url, url=url, title="Puesto", company="Empresa")
            for url in self._urls
        )

    def open_offer(self, card: OfferCard) -> Offer:
        self.calls += 1
        return Offer(
            offer_id=card.offer_id,
            url=card.url,
            title=f"título-{SECRET}",
            company=f"empresa-{SECRET}",
            description=f"descripción-{SECRET}",
        )


def _read(path: Path, board: OfferBoard) -> LinkedInReading:
    return ReadLinkedInOffers(
        criteria=YamlCriteriaSource(CRITERIA_EXAMPLE),
        board=board,
        offers=SqliteOfferStore(path.parent / "offers.sqlite3"),
        activity_log=TextActivityLog(path),
        blocker=FileRunBlocker(path.parent / "run-block"),
        now=lambda: NOW,
    ).execute()


def test_writes_one_line_per_event(tmp_path: Path) -> None:
    # Escenario 10, RF-07 y RF-08
    path = _path(tmp_path)
    log = TextActivityLog(path)

    for entry in _every_event(NOW):
        log.append_entry(entry)

    assert path.read_bytes().decode("utf-8") == (
        f"{STAMP} start\n"
        f"{STAMP} search\n"
        f"{STAMP} offer_opened {URL}\n"
        f"{STAMP} offer_opened {OTHER_URL}\n"
        f"{STAMP} stop captcha\n"
        f"{STAMP} end\n"
    )


def test_each_event_is_on_disk_when_it_is_appended(tmp_path: Path) -> None:
    # RF-07: no se escribe al final.
    path = _path(tmp_path)
    log = TextActivityLog(path)

    for number, entry in enumerate(_every_event(NOW), start=1):
        log.append_entry(entry)

        assert path.read_text(encoding="utf-8").count("\n") == number


def test_appending_keeps_previous_lines(tmp_path: Path) -> None:
    path = _written(tmp_path, "2026-03-09 23:59:59 end\n")

    TextActivityLog(path).append_entry(_entry(ActivityEvent.START))

    assert path.read_bytes() == f"2026-03-09 23:59:59 end\n{STAMP} start\n".encode()


def test_log_without_final_newline_keeps_one_line_per_event(tmp_path: Path) -> None:
    # RF-07: una edición a mano o una escritura a medias deja la última línea sin
    # su salto; el registro se lee, así que el evento siguiente va en otra línea.
    path = _written(tmp_path, f"{STAMP} start")
    log = TextActivityLog(path)
    assert log.load_entries() == (_entry(ActivityEvent.START, at=SECOND),)

    log.append_entry(_entry(ActivityEvent.END))

    assert path.read_text(encoding="utf-8").splitlines() == [
        f"{STAMP} start",
        f"{STAMP} end",
    ]
    assert log.load_entries() == (
        _entry(ActivityEvent.START, at=SECOND),
        _entry(ActivityEvent.END, at=SECOND),
    )


def test_empty_log_gets_no_blank_line(tmp_path: Path) -> None:
    # CB-11: no hay una última línea que cerrar.
    path = _written(tmp_path, "")
    log = TextActivityLog(path)

    log.append_entry(_entry(ActivityEvent.START))

    assert path.read_bytes() == f"{STAMP} start\n".encode()
    assert log.load_entries() == (_entry(ActivityEvent.START, at=SECOND),)


def test_round_trip(tmp_path: Path) -> None:
    # Escenario 10: al segundo y en orden.
    path = _path(tmp_path)
    for entry in _every_event(NOW):
        TextActivityLog(path).append_entry(entry)

    assert TextActivityLog(path).load_entries() == _every_event(SECOND)


def test_offer_skipped_round_trips(tmp_path: Path) -> None:
    # Escenario 10 y CB-05
    path = _path(tmp_path)
    log = TextActivityLog(path)
    log.append_entry(_entry(ActivityEvent.OFFER_SKIPPED, url=URL))

    assert path.read_text(encoding="utf-8") == f"{STAMP} offer_skipped {URL}\n"
    assert TextActivityLog(path).load_entries() == (
        _entry(ActivityEvent.OFFER_SKIPPED, at=SECOND, url=URL),
    )


@pytest.mark.parametrize("reason", list(StopReason))
def test_round_trip_of_every_stop_reason(tmp_path: Path, reason: StopReason) -> None:
    log = TextActivityLog(_path(tmp_path))
    log.append_entry(_entry(ActivityEvent.STOP, reason=reason))

    assert log.load_entries() == (_entry(ActivityEvent.STOP, at=SECOND, reason=reason),)


def test_reads_a_log_with_windows_line_endings(tmp_path: Path) -> None:
    path = _written(tmp_path, f"{STAMP} start\r\n{STAMP} end\r\n")

    assert [entry.event for entry in TextActivityLog(path).load_entries()] == [
        ActivityEvent.START,
        ActivityEvent.END,
    ]


def test_creating_and_reading_do_not_touch_the_disk(tmp_path: Path) -> None:
    # RNF-04 y CB-08
    log = TextActivityLog(_path(tmp_path))

    assert log.load_entries() == ()
    assert list(tmp_path.iterdir()) == []


def test_first_write_creates_folder_and_file(tmp_path: Path) -> None:
    # RNF-04
    path = tmp_path / "uno" / "dos" / "linkedin_activity.log"

    TextActivityLog(path).append_entry(_entry(ActivityEvent.START))

    assert path.read_text(encoding="utf-8") == f"{STAMP} start\n"


def test_empty_log_and_other_dates_count_zero_today(tmp_path: Path) -> None:
    # CB-08
    path = _written(tmp_path, "")
    log = TextActivityLog(path)
    assert log.load_entries() == ()

    for days in (-1, 1):
        log.append_entry(
            _entry(ActivityEvent.OFFER_OPENED, at=NOW + timedelta(days=days), url=URL)
        )

    assert opened_offers_on(log.load_entries(), NOW.date()) == 0


@pytest.mark.parametrize(
    "line",
    [
        "",
        " ",
        SECRET,
        f"{STAMP}",
        f"{STAMP} {SECRET}",
        f"{STAMP}  start",
        f"{STAMP}\tstart",
        f" {STAMP} start",
        f"{STAMP} start ",
        f"{STAMP} start {SECRET}",
        f"{STAMP} search {SECRET}",
        f"{STAMP} end {SECRET}",
        f"{STAMP} offer_opened",
        f"{STAMP} offer_opened {URL} {SECRET}",
        f"{STAMP} offer_skipped",
        f"{STAMP} offer_skipped {URL} {SECRET}",
        f"{STAMP} stop",
        f"{STAMP} stop {SECRET}",
        f"{STAMP} stop captcha {SECRET}",
        "2026-02-30 09:05:07 start",
        "2026-03-10 24:00:00 start",
        "2026-3-10 9:05:07 start",
        "2026-03-10T09:05:07 start",
        "2026-03-10 09:05 start",
        "2026-03-10 09:05:07.654321 start",
    ],
)
def test_malformed_line(tmp_path: Path, line: str) -> None:
    # Escenario 12, RF-10 y RNF-05
    path = _written(tmp_path, f"{STAMP} start\n{line}\n{STAMP} end\n")

    with pytest.raises(DomainError) as raised:
        TextActivityLog(path).load_entries()

    error = raised.value
    assert (error.code, error.source, error.field) == (
        "activity.malformed",
        str(path),
        "2",
    )
    assert error.__cause__ is not None
    message = str(error).replace(str(path), "")
    for copied in (SECRET, URL, STAMP, "captcha"):
        assert copied not in message


def test_log_that_is_not_utf8_is_malformed(tmp_path: Path) -> None:
    # Escenario 12: el plan deja el número de línea vacío si falla la decodificación.
    path = _written(tmp_path, f"{STAMP} start\n".encode() + b"\xff\xfe\n")

    with pytest.raises(DomainError) as raised:
        TextActivityLog(path).load_entries()

    error = raised.value
    assert (error.code, error.source) == ("activity.malformed", str(path))
    assert error.field is None
    assert isinstance(error.__cause__, UnicodeDecodeError)


@pytest.mark.parametrize(
    "content", [f"{STAMP} start\nrota\n".encode(), b"\xff\n"], ids=["line", "utf8"]
)
def test_unreadable_log_stops_the_run(tmp_path: Path, content: bytes) -> None:
    # Escenario 12 y CB-05: sin llamar al puerto ni escribir.
    path = _written(tmp_path, content)
    board = FakeBoard(URL)

    with pytest.raises(DomainError) as raised:
        _read(path, board)

    assert raised.value.code == "activity.malformed"
    assert board.calls == 0
    assert path.read_bytes() == content


def test_reading_log_has_no_offer_text(tmp_path: Path) -> None:
    # Escenario 11 y RF-08
    path = _path(tmp_path)

    reading = _read(path, FakeBoard(URL, OTHER_URL))

    assert [offer.url for offer in reading.opened] == [URL, OTHER_URL]
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines == [
        f"{STAMP} {event}"
        for event in (
            "start",
            "search",
            f"offer_opened {URL}",
            f"offer_opened {OTHER_URL}",
            "search",
            "search",
            "end",
        )
    ]
    text = path.read_text(encoding="utf-8")
    assert SECRET not in text
    for query in YamlCriteriaSource(CRITERIA_EXAMPLE).load_criteria().search_queries():
        assert not re.search(re.escape(query.keywords), text, re.IGNORECASE)
        assert not re.search(re.escape(query.location), text, re.IGNORECASE)


def test_next_run_counts_the_offers_in_the_file(tmp_path: Path) -> None:
    # Escenario 6 y RF-04: el recuento diario sale del fichero.
    path = _path(tmp_path)
    limit = YamlCriteriaSource(CRITERIA_EXAMPLE).load_criteria().limits
    log = TextActivityLog(path)
    for number in range(limit.max_offers_opened_per_day - 1):
        log.append_entry(
            _entry(ActivityEvent.OFFER_OPENED, url=f"{URL}-anterior-{number}")
        )

    reading = _read(path, FakeBoard(URL, OTHER_URL))

    assert reading.offers_opened == 1
    assert reading.stop == "max_offers_opened_per_day"
    assert path.read_text(encoding="utf-8").endswith(
        f"{STAMP} stop max_offers_opened_per_day\n{STAMP} end\n"
    )


def test_board_warning_is_written_to_the_file(tmp_path: Path) -> None:
    # Escenario 10 con una parada del portal.
    class CaptchaBoard(FakeBoard):
        def open_offer(self, card: OfferCard) -> Offer:
            raise domain_error("linkedin", "risk", field="challenge_frame")

    path = _path(tmp_path)

    with pytest.raises(DomainError, match="linkedin.risk"):
        _read(path, CaptchaBoard(URL))

    assert TextActivityLog(path).load_entries()[-2].reason is StopReason.CHALLENGE_FRAME
    assert (path.parent / "run-block").exists()

    assert path.read_text(encoding="utf-8") == "".join(
        f"{STAMP} {event}\n"
        for event in (
            "start",
            "search",
            f"offer_opened {URL}",
            "stop challenge_frame",
            "end",
        )
    )


def test_folder_in_the_log_path_is_not_translated(tmp_path: Path) -> None:
    # CB-09
    log = TextActivityLog(tmp_path)

    with pytest.raises(IsADirectoryError):
        log.load_entries()
    with pytest.raises(IsADirectoryError):
        log.append_entry(_entry(ActivityEvent.START))


def test_file_as_parent_folder_is_not_translated(tmp_path: Path) -> None:
    # CB-09
    log = TextActivityLog(_written(tmp_path, "") / "linkedin_activity.log")

    with pytest.raises(NotADirectoryError):
        log.load_entries()
    with pytest.raises(OSError):
        log.append_entry(_entry(ActivityEvent.START))


def test_missing_permission_is_not_translated(tmp_path: Path) -> None:
    # CB-09
    path = _written(tmp_path, "")
    path.chmod(0)
    log = TextActivityLog(path)
    try:
        with pytest.raises(PermissionError):
            log.load_entries()
        with pytest.raises(PermissionError):
            log.append_entry(_entry(ActivityEvent.START))
    finally:
        path.chmod(0o600)
