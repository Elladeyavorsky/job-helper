"""Adaptador SQLite, siempre sobre ficheros en `tmp_path`."""

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from support import make_offer

from job_helper.domain import (
    AspectScore,
    CompanyTrustSignal,
    DomainError,
    OfferIdentity,
    OfferMark,
    OfferOrigin,
    OfferStatus,
    RubricAspect,
    StoredScore,
    TrackedOffer,
    known_linkedin_ids,
)
from job_helper.infrastructure.storage import SqliteOfferStore, sqlite_offer_store

SECRET = "valor-que-no-debe-copiarse"
SCORE = StoredScore(
    aspects=tuple(
        AspectScore(aspect=aspect, score=80, reason=f"motivo de {aspect.value} ñ")
        for aspect in RubricAspect
    ),
    total=80,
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
        origin=OfferOrigin.LOCAL,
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
        "legacy_fingerprint",
        "legacy_total",
        "legacy_aspects",
        "origin",
        "offer_json",
        "description",
    }
    assert _execute(path, "PRAGMA user_version") == [(3,)]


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
        score=replace(SCORE, total=55),
    )
    store.save_tracked_offers((run,))

    store.save_offer_mark(read.key, mark)

    assert store.load_tracked_offers() == (replace(run, mark=mark), other)
    assert _execute(path, "PRAGMA user_version") == [(3,)]


def test_description_is_saved_and_loaded(tmp_path: Path) -> None:
    # RF-10
    path = _database(tmp_path)
    store = SqliteOfferStore(path)

    store.save_tracked_offers((_tracked("a", description="texto de la oferta"),))

    assert store.load_tracked_offers()[0].description == "texto de la oferta"


