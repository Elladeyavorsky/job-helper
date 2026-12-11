"""Ofertas guardadas en una base de datos SQLite local."""

import json
import os
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import NoReturn
from urllib.parse import quote, urlsplit

from pydantic import ValidationError

from job_helper.application import OfferStore
from job_helper.domain import (
    AspectScore,
    DomainError,
    Offer,
    OfferIdentity,
    OfferMark,
    OfferOrigin,
    OfferStatus,
    RubricAspect,
    StoredScore,
    TrackedOffer,
    fail,
)
from job_helper.infrastructure.storage.offer_schema import OfferSnapshotSchema

_SCHEMA_VERSION = 3

_BASE_COLUMNS = {
    "offer_id": "TEXT NOT NULL",
    "url": "TEXT NOT NULL",
    "title": "TEXT NOT NULL",
    "company": "TEXT NOT NULL",
    "location": "TEXT",
    "status": "TEXT NOT NULL",
    "mark": "TEXT",
    "first_seen": "TEXT NOT NULL",
    "last_seen": "TEXT NOT NULL",
}
_OLD_SCORE_COLUMNS = {"total": "REAL", "aspects": "TEXT", "fingerprint": "TEXT"}
_OLD_COLUMNS = _BASE_COLUMNS | _OLD_SCORE_COLUMNS
_DESCRIPTION = {"description": "TEXT"}
_NEW_COLUMNS = {
    "total": "INTEGER",
    "aspects": "TEXT",
    "origin": "TEXT NOT NULL DEFAULT 'legacy'",
    "offer_json": "TEXT",
}
_COLUMNS = _BASE_COLUMNS | _DESCRIPTION | _NEW_COLUMNS
_LEGACY_COLUMNS = {f"legacy_{name}": kind for name, kind in _OLD_SCORE_COLUMNS.items()}
_SCHEMAS = {
    1: _OLD_COLUMNS,
    2: _OLD_COLUMNS | _DESCRIPTION,
    3: _COLUMNS | _LEGACY_COLUMNS,
}
_CREATE_TABLE = (
    "CREATE TABLE tracked_offers (id INTEGER PRIMARY KEY, "
    + ", ".join(f"{name} {kind}" for name, kind in _SCHEMAS[3].items())
    + ")"
)
_INDEX = "tracked_offers_origin_offer_id"
_CREATE_INDEX = f"CREATE UNIQUE INDEX {_INDEX} ON tracked_offers (origin, offer_id)"
_KNOWN_LINKEDIN_IDS = """
    SELECT offer_id FROM tracked_offers
    WHERE origin = 'legacy' OR (
        origin = 'linkedin' AND status != 'discovered'
        AND (status != 'excluded' OR offer_json IS NOT NULL)
    )
"""
_SELECT = f"SELECT id, {', '.join(_COLUMNS)} FROM tracked_offers ORDER BY id"
_INSERT = (
    f"INSERT INTO tracked_offers ({', '.join(_COLUMNS)}) "
    f"VALUES ({', '.join(f':{name}' for name in _COLUMNS)})"
)
# Sin `mark`: solo la cambia `_UPDATE_MARK`.
_UPDATE = (
    "UPDATE tracked_offers SET "
    + ", ".join(f"{name} = :{name}" for name in _COLUMNS if name != "mark")
    + " WHERE id = :id"
)
_UPDATE_MARK = "UPDATE tracked_offers SET mark = :mark WHERE id = :id"

# Principio de los nombres de error de SQLite que dicen que el fichero no se puede
# leer. Los demás, como una base de datos bloqueada, son errores técnicos.
_UNREADABLE = ("SQLITE_NOTADB", "SQLITE_CORRUPT")


