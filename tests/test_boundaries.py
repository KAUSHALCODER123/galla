"""Keeps the structure in AGENTS.md true. Each message says where the code belongs instead."""
import ast
import re
import sys
from pathlib import Path

import pytest

from galla.core.entries import EntryType
from galla.say import MESSAGES
from galla.understand.heard import StockType
from galla.understand.settle import _ANYTHING, _GOODS_OR_CASH, _WHO_GAVE, _WHO_GOT, _WHO_WE_TOOK_FROM

ROOT = Path(__file__).parents[1] / "galla"
FILES = list(ROOT.rglob("*.py"))


def imports(file: Path) -> set[str]:
    """Absolute names, such as galla.core.dates or httpx."""
    package = ["galla", *file.relative_to(ROOT).parent.parts]
    found: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = ".".join([*base, *([node.module] if node.module else [])])
            found |= {module} if node.module else {f"{module}.{alias.name}" for alias in node.names}
    return found


ALLOWED = {
    "core": ("galla.core",),
    "understand": ("galla.core", "galla.understand", "pydantic"),
    "providers": ("galla.core", "galla.understand", "galla.providers", "pydantic", "httpx"),
    "store": ("galla.core", "galla.store", "psycopg", "psycopg_pool"),
}


@pytest.mark.parametrize("layer", ALLOWED)
def test_layers_import_only_what_is_below_them(layer: str) -> None:
    for file in (ROOT / layer).rglob("*.py"):
        for name in imports(file):
            fine = name.split(".")[0] in sys.stdlib_module_names or name.startswith(ALLOWED[layer])
            assert fine, f"{file.name} imports {name}. {layer}/ may use only {ALLOWED[layer]}: pass the value in instead."


@pytest.mark.parametrize("file", FILES, ids=lambda f: str(f.relative_to(ROOT)))
def test_house_rules(file: Path) -> None:
    text, where = file.read_text(encoding="utf-8"), file.relative_to(ROOT).as_posix()
    if not where.startswith("store/"):
        assert ".execute(" not in text, f"{where}: SQL belongs in galla/store/shop.py, where shop_id is always applied."
    if where != "config.py":
        assert "os.environ" not in text and "getenv" not in text, f"{where}: read settings through galla/config.py."
    if where not in ("api/session.py", "__main__.py"):
        assert "datetime.now(" not in text, f"{where}: take the time from Services.now so tests can move the clock."
    assert "float(" not in text or where in ("providers/sarvam.py",), f"{where}: money is whole paise. Use int or Fraction."


def test_every_query_in_the_shop_store_is_limited_to_the_shop() -> None:
    text = (ROOT / "store/shop.py").read_text(encoding="utf-8")
    for sql in re.findall(r'f?"""(.*?)"""|f?"((?:SELECT|UPDATE|DELETE|INSERT)[^"]*)"', text, flags=re.DOTALL):
        query = sql[0] or sql[1]
        if re.match(r"\s*(SELECT|UPDATE|DELETE|INSERT|WITH)\b", query) and "set_config" not in query:
            assert "%(shop)s" in query, f"This query is not limited to one shop: {query[:80]}"


def test_every_sentence_has_the_same_blanks_in_each_language() -> None:
    for key, versions in MESSAGES.items():
        blanks = [set(re.findall(r"{(\w+)}", v)) for v in versions]
        assert blanks[0] == blanks[1] == blanks[2], key


def test_every_phrase_used_in_code_exists() -> None:
    used = {m for f in FILES for m in re.findall(r'phrase\(\s*"(\w+)"', f.read_text(encoding="utf-8"))}
    used |= {f"did_{kind.value}" for kind in (*EntryType, *StockType)}
    used |= {f"choose_{kind.value}" for kind in (*_ANYTHING, *_GOODS_OR_CASH, *_WHO_GAVE, *_WHO_GOT, *_WHO_WE_TOOK_FROM)}
    assert used <= set(MESSAGES), used - set(MESSAGES)


def test_words_we_never_use_with_shopkeepers() -> None:
    banned = ("defaulter", "profit", "munafa", "loan le", "chori", "encrypted", "ledger", "transaction", "receivable")
    for key, versions in MESSAGES.items():
        for version in versions:
            assert not any(word in version.lower() for word in banned), key
