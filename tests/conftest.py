import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from galla.api.app import with_services
from galla.api.session import RateLimit, Services
from galla.config import LOCAL_DATABASE, Config
from galla.providers.mock import MockSarvam
from galla.store.db import Database


class Clock:
    """Friday 25 December 2026, 9 PM in India. A second passes at each look, as time does."""

    def __init__(self) -> None:
        self.time = datetime(2026, 12, 25, 15, 30, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.time += timedelta(seconds=1)
        return self.time

    def forward(self, **by: float) -> None:
        self.time += timedelta(**by)


@pytest.fixture(scope="session")
def database() -> Iterator[Database]:
    """A fresh database for each test worker, so workers can run side by side."""
    name = f"galla_test_{os.environ.get('PYTEST_XDIST_WORKER', 'one')}"
    base = os.environ.get("DATABASE_URL") or LOCAL_DATABASE
    if psycopg.conninfo.conninfo_to_dict(base).get("host") not in ("127.0.0.1", "localhost"):
        pytest.exit("Tests only run on a local database. DATABASE_URL points somewhere else.", returncode=2)
    try:
        with psycopg.connect(base, autocommit=True, connect_timeout=5) as conn:
            conn.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
            conn.execute(f"CREATE DATABASE {name}")
    except psycopg.OperationalError:
        pytest.exit("Postgres is not running. Start it with: npm run db", returncode=2)
    db = Database(f"{base.rsplit('/', 1)[0]}/{name}")
    db.migrate()
    yield db
    db.close()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def services(database: Database, clock: Clock) -> Services:
    config = Config(database_url="", mock_sarvam=True, sarvam_api_key="", daily_spend_limit_paise=10000, secure_cookies=False)
    lots = RateLimit(10_000, 60)
    return Services(config, database, MockSarvam(), clock, new_shops=lots, voice=lots, bills=lots)


@pytest.fixture
def visit(services: Services) -> Callable[[], TestClient]:
    """Each call is a new phone with its own cookies."""
    app = with_services(services)
    return lambda: TestClient(app)


@pytest.fixture
def demo(visit: Callable[[], TestClient]) -> TestClient:
    client = visit()
    assert client.post("/api/demo", json={"language": "hi-Latn"}).status_code == 200
    return client