class SqliteOfferStore(OfferStore):
    """Guarda las ofertas en un fichero, que no se crea hasta el primer guardado."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load_tracked_offers(self) -> tuple[TrackedOffer, ...]:
        if not self._path.exists():
            return ()
        with self._connect() as connection:
            if not self._prepare_schema(connection):
                return ()
            connection.row_factory = sqlite3.Row
            return tuple(self._to_offer(row) for row in connection.execute(_SELECT))

    def load_known_linkedin_ids(self) -> frozenset[str]:
        if not self._path.exists():
            return frozenset()
        with self._connect() as connection:
            if not self._prepare_schema(connection):
                return frozenset()
            ids = set()
            for (offer_id,) in connection.execute(_KNOWN_LINKEDIN_IDS):
                if not isinstance(offer_id, str):
                    self._malformed(field="offer_id")
                ids.add(offer_id)
            return frozenset(ids)

    def save_tracked_offers(self, offers: Sequence[TrackedOffer]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            self._prepare_schema(connection)
            with _transaction(connection, "BEGIN IMMEDIATE"):
                if not self._read_version(connection):
                    connection.execute(_CREATE_TABLE)
                    connection.execute(_CREATE_INDEX)
                    connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
                for offer in offers:
                    statement = _INSERT if offer.key is None else _UPDATE
                    connection.execute(statement, _to_row(offer))

    def save_offer_mark(self, key: int, mark: OfferMark | None) -> None:
        if not self._path.exists():
            return
        with self._connect() as connection:
            if self._prepare_schema(connection):
                connection.execute(_UPDATE_MARK, {"id": key, "mark": _mark_value(mark)})

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Abre una conexión, la cierra al salir y traduce un fichero ilegible."""
        try:
            with closing(sqlite3.connect(self._path, autocommit=True)) as connection:
                connection.text_factory = _decode
                yield connection
        except sqlite3.DatabaseError as error:
            name = getattr(error, "sqlite_errorname", "")
            if not name.startswith(_UNREADABLE):
                raise
            self._malformed(cause=error)

    def _read_version(self, connection: sqlite3.Connection) -> int:
        """Comprueba la versión y los tipos declarados de todas las columnas."""
        (version,) = connection.execute("PRAGMA user_version").fetchone()
        columns = {
            row[1]: row[2].upper()
            for row in connection.execute("PRAGMA table_info(tracked_offers)")
        }
        if not columns and version == 0:
            return 0
        # La aplicación anterior también aceptaba un esquema v2 sin versión.
        version = version or 2
        expected = _SCHEMAS.get(version)
        if expected is None or columns != {
            "id": "INTEGER",
            **{name: kind.split()[0] for name, kind in expected.items()},
        }:
            self._malformed()
        if version == _SCHEMA_VERSION:
            indexes = connection.execute("PRAGMA index_list(tracked_offers)")
            if not any(row[1] == _INDEX and row[2] and not row[4] for row in indexes):
                self._malformed()
            index_columns = connection.execute(f"PRAGMA index_info({_INDEX})")
            if [row[2] for row in index_columns] != ["origin", "offer_id"]:
                self._malformed()
        return version

    def _prepare_schema(self, connection: sqlite3.Connection) -> bool:
        """Si hay una versión antigua, copia su instantánea y luego la migra."""
        migrating = False
        verified_backup = None
        try:
            with _transaction(connection, "BEGIN"):
                version = self._read_version(connection)
                if version in (0, _SCHEMA_VERSION):
                    return version != 0
                migrating = True
                backup = self._reserve_backup(version)
                try:
                    _copy_database(connection, backup)
                except (sqlite3.Error, OSError):
                    backup.unlink(missing_ok=True)
                    raise
                verified_backup = backup
            with _transaction(connection, "BEGIN IMMEDIATE"):
                current = self._read_version(connection)
                if current != _SCHEMA_VERSION:
                    if current != version:
                        raise ValueError("la versión cambió durante la copia")
                    _migrate(connection, version)
        except (sqlite3.Error, OSError, ValueError, DomainError) as error:
            if not migrating:
                raise
            fail(
                "store",
                "migration_failed",
                source=str(verified_backup or self._path),
                cause=error,
            )
        return True

    def _reserve_backup(self, version: int) -> Path:
        """Reserva un nombre con permisos privados sin sobrescribir otro respaldo."""
        at = datetime.now(UTC)
        while True:
            stamp = at.strftime("%Y%m%dT%H%M%S")
            path = self._path.with_name(f"{self._path.name}.v{version}-{stamp}.bak")
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                at += timedelta(seconds=1)
                continue
            os.close(fd)
            return path

    def _to_offer(self, row: sqlite3.Row) -> TrackedOffer:
        return TrackedOffer(
            key=row["id"],
            identity=OfferIdentity(
                offer_id=self._text(row, "offer_id"),
                url=self._text(row, "url"),
                title=self._text(row, "title"),
                company=self._text(row, "company"),
                location=(
                    None if row["location"] is None else self._text(row, "location")
                ),
            ),
            origin=self._choice(row, "origin", OfferOrigin),
            status=self._choice(row, "status", OfferStatus),
            mark=None if row["mark"] is None else self._choice(row, "mark", OfferMark),
            first_seen=self._date(row, "first_seen"),
            last_seen=self._date(row, "last_seen"),
            score=self._score(row),
            offer=self._snapshot(row),
            description=(
                None if row["description"] is None else self._text(row, "description")
            ),
        )

    def _text(self, row: sqlite3.Row, column: str) -> str:
        value = row[column]
        if not isinstance(value, str):
            self._malformed(field=column)
        return value

    def _choice[Choice: (OfferStatus, OfferMark, OfferOrigin)](
        self, row: sqlite3.Row, column: str, choices: type[Choice]
    ) -> Choice:
        try:
            return choices(self._text(row, column))
        except ValueError as error:
            self._malformed(field=column, cause=error)

    def _date(self, row: sqlite3.Row, column: str) -> date:
        text = self._text(row, column)
        try:
            value = date.fromisoformat(text)
        except ValueError as error:
            self._malformed(field=column, cause=error)
        # `fromisoformat` admite otros formatos ISO además de `AAAA-MM-DD`.
        if value.isoformat() != text:
            self._malformed(field=column)
        return value

    def _score(self, row: sqlite3.Row) -> StoredScore | None:
        """La nota guardada; sus dos columnas van todas o ninguna."""
        if all(row[column] is None for column in ("total", "aspects")):
            return None
        total = row["total"]
        if type(total) is not int or not 0 <= total <= 100:
            self._malformed(field="total")
        return StoredScore(
            aspects=self._aspects(row),
            total=total,
        )

    def _aspects(self, row: sqlite3.Row) -> tuple[AspectScore, ...]:
        text = self._text(row, "aspects")
        try:
            aspects = tuple(_to_aspect(item) for item in json.loads(text))
        # `DomainError` es una nota fuera de rango o un motivo vacío.
        except (DomainError, KeyError, TypeError, ValueError, RecursionError) as error:
            self._malformed(field="aspects", cause=error)
        # Cada aspecto de la rúbrica, una sola vez.
        if sorted(item.aspect for item in aspects) != sorted(RubricAspect):
            self._malformed(field="aspects")
        return aspects

    def _snapshot(self, row: sqlite3.Row) -> Offer | None:
        if row["offer_json"] is None:
            return None
        try:
            snapshot = OfferSnapshotSchema.model_validate_json(
                self._text(row, "offer_json")
            )
            origin = self._choice(row, "origin", OfferOrigin)
            if snapshot.offer_id != row["offer_id"] or snapshot.url != _snapshot_url(
                snapshot.offer_id, snapshot.url, origin
            ):
                self._malformed(field="offer_json")
            return Offer(**dict(snapshot))
        except (ValidationError, ValueError, DomainError) as error:
            self._malformed(field="offer_json", cause=error)

    def _malformed(
        self, *, field: str | None = None, cause: BaseException | None = None
    ) -> NoReturn:
        fail("store", "malformed", field=field, source=str(self._path), cause=cause)


