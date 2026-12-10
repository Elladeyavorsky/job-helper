"""Adaptador SQLite, siempre sobre ficheros en `tmp_path`."""

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from job_helper.domain import (
    AspectScore,
    DomainError,
    OfferIdentity,
    OfferMark,
    OfferStatus,
    RubricAspect,
    StoredScore,
    TrackedOffer,
)
from job_helper.infrastructure.storage import SqliteOfferStore

SECRET = "valor-que-no-debe-copiarse"
SCORE = StoredScore(
    aspects=tuple(
        AspectScore(aspect=aspect, score=80, reason=f"motivo de {aspect.value} ñ")
        for aspect in RubricAspect
    ),
    total=80.0,
    fingerprint="huella",
)


def _tracked(offer_id: str, **changes: object) -> TrackedOffer:
    offer = TrackedOffer(
        key=None,
        identity=OfferIdentity(
            offer_id=offer_id,
            url=f"https://example.com/{offer_id}",
            title="título",
            company="empresa",
            location="Madrid",
        ),
        status=OfferStatus.SCORED,
        mark=None,
        first_seen=date(2026, 1, 2),
        last_seen=date(2026, 3, 4),
        score=SCORE,
    )
    return replace(offer, **changes)


def _database(tmp_path: Path) -> Path:
    return tmp_path / "offers.sqlite3"


def _execute(path: Path, statement: str, *values: object) -> list[tuple]:
    with closing(sqlite3.connect(path)) as connection, connection:
        return connection.execute(statement, values).fetchall()


def _saved(tmp_path: Path) -> Path:
    path = _database(tmp_path)
    SqliteOfferStore(path).save_tracked_offers((_tracked("a"),))
    return path


def test_missing_file_is_not_created(tmp_path: Path) -> None:
    # RNF-05
    path = tmp_path / "data" / "offers.sqlite3"
    store = SqliteOfferStore(path)

    assert not path.parent.exists()
    assert store.load_tracked_offers() == ()
    assert not path.parent.exists()


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    # Escenario 7, RF-01 y RF-02
    path = tmp_path / "data" / "offers.sqlite3"
    offers = (
        _tracked("z"),
        _tracked(
            "a",
            identity=replace(_tracked("a").identity, location=None),
            status=OfferStatus.REJECTED,
            mark=OfferMark.NOT_INTERESTED,
            score=None,
        ),
        _tracked("m", status=OfferStatus.SEEN, mark=OfferMark.APPLIED),
    )

    SqliteOfferStore(path).save_tracked_offers(offers)
    loaded = SqliteOfferStore(path).load_tracked_offers()

    # En el orden en que se guardaron, no por identificador.
    assert all(isinstance(offer.key, int) for offer in loaded)
    assert tuple(replace(offer, key=None) for offer in loaded) == offers


def test_table_has_no_profile_or_criteria(tmp_path: Path) -> None:
    # RF-02 y RF-10
    path = _saved(tmp_path)

    columns = {row[1] for row in _execute(path, "PRAGMA table_info(tracked_offers)")}

    assert columns == {
        "id",
        "offer_id",
        "url",
        "title",
        "company",
        "location",
        "status",
        "mark",
        "first_seen",
        "last_seen",
        "total",
        "aspects",
        "fingerprint",
        "description",
    }
    assert _execute(path, "PRAGMA user_version") == [(2,)]


def test_save_updates_by_key_and_keeps_the_rest(tmp_path: Path) -> None:
    store = SqliteOfferStore(_database(tmp_path))
    store.save_tracked_offers((_tracked("a"), _tracked("b")))
    first, second = store.load_tracked_offers()
    changed = replace(
        first,
        identity=replace(first.identity, title="otro título"),
        status=OfferStatus.REJECTED,
        mark=OfferMark.APPLIED,
        last_seen=date(2026, 5, 6),
        score=None,
    )

    store.save_tracked_offers((changed, _tracked("c")))
    loaded = store.load_tracked_offers()

    # La marca de una oferta ya guardada no se escribe aquí.
    assert loaded[:2] == (replace(changed, mark=first.mark), second)
    assert [offer.identity.offer_id for offer in loaded] == ["a", "b", "c"]


@pytest.mark.parametrize(
    ("read", "current"),
    [
        (None, OfferMark.APPLIED),
        (OfferMark.APPLIED, OfferMark.NOT_INTERESTED),
        (OfferMark.APPLIED, None),
    ],
    ids=["put", "changed", "removed"],
)
def test_save_keeps_stored_mark(
    tmp_path: Path, read: OfferMark | None, current: OfferMark | None
) -> None:
    store = SqliteOfferStore(_database(tmp_path))
    store.save_tracked_offers((_tracked("a", mark=read),))
    (stale,) = store.load_tracked_offers()
    store.save_offer_mark(stale.key, current)
    seen = replace(stale, status=OfferStatus.SEEN, last_seen=date(2026, 5, 6))

    store.save_tracked_offers((seen,))

    assert store.load_tracked_offers() == (replace(seen, mark=current),)


