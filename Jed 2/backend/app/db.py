from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

import asyncpg

from .config import settings

_pool: Optional[asyncpg.Pool] = None


async def connect(retries: int = 30, delay: float = 2.0) -> asyncpg.Pool:
    """Create the global connection pool and apply the schema idempotently.

    Retries because PostGIS reports healthy (pg_isready) against its temporary
    init server, then restarts — so the first connections can be refused.
    """
    global _pool
    if _pool is not None:
        return _pool

    last_err: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            _pool = await asyncpg.create_pool(
                dsn=settings.database_url, min_size=1, max_size=10
            )
            await _apply_schema(_pool)
            return _pool
        except (OSError, asyncpg.PostgresError) as exc:
            last_err = exc
            print(f"[db] connect attempt {attempt}/{retries} failed: {exc}; retrying in {delay}s")
            await asyncio.sleep(delay)
    raise RuntimeError(f"Could not connect to database after {retries} attempts") from last_err


async def disconnect() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("DB pool not initialized")
    return _pool


async def _apply_schema(p: asyncpg.Pool) -> None:
    """Run the canonical schema.sql. Every statement is idempotent (IF NOT EXISTS)."""
    schema_file = Path(settings.schema_path)
    if not schema_file.exists():
        # Fall back to the in-repo contract path when running outside Docker.
        alt = Path(__file__).resolve().parents[2] / "contract" / "schema.sql"
        if alt.exists():
            schema_file = alt
        else:
            return
    sql = schema_file.read_text()
    async with p.acquire() as conn:
        await conn.execute(sql)