@contextmanager
def _transaction(connection: sqlite3.Connection, begin: str) -> Iterator[None]:
    connection.execute(begin)
    try:
        yield
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


def _copy_database(source: sqlite3.Connection, path: Path) -> None:
    with closing(sqlite3.connect(path)) as copy:
        source.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise sqlite3.DatabaseError("no se pudo verificar el respaldo")


def _migrate(connection: sqlite3.Connection, version: int) -> None:
    if version == 1:
        connection.execute("ALTER TABLE tracked_offers ADD COLUMN description TEXT")
    for name in _OLD_SCORE_COLUMNS:
        connection.execute(
            f"ALTER TABLE tracked_offers RENAME COLUMN {name} TO legacy_{name}"
        )
    for name, kind in _NEW_COLUMNS.items():
        connection.execute(f"ALTER TABLE tracked_offers ADD COLUMN {name} {kind}")
    if connection.execute(
        "SELECT 1 FROM tracked_offers GROUP BY origin, offer_id HAVING COUNT(*) > 1"
    ).fetchone():
        raise sqlite3.IntegrityError("hay identificadores de oferta duplicados")
    connection.execute(_CREATE_INDEX)
    connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")


def _decode(value: bytes) -> str | bytes:
    """Texto de SQLite; si no es UTF-8, los bytes, que no pasan como texto."""
    try:
        return value.decode()
    except UnicodeDecodeError:
        return value


