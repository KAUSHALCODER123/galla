"""Connections and migrations."""
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from .accounts import Accounts
from .shop import ShopStore

type Row = dict[str, Any]
MIGRATIONS = Path(__file__).parent / "migrations"


class Database:
    """`size` stays small because the smallest Cloud SQL machine allows few connections."""

    def __init__(self, url: str, size: int = 5) -> None:
        self._pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
            url, min_size=1, max_size=size, open=True, check=ConnectionPool.check_connection, kwargs={"row_factory": dict_row}
        )

    def close(self) -> None:
        self._pool.close()

    @contextmanager
    def shop(self, shop_id: UUID) -> Iterator[ShopStore]:
        """One transaction, limited to one shop. Commits at the end, or rolls everything back."""
        with self._pool.connection() as conn:
            yield ShopStore(conn, shop_id)

    @contextmanager
    def accounts(self) -> Iterator[Accounts]:
        with self._pool.connection() as conn:
            yield Accounts(conn)

    def migrate(self) -> None:
        with self._pool.connection() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(714255)")
            conn.execute("CREATE TABLE IF NOT EXISTS migrations (name TEXT PRIMARY KEY)")
            done = {row["name"] for row in conn.execute("SELECT name FROM migrations")}
            for file in sorted(MIGRATIONS.glob("*.sql")):
                if file.name not in done:
                    conn.execute(file.read_bytes())
                    conn.execute("INSERT INTO migrations (name) VALUES (%s)", (file.name,))