@pytest.mark.parametrize(
    ("before", "mark"),
    [(None, OfferMark.APPLIED), (OfferMark.APPLIED, None)],
    ids=["put", "remove"],
)
def test_save_offer_mark_changes_only_mark(
    tmp_path: Path, before: OfferMark | None, mark: OfferMark | None
) -> None:
    path = _database(tmp_path)
    store = SqliteOfferStore(path)
    store.save_tracked_offers((_tracked("a", mark=before), _tracked("b", mark=before)))
    read, other = store.load_tracked_offers()
    # Una ejecución guarda datos nuevos después de esa lectura.
    run = replace(
        read,
        identity=replace(read.identity, title="otro título"),
        status=OfferStatus.REJECTED,
        last_seen=date(2026, 5, 6),
        score=replace(SCORE, total=55.0, fingerprint="otra huella"),
    )
    store.save_tracked_offers((run,))

    store.save_offer_mark(read.key, mark)

    assert store.load_tracked_offers() == (replace(run, mark=mark), other)
    assert _execute(path, "PRAGMA user_version") == [(2,)]


def test_description_is_saved_and_loaded(tmp_path: Path) -> None:
    # RF-10
    path = _database(tmp_path)
    store = SqliteOfferStore(path)

    store.save_tracked_offers((_tracked("a", description="texto de la oferta"),))

    assert store.load_tracked_offers()[0].description == "texto de la oferta"


def test_version_1_is_migrated_and_keeps_rows(tmp_path: Path) -> None:
    # Escenario 13 y RF-10
    path = _saved(tmp_path)
    before = SqliteOfferStore(path).load_tracked_offers()
    # Una base de la versión anterior: sin `description` y con `user_version` 1.
    _execute(path, "ALTER TABLE tracked_offers DROP COLUMN description")
    _execute(path, "PRAGMA user_version = 1")
    store = SqliteOfferStore(path)

    loaded = store.load_tracked_offers()

    assert loaded == before
    assert loaded[0].description is None
    assert _execute(path, "PRAGMA user_version") == [(2,)]
    store.save_tracked_offers((replace(loaded[0], description="nueva"),))
    assert store.load_tracked_offers()[0].description == "nueva"


def test_save_offer_mark_without_row_changes_nothing(tmp_path: Path) -> None:
    # CB-02
    store = SqliteOfferStore(_saved(tmp_path))
    before = store.load_tracked_offers()

    store.save_offer_mark(before[0].key + 1, OfferMark.APPLIED)

    assert store.load_tracked_offers() == before


def test_save_offer_mark_on_unreadable_file(tmp_path: Path) -> None:
    # CB-02
    path = _database(tmp_path)
    path.write_text(SECRET * 100, encoding="utf-8")
    before = path.read_bytes()

    with pytest.raises(DomainError) as caught:
        SqliteOfferStore(path).save_offer_mark(1, OfferMark.APPLIED)

    _assert_malformed(caught, path)
    assert path.read_bytes() == before


@pytest.mark.parametrize("statement", [None, "CREATE TABLE other (x)"])
def test_database_without_table_is_new(tmp_path: Path, statement: str | None) -> None:
    # CB-09
    path = _database(tmp_path)
    path.touch()
    if statement:
        _execute(path, statement)
    store = SqliteOfferStore(path)

    assert store.load_tracked_offers() == ()
    store.save_tracked_offers((_tracked("a"),))
    assert len(store.load_tracked_offers()) == 1


def _broken(offer_id: str) -> TrackedOffer:
    """Oferta que la tabla rechaza: `url` es `NOT NULL`."""
    offer = _tracked(offer_id)
    return replace(offer, identity=replace(offer.identity, url=None))


def test_failed_save_changes_nothing(tmp_path: Path) -> None:
    # RNF-04
    store = SqliteOfferStore(_saved(tmp_path))
    before = store.load_tracked_offers()
    changed = replace(before[0], status=OfferStatus.REJECTED)

    # Un fallo que no es de un fichero ilegible sube sin traducir (CB-10).
    with pytest.raises(sqlite3.IntegrityError):
        store.save_tracked_offers((changed, _tracked("b"), _broken("c")))

    assert store.load_tracked_offers() == before


def test_failed_first_save_leaves_no_table(tmp_path: Path) -> None:
    # RNF-04: la tabla y la versión van en la misma transacción.
    path = _database(tmp_path)

    with pytest.raises(sqlite3.IntegrityError):
        SqliteOfferStore(path).save_tracked_offers((_tracked("a"), _broken("b")))

    assert _execute(path, "SELECT name FROM sqlite_master") == []
    assert _execute(path, "PRAGMA user_version") == [(0,)]


def test_connections_are_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[sqlite3.Connection] = []
    connect = sqlite3.connect

    def record(*args: object, **kwargs: object) -> sqlite3.Connection:
        opened.append(connect(*args, **kwargs))
        return opened[-1]

    monkeypatch.setattr(sqlite3, "connect", record)
    store = SqliteOfferStore(_database(tmp_path))

    store.save_tracked_offers((_tracked("a"),))
    (saved,) = store.load_tracked_offers()
    store.save_offer_mark(saved.key, OfferMark.APPLIED)

    assert len(opened) == 3
    for connection in opened:
        with pytest.raises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")


