"""What Cloud Run and Cloud SQL need from us."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from galla.api.app import with_services
from galla.api.session import RateLimit, Services
from galla.store.db import Database

ROOT = Path(__file__).parents[1]
[TRUSTED] = re.findall(r"FORWARDED_ALLOW_IPS=(\S+)", (ROOT / "Dockerfile").read_text())
PROXY = ("169.254.169.126", 1)


def demo(services: Services, forwarded: str, sender: tuple[str, int] = PROXY) -> int:
    app = ProxyHeadersMiddleware(with_services(services), trusted_hosts=TRUSTED)  # type: ignore[arg-type]
    client = TestClient(app, client=sender)  # type: ignore[arg-type]
    return int(client.post("/api/demo", json={"language": "en"}, headers={"X-Forwarded-For": forwarded}).status_code)


def test_each_visitor_has_their_own_limit(services: Services) -> None:
    services.new_shops = RateLimit(1, 60)
    assert demo(services, "203.0.113.1") == 200
    assert demo(services, "203.0.113.2") == 200
    assert demo(services, "203.0.113.1") == 429


def test_a_made_up_address_does_not_get_round_the_limit(services: Services) -> None:
    services.new_shops = RateLimit(1, 60)
    assert demo(services, "1.1.1.1, 203.0.113.9") == 200
    assert demo(services, "2.2.2.2, 203.0.113.9") == 429  # Google adds the real address last
    assert demo(services, "3.3.3.3", sender=("203.0.113.9", 1)) == 429  # not through Google at all


def test_one_ipv6_phone_is_one_visitor(services: Services) -> None:
    services.new_shops = RateLimit(1, 60)
    assert demo(services, "2001:db8:1:2::5") == 200
    assert demo(services, "2001:db8:1:2:ffff::9") == 429
    assert demo(services, "2001:db8:1:3::5") == 200


@pytest.mark.parametrize("name", [".dockerignore", ".gcloudignore"])
def test_uploads_are_an_allow_list(name: str) -> None:
    lines = (ROOT / name).read_text().split()
    assert "/*" in lines and "**/.env*" in lines and not any(line.startswith("!.env") for line in lines)


def test_the_pool_fits_the_smallest_database(database: Database) -> None:
    assert database._pool.max_size <= 5


def test_the_cloud_sql_socket_link_is_understood() -> None:
    link = "postgresql://galla:p%40ss@/galla?host=/cloudsql/project:asia-south1:galla-db"
    parts = conninfo_to_dict(link)
    assert (parts["host"], parts["dbname"], parts["password"]) == ("/cloudsql/project:asia-south1:galla-db", "galla", "p@ss")
