"""Ofertas guardadas en una base de datos SQLite local."""

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path
from typing import NoReturn

from job_helper.application import OfferStore
from job_helper.domain import (
    AspectScore,
    DomainError,
    OfferIdentity,
    OfferMark,
    OfferStatus,
    RubricAspect,
    StoredScore,
    TrackedOffer,
    fail,
)

_SCHEMA_VERSION = 2
# La versión 1 no tenía la columna `description`; se migra al abrirla.
_PREVIOUS_SCHEMA_VERSION = 1

# Columnas de `tracked_offers` que escribe el adaptador, además de `id`.
_COLUMNS = {
    "offer_id": "TEXT NOT NULL",
    "url": "TEXT NOT NULL",
    "title": "TEXT NOT NULL",
    "company": "TEXT NOT NULL",
    "location": "TEXT",
    "status": "TEXT NOT NULL",
    "mark": "TEXT",
    "first_seen": "TEXT NOT NULL",
    "last_seen": "TEXT NOT NULL",
    "total": "REAL",
    "aspects": "TEXT",
    "fingerprint": "TEXT",
    "description": "TEXT",
}
_PREVIOUS_COLUMNS = {name for name in _COLUMNS if name != "description"}
_MIGRATE = (
    "ALTER TABLE tracked_offers ADD COLUMN description TEXT",
    f"PRAGMA user_version = {_SCHEMA_VERSION}",
)

_CREATE_TABLE = (
    "CREATE TABLE tracked_offers (id INTEGER PRIMARY KEY, "
    + ", ".join(f"{name} {kind}" for name, kind in _COLUMNS.items())
    + ")"
)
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
            if not self._has_table(connection):
                return ()
            connection.row_factory = sqlite3.Row
            return tuple(self._to_offer(row) for row in connection.execute(_SELECT))

    def save_tracked_offers(self, offers: Sequence[TrackedOffer]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # `with connection` confirma todo al final o lo deshace todo.
        with self._connect() as connection, connection:
            if not self._has_table(connection):
                connection.execute(_CREATE_TABLE)
                connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
            for offer in offers:
                statement = _INSERT if offer.key is None else _UPDATE
                connection.execute(statement, _to_row(offer))

    def save_offer_mark(self, key: int, mark: OfferMark | None) -> None:
        with self._connect() as connection, connection:
            connection.execute(_UPDATE_MARK, {"id": key, "mark": _mark_value(mark)})

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Abre una conexión, la cierra al salir y traduce un fichero ilegible."""
        try:
            # Sin `autocommit=False`, crear la tabla quedaría fuera de la transacción.
            with closing(sqlite3.connect(self._path, autocommit=False)) as connection:
                connection.text_factory = _decode
                yield connection
        except sqlite3.DatabaseError as error:
            name = getattr(error, "sqlite_errorname", "")
            if not name.startswith(_UNREADABLE):
                raise
            self._malformed(cause=error)

    def _has_table(self, connection: sqlite3.Connection) -> bool:
        """Dice si la tabla existe; falla si la base de datos no es la esperada.

        Una base de datos de la versión anterior pasa a la actual.
        """
        [version] = connection.execute("PRAGMA user_version").fetchone()
        if version not in (0, _PREVIOUS_SCHEMA_VERSION, _SCHEMA_VERSION):
            self._malformed()
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(tracked_offers)")
        }
        if not columns and version == 0:
            return False
        if version == _PREVIOUS_SCHEMA_VERSION:
            if columns != {"id", *_PREVIOUS_COLUMNS}:
                self._malformed()
            self._migrate(connection)
        elif columns != {"id", *_COLUMNS}:
            self._malformed()
        return True

    def _migrate(self, connection: sqlite3.Connection) -> None:
        """Añade la columna y la versión nuevas en una sola transacción.

        Se confirma en cuanto acaba, también al leer: antes no hay cambios.
        """
        with connection:
            for statement in _MIGRATE:
                connection.execute(statement)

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
            status=self._choice(row, "status", OfferStatus),
            mark=None if row["mark"] is None else self._choice(row, "mark", OfferMark),
            first_seen=self._date(row, "first_seen"),
            last_seen=self._date(row, "last_seen"),
            score=self._score(row),
            description=(
                None if row["description"] is None else self._text(row, "description")
            ),
        )

    def _text(self, row: sqlite3.Row, column: str) -> str:
        value = row[column]
        if not isinstance(value, str):
            self._malformed(field=column)
        return value

    def _choice[Choice: (OfferStatus, OfferMark)](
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
        """La nota guardada; sus tres columnas van todas o ninguna."""
        if all(row[column] is None for column in ("total", "aspects", "fingerprint")):
            return None
        total = row["total"]
        if not isinstance(total, int | float) or not 0 <= total <= 100:
            self._malformed(field="total")
        return StoredScore(
            aspects=self._aspects(row),
            total=float(total),
            fingerprint=self._text(row, "fingerprint"),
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

    def _malformed(
        self, *, field: str | None = None, cause: BaseException | None = None
    ) -> NoReturn:
        fail("store", "malformed", field=field, source=str(self._path), cause=cause)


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
        "url": offer.identity.url,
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
        "fingerprint": None if score is None else score.fingerprint,
        "description": offer.description,
    }