def test_locked_database_is_not_translated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CB-10
    path = _saved(tmp_path)
    connect = sqlite3.connect
    with closing(connect(path)) as other:
        other.execute("BEGIN EXCLUSIVE")
        # Sin los cinco segundos de espera por defecto.
        monkeypatch.setattr(
            sqlite3, "connect", lambda *a, **kw: connect(*a, timeout=0, **kw)
        )

        with pytest.raises(sqlite3.OperationalError):
            SqliteOfferStore(path).load_tracked_offers()


def _aspects(**changes: object) -> str:
    """JSON de las notas con la primera cambiada."""
    items = [
        {"aspect": aspect.value, "score": 80, "reason": "motivo"}
        for aspect in RubricAspect
    ]
    items[0] |= changes
    return json.dumps(items)


def _assert_malformed(caught: pytest.ExceptionInfo[DomainError], path: Path) -> None:
    assert caught.value.code == "store.malformed"
    assert caught.value.source == str(path)
    assert str(path) in str(caught.value)
    assert SECRET not in str(caught.value)


@pytest.mark.parametrize(
    "damage",
    [
        pytest.param(None, id="no-es-sqlite"),
        pytest.param(
            "ALTER TABLE tracked_offers DROP COLUMN fingerprint", id="sin-columna"
        ),
        pytest.param(
            "ALTER TABLE tracked_offers ADD COLUMN extra TEXT", id="columna-de-mas"
        ),
        pytest.param("DROP TABLE tracked_offers", id="version-sin-tabla"),
        pytest.param("PRAGMA user_version = 3", id="version-desconocida"),
    ],
)
def test_malformed_database(tmp_path: Path, damage: str | None) -> None:
    # Escenario 10 y RF-11
    if damage is None:
        path = _database(tmp_path)
        path.write_text(SECRET * 100, encoding="utf-8")
    else:
        path = _saved(tmp_path)
        _execute(path, damage)
    before = path.read_bytes()
    store = SqliteOfferStore(path)

    for operation in (
        store.load_tracked_offers,
        lambda: store.save_tracked_offers((_tracked("b"),)),
    ):
        with pytest.raises(DomainError) as caught:
            operation()
        _assert_malformed(caught, path)

    assert path.read_bytes() == before


@pytest.mark.parametrize(
    ("column", "value", "field"),
    [
        ("status", SECRET, "status"),
        ("mark", SECRET, "mark"),
        ("first_seen", SECRET, "first_seen"),
        ("last_seen", "20260304", "last_seen"),
        ("last_seen", "2026-02-30", "last_seen"),
        ("offer_id", SECRET.encode(), "offer_id"),
        ("location", b"\xff", "location"),
        ("total", 101, "total"),
        ("total", -1, "total"),
        ("total", SECRET, "total"),
        ("total", None, "total"),
        ("fingerprint", None, "fingerprint"),
        ("aspects", None, "aspects"),
        ("aspects", SECRET, "aspects"),
        ("aspects", "[]", "aspects"),
        ("aspects", "5", "aspects"),
        ("aspects", "[1]", "aspects"),
        ("aspects", "[{}]", "aspects"),
        ("aspects", "[" * 100_000, "aspects"),
        ("aspects", _aspects(aspect=SECRET), "aspects"),
        ("aspects", _aspects(aspect=RubricAspect.SALARY.value), "aspects"),
        ("aspects", _aspects(score=101), "aspects"),
        ("aspects", _aspects(score=True), "aspects"),
        ("aspects", _aspects(score=80.5), "aspects"),
        ("aspects", _aspects(reason="  "), "aspects"),
        ("aspects", _aspects(reason=5), "aspects"),
    ],
)
def test_malformed_value(
    tmp_path: Path, column: str, value: object, field: str
) -> None:
    # Escenario 10, CB-09 y RNF-06
    path = _saved(tmp_path)
    _execute(path, f"UPDATE tracked_offers SET {column} = ?", value)

    with pytest.raises(DomainError) as caught:
        SqliteOfferStore(path).load_tracked_offers()

    _assert_malformed(caught, path)
    assert caught.value.field == field


@pytest.mark.parametrize(("column", "value"), [("status", SECRET), ("aspects", SECRET)])
def test_malformed_keeps_cause(tmp_path: Path, column: str, value: str) -> None:
    # RNF-06
    path = _saved(tmp_path)
    _execute(path, f"UPDATE tracked_offers SET {column} = ?", value)

    with pytest.raises(DomainError) as caught:
        SqliteOfferStore(path).load_tracked_offers()

    assert isinstance(caught.value.__cause__, ValueError)


def test_unreadable_file_keeps_cause(tmp_path: Path) -> None:
    # RNF-06
    path = _database(tmp_path)
    path.write_text(SECRET * 100, encoding="utf-8")

    with pytest.raises(DomainError) as caught:
        SqliteOfferStore(path).load_tracked_offers()

    assert isinstance(caught.value.__cause__, sqlite3.DatabaseError)
