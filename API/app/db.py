"""SQLite access through SQLAlchemy Core.

Plain SQL via text() keeps queries readable and portable to Postgres later.
Every connection gets foreign keys on and WAL mode.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from typing import Any, Iterator

from sqlalchemy import Connection, create_engine, event, text

from . import config

engine = create_engine(
    f"sqlite:///{config.DB_PATH.as_posix()}",
    connect_args={"check_same_thread": False, "timeout": 15},
)


@event.listens_for(engine, "connect")
def _pragmas(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON")
    cur.execute("PRAGMA journal_mode = WAL")
    cur.execute("PRAGMA busy_timeout = 15000")
    cur.close()


@contextmanager
def tx() -> Iterator[Connection]:
    """A transaction: commits on success, rolls back on error."""
    with engine.begin() as conn:
        yield conn


def all_(conn: Connection, sql: str, **params: Any) -> list[dict]:
    return [dict(r) for r in conn.execute(text(sql), params).mappings().all()]


def one(conn: Connection, sql: str, **params: Any) -> dict | None:
    r = conn.execute(text(sql), params).mappings().first()
    return dict(r) if r else None


def scalar(conn: Connection, sql: str, **params: Any) -> Any:
    return conn.execute(text(sql), params).scalar()


def insert(conn: Connection, table: str, row: dict) -> dict:
    row = {"id": new_id(), **row}
    cols = ", ".join(row)
    vals = ", ".join(f":{k}" for k in row)
    conn.execute(text(f"INSERT INTO {table} ({cols}) VALUES ({vals})"), row)
    return row


def update(conn: Connection, table: str, where: dict, values: dict) -> int:
    sets = ", ".join(f"{k} = :v_{k}" for k in values)
    cond = " AND ".join(f"{k} = :w_{k}" for k in where)
    params = {f"v_{k}": v for k, v in values.items()} | {f"w_{k}": v for k, v in where.items()}
    return conn.execute(text(f"UPDATE {table} SET {sets} WHERE {cond}"), params).rowcount


def new_id() -> str:
    return str(uuid.uuid4())
