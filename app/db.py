"""Async MySQL connection pool and transaction helper."""
import os
from contextlib import asynccontextmanager
import asyncmy
from asyncmy.cursors import DictCursor
from dotenv import load_dotenv

load_dotenv()

_pool: asyncmy.Pool | None = None


async def init_pool():
    """Initialize the global asyncmy connection pool."""
    global _pool
    _pool = await asyncmy.create_pool(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        db=os.getenv("MYSQL_DB", "elective_portal"),
        minsize=2,
        maxsize=10,
        charset="utf8mb4",
        init_command="SET time_zone = '+00:00'",
        autocommit=False,
    )


async def close_pool():
    """Close the global asyncmy connection pool."""
    global _pool
    if _pool is not None:
        _pool.close()
        await _pool.wait_closed()
        _pool = None


@asynccontextmanager
async def transaction():
    """Yield a DictCursor inside a managed database transaction."""
    if _pool is None:
        raise RuntimeError("Database pool not initialized.")
    async with _pool.acquire() as conn:
        try:
            async with conn.cursor(DictCursor) as cur:
                yield cur
            await conn.commit()
        except Exception:
            await conn.rollback()
            raise