def _to_aspect(item: object) -> AspectScore:
    """Convierte un objeto del JSON; falla si le falta algo o cambia un tipo."""
    score, reason = item["score"], item["reason"]
    if type(score) is not int or not isinstance(reason, str):
        raise TypeError("la nota no es un entero o el motivo no es un texto")
    return AspectScore(aspect=RubricAspect(item["aspect"]), score=score, reason=reason)


def _mark_value(mark: OfferMark | None) -> str | None:
    """Texto de la columna `mark`."""
    return None if mark is None else mark.value


def _to_row(offer: TrackedOffer) -> dict[str, object]:
    """Valores de cada columna, y `id` para actualizar."""
    score = offer.score
    return {
        "id": offer.key,
        "offer_id": offer.identity.offer_id,
        "url": _snapshot_url(offer.identity.offer_id, offer.identity.url, offer.origin)
        if offer.origin is OfferOrigin.LINKEDIN
        else offer.identity.url,
        "title": offer.identity.title,
        "company": offer.identity.company,
        "location": offer.identity.location,
        "status": offer.status.value,
        "mark": _mark_value(offer.mark),
        "first_seen": offer.first_seen.isoformat(),
        "last_seen": offer.last_seen.isoformat(),
        "total": None if score is None else score.total,
        "aspects": None
        if score is None
        else json.dumps(
            [
                {
                    "aspect": item.aspect.value,
                    "score": item.score,
                    "reason": item.reason,
                }
                for item in score.aspects
            ]
        ),
        "origin": offer.origin.value,
        "offer_json": _snapshot_json(offer.offer, offer.origin),
        "description": offer.description,
    }


def _snapshot_url(offer_id: str, url: str, origin: OfferOrigin) -> str:
    if origin is OfferOrigin.LINKEDIN:
        return f"https://www.linkedin.com/jobs/view/{quote(offer_id, safe='')}"
    return urlsplit(url)._replace(query="", fragment="").geturl()


def _snapshot_json(offer: Offer | None, origin: OfferOrigin) -> str | None:
    """Serializa solo los datos que intervienen en los filtros y la rúbrica."""
    if offer is None:
        return None
    return json.dumps(
        {
            "offer_id": offer.offer_id,
            "url": _snapshot_url(offer.offer_id, offer.url, origin),
            "title": offer.title,
            "company": offer.company,
            "location": offer.location,
            "description": offer.description,
            "modality": offer.modality,
            "seniority": offer.seniority,
            "salary_min": offer.salary_min,
            "salary_max": offer.salary_max,
            "contract_type": offer.contract_type,
            "sector": offer.sector,
            "required_languages": offer.required_languages,
            "company_trust_signals": offer.company_trust_signals,
            "company_size": offer.company_size,
        },
        ensure_ascii=False,
        allow_nan=False,
    )
