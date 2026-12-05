"""PostgreSQL-backed queue with transaction-level serialization."""

from __future__ import annotations

import os
import threading

from psycopg_pool import ConnectionPool


_pool: ConnectionPool | None = None
_pool_lock = threading.Lock()


def _get_pool() -> ConnectionPool:
    """Return the shared connection pool for this app process."""
    global _pool

    if _pool is None:
        with _pool_lock:
            if _pool is None:
                database_url = os.environ.get("DATABASE_URL")

                if not database_url:
                    raise RuntimeError("DATABASE_URL is not configured")

                _pool = ConnectionPool(
                    conninfo=database_url,
                    min_size=1,
                    max_size=20,
                    timeout=30,
                    open=True,
                )
                _pool.wait(timeout=30)

    return _pool


def _validate_name(name: str) -> str:
    if "\n" in name:
        raise ValueError("Name must not contain a newline")

    clean_name = name.strip()

    if not clean_name or len(clean_name) > 40:
        raise ValueError("Name must contain between 1 and 40 characters")

    return clean_name


def init_db() -> None:
    """Create the queue tables and the singleton lock row."""
    with _get_pool().connection() as conn:
        # Serialize initialization when multiple replicas start together.
        conn.execute("SELECT pg_advisory_xact_lock(40123056)")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS queue_control (
                id INTEGER PRIMARY KEY CHECK (id = 1)
            )
        """)

        conn.execute("""
            INSERT INTO queue_control (id)
            VALUES (1)
            ON CONFLICT (id) DO NOTHING
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS queue_entries (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                name VARCHAR(40) NOT NULL
            )
        """)


def join(name: str) -> int:
    """Add a person and return their current queue position."""
    clean_name = _validate_name(name)

    with _get_pool().connection() as conn:
        # Every queue operation locks the same row.
        # This serializes joins and takes across all app replicas.
        conn.execute(
            "SELECT id FROM queue_control WHERE id = 1 FOR UPDATE"
        )

        conn.execute(
            "INSERT INTO queue_entries (name) VALUES (%s)",
            (clean_name,),
        )

        result = conn.execute(
            "SELECT COUNT(*) FROM queue_entries"
        ).fetchone()

        return result[0]


def take() -> str:
    """Remove and return the first person in the queue."""
    with _get_pool().connection() as conn:
        conn.execute(
            "SELECT id FROM queue_control WHERE id = 1 FOR UPDATE"
        )

        row = conn.execute("""
            SELECT id, name
            FROM queue_entries
            ORDER BY id
            LIMIT 1
        """).fetchone()

        if row is None:
            raise LookupError("Queue is empty")

        conn.execute(
            "DELETE FROM queue_entries WHERE id = %s",
            (row[0],),
        )

        return row[1]


def queue_length() -> int:
    """Return the current number of waiting people."""
    with _get_pool().connection() as conn:
        result = conn.execute(
            "SELECT COUNT(*) FROM queue_entries"
        ).fetchone()

        return result[0]


def check_connection() -> bool:
    """Check whether PostgreSQL accepts a query."""
    with _get_pool().connection() as conn:
        conn.execute("SELECT 1")

    return True
