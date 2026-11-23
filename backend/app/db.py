"""Postgres access: a small connection pool + a hardened read-only executor."""
from __future__ import annotations

import time
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator

import psycopg
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

from .config import settings

_pool: ConnectionPool | None = None


def _configure(conn: psycopg.Connection) -> None:
    register_vector(conn)


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        if not settings.database_url:
            raise RuntimeError("DATABASE_URL_ADMIN is not set (see .env.example)")
        _pool = ConnectionPool(
            settings.database_url, min_size=1, max_size=6, configure=_configure,
            kwargs={"autocommit": False, "prepare_threshold": None},  # pooler-safe
            open=True,
        )
    return _pool


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    with get_pool().connection() as conn:
        yield conn


def admin_connect() -> psycopg.Connection:
    """Direct connection for DDL / ingestion scripts."""
    conn = psycopg.connect(settings.database_url, autocommit=True, prepare_threshold=None)
    try:
        register_vector(conn)
    except psycopg.ProgrammingError:
        pass  # vector extension not created yet
    return conn


def _jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v


def run_readonly(sql: str, params: dict | None = None) -> dict:
    """Execute a SELECT under defence-in-depth:
    READ ONLY transaction + SET LOCAL ROLE app_reader (SELECT-only grants on uni.*)
    + statement_timeout + row cap. Always rolled back."""
    t0 = time.perf_counter()
    with connection() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(f"SET LOCAL statement_timeout = {int(settings.sql_timeout_ms)}")
                cur.execute(f"SET LOCAL ROLE {settings.reader_role}")
                cur.execute("SET LOCAL search_path = uni")
                cur.execute(sql, params or {})
                cols = [d.name for d in cur.description] if cur.description else []
                rows = cur.fetchmany(settings.sql_max_rows)
        finally:
            conn.rollback()
    return {
        "columns": cols,
        "rows": [[_jsonable(v) for v in r] for r in rows],
        "row_count": len(rows),
        "ms": round((time.perf_counter() - t0) * 1000, 1),
    }


def query(sql: str, params: Any = None) -> list[tuple]:
    """App-internal read (retrieval tables) through the pool."""
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        conn.rollback()
    return rows
