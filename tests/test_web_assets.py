"""Only the built app may live in the browser cache."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from galla.api import app


def test_only_built_assets_are_immutable(demo: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app, "WEB", tmp_path)
    assets = tmp_path / "assets"
    assets.mkdir()
    (tmp_path / "index.html").write_bytes(b"home")
    (assets / "index-abcdef.js").write_bytes(b"example" * 1000)
    (assets / "font-abcdef.woff2").write_bytes(b"font")
    path = "/assets/index-abcdef.js"
    compressed = demo.get(path, headers={"Accept-Encoding": "br, gzip"})
    assert compressed.headers["content-encoding"] == "gzip"
    assert "immutable" in compressed.headers["cache-control"]
    assert compressed.headers["content-type"].startswith("text/javascript")
    plain = demo.get(path, headers={"Accept-Encoding": "gzip;q=0"})
    assert "content-encoding" not in plain.headers
    assert plain.headers["vary"] == compressed.headers["vary"] == "Accept-Encoding"
    assert plain.content == compressed.content == b"example" * 1000
    font = demo.get("/assets/font-abcdef.woff2")
    assert "immutable" in font.headers["cache-control"] and "content-encoding" not in font.headers
    assert demo.get("/khata").headers["cache-control"] == "no-cache"
    assert demo.get("/api/home").headers["cache-control"] == "no-store"