def _legacy_database(tmp_path: Path, version: int, *, duplicate: bool = False) -> Path:
    path = _database(tmp_path)
    description = ", description TEXT" if version != 1 else ""
    _execute(
        path,
        f"""
        CREATE TABLE tracked_offers (
            id INTEGER PRIMARY KEY, offer_id TEXT NOT NULL, url TEXT NOT NULL,
            title TEXT NOT NULL, company TEXT NOT NULL, location TEXT, status TEXT NOT NULL,
            mark TEXT, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
            total REAL, aspects TEXT, fingerprint TEXT{description}
        )
    """,
    )
    row = (
        "a",
        "https://example.com/a",
        "Puesto",
        "Empresa",
        None,
        "seen",
        "applied",
        "2026-01-02",
        "2026-03-04",
        80.5,
        "[{}]",
        "huella",
    )
    for _ in range(2 if duplicate else 1):
        _execute(
            path,
            """
            INSERT INTO tracked_offers (
                offer_id, url, title, company, location, status, mark, first_seen,
                last_seen, total, aspects, fingerprint
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            *row,
        )
    if version != 1:
        _execute(path, "UPDATE tracked_offers SET description = 'texto anterior'")
    _execute(path, f"PRAGMA user_version = {version}")
    return path


@pytest.mark.parametrize("version", [0, 1, 2])
def test_migration_keeps_legacy_values_and_verified_backup(
    tmp_path: Path, version: int
) -> None:
    path = _legacy_database(tmp_path, version)
    original = _execute(path, "SELECT * FROM tracked_offers")
    store = SqliteOfferStore(path)

    (loaded,) = store.load_tracked_offers()

    assert loaded.origin is OfferOrigin.LEGACY
    assert loaded.mark is OfferMark.APPLIED
    assert loaded.status is OfferStatus.SEEN
    assert loaded.first_seen == date(2026, 1, 2)
    assert loaded.last_seen == date(2026, 3, 4)
    assert loaded.description == (None if version == 1 else "texto anterior")
    assert loaded.score is None and loaded.offer is None
    assert store.load_known_linkedin_ids() == frozenset({"a"})
    assert _execute(path, "PRAGMA user_version") == [(3,)]
    assert _execute(
        path,
        "SELECT legacy_total, legacy_aspects, legacy_fingerprint FROM tracked_offers",
    ) == [(80.5, "[{}]", "huella")]
    (backup,) = tmp_path.glob(f"offers.sqlite3.v{version or 2}-*.bak")
    assert _execute(backup, "PRAGMA integrity_check") == [("ok",)]
    assert _execute(backup, "PRAGMA user_version") == [(version,)]
    assert _execute(backup, "SELECT * FROM tracked_offers") == original
    assert backup.stat().st_mode & 0o777 == 0o600

    assert store.load_tracked_offers() == (loaded,)
    assert list(tmp_path.glob("*.bak")) == [backup]


def test_migration_does_not_replace_existing_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FixedClock:
        @staticmethod
        def now(tz: object) -> datetime:
            return datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    monkeypatch.setattr(sqlite_offer_store, "datetime", FixedClock)
    path = _legacy_database(tmp_path, 2)
    previous = tmp_path / "offers.sqlite3.v2-20261211T120000.bak"
    previous.write_bytes(b"copia previa")

    SqliteOfferStore(path).load_tracked_offers()

    assert previous.read_bytes() == b"copia previa"
    backup = tmp_path / "offers.sqlite3.v2-20261211T120001.bak"
    assert _execute(backup, "PRAGMA user_version") == [(2,)]


@pytest.mark.parametrize("duplicate", [False, True])
def test_migration_rolls_back_after_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, duplicate: bool
) -> None:
    path = _legacy_database(tmp_path, 2, duplicate=duplicate)
    original = path.read_bytes()
    if not duplicate:

        def fail_after_rename(connection: sqlite3.Connection, version: int) -> None:
            connection.execute(
                "ALTER TABLE tracked_offers RENAME COLUMN total TO legacy_total"
            )
            raise sqlite3.OperationalError("fallo inyectado")

        monkeypatch.setattr(sqlite_offer_store, "_migrate", fail_after_rename)

    with pytest.raises(DomainError, match="store.migration_failed") as caught:
        SqliteOfferStore(path).load_tracked_offers()

    assert path.read_bytes() == original
    assert _execute(path, "PRAGMA user_version") == [(2,)]
    (backup,) = tmp_path.glob("*.bak")
    assert caught.value.source == str(backup)
    assert _execute(backup, "PRAGMA integrity_check") == [("ok",)]


def test_failed_backup_is_discarded_without_migrating(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _legacy_database(tmp_path, 2)
    original = path.read_bytes()

    def corrupt_backup(source: sqlite3.Connection, backup: Path) -> None:
        backup.write_text("copia inválida", encoding="utf-8")
        raise sqlite3.DatabaseError("fallo de integridad")

    monkeypatch.setattr(sqlite_offer_store, "_copy_database", corrupt_backup)
    with pytest.raises(DomainError, match="store.migration_failed") as caught:
        SqliteOfferStore(path).load_tracked_offers()

    assert caught.value.source == str(path)
    assert path.read_bytes() == original
    assert list(tmp_path.glob("*.bak")) == []


def test_snapshot_has_only_allowed_fields_and_its_url_is_canonical(
    tmp_path: Path,
) -> None:
    path = _database(tmp_path)
    offer = make_offer(
        "123",
        url="https://www.linkedin.com/jobs/view/123/?token=privado#fragmento",
        company_size=(51, 200),
        company_trust_signals=(CompanyTrustSignal.VERIFIED_PAGE,),
    )
    store = SqliteOfferStore(path)
    store.save_tracked_offers(
        (
            _tracked(
                "123", identity=offer.identity, offer=offer, origin=OfferOrigin.LINKEDIN
            ),
        )
    )

    (saved,) = store.load_tracked_offers()
    assert saved.offer == replace(offer, url="https://www.linkedin.com/jobs/view/123")
    assert saved.identity.url == saved.offer.url
    (raw,) = _execute(path, "SELECT offer_json FROM tracked_offers")[0]
    snapshot = json.loads(raw)
    assert set(snapshot) == {
        "offer_id",
        "url",
        "title",
        "company",
        "location",
        "description",
        "modality",
        "seniority",
        "salary_min",
        "salary_max",
        "contract_type",
        "sector",
        "required_languages",
        "company_trust_signals",
        "company_size",
    }
    snapshot["cookie"] = SECRET
    _execute(path, "UPDATE tracked_offers SET offer_json = ?", json.dumps(snapshot))

    with pytest.raises(DomainError) as caught:
        store.load_tracked_offers()

    _assert_malformed(caught, path)
    assert caught.value.field == "offer_json"


def test_known_ids_match_the_domain_for_all_origins_and_statuses(
    tmp_path: Path,
) -> None:
    store = SqliteOfferStore(_database(tmp_path))
    rows = []
    for origin in OfferOrigin:
        for status in OfferStatus:
            for with_offer in (True, False):
                offer_id = f"{origin}-{status}-{with_offer}"
                rows.append(
                    _tracked(
                        offer_id,
                        origin=origin,
                        status=status,
                        offer=make_offer(offer_id) if with_offer else None,
                    )
                )
    store.save_tracked_offers(rows)
    assert store.load_known_linkedin_ids() == known_linkedin_ids(rows)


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
            "ALTER TABLE tracked_offers DROP COLUMN legacy_fingerprint",
            id="sin-columna",
        ),
        pytest.param(
            "ALTER TABLE tracked_offers ADD COLUMN extra TEXT", id="columna-de-mas"
        ),
        pytest.param("DROP TABLE tracked_offers", id="version-sin-tabla"),
        pytest.param("PRAGMA user_version = 4", id="version-desconocida"),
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
        ("origin", SECRET, "origin"),
        ("total", 80.5, "total"),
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
