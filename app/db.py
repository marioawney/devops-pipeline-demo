"""Database access.

One short-lived connection per call instead of a pool. For a demo this keeps
the code small, and it means the app recovers by itself when Postgres
restarts. A connection pool is the next step at real traffic (see README).
"""
from __future__ import annotations

import os
from typing import Any

import psycopg
from psycopg.rows import dict_row

CONNECT_TIMEOUT_SECONDS = int(os.environ.get("DB_CONNECT_TIMEOUT_SECONDS", "3"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id         BIGSERIAL PRIMARY KEY,
    name       TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def dsn() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


async def _connect() -> psycopg.AsyncConnection:
    return await psycopg.AsyncConnection.connect(
        dsn(),
        connect_timeout=CONNECT_TIMEOUT_SECONDS,
        row_factory=dict_row,
    )


async def init_schema() -> None:
    async with await _connect() as conn:
        await conn.execute(SCHEMA)
        await conn.commit()


async def ping() -> None:
    async with await _connect() as conn:
        await conn.execute("SELECT 1")


async def list_items(limit: int = 50) -> list[dict[str, Any]]:
    async with await _connect() as conn:
        cur = await conn.execute(
            "SELECT id, name, created_at FROM items ORDER BY id DESC LIMIT %s",
            (limit,),
        )
        return list(await cur.fetchall())


async def create_item(name: str) -> dict[str, Any]:
    async with await _connect() as conn:
        cur = await conn.execute(
            "INSERT INTO items (name) VALUES (%s) RETURNING id, name, created_at",
            (name,),
        )
        row = await cur.fetchone()
        await conn.commit()
        return dict(row)


async def get_item(item_id: int) -> dict[str, Any] | None:
    async with await _connect() as conn:
        cur = await conn.execute(
            "SELECT id, name, created_at FROM items WHERE id = %s",
            (item_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None
