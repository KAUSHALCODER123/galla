"""Command line for developers and agents.

  python -m galla say "Ramesh ko dhai hazaar ka saman diya" [--party "Ramesh:500"]
  python -m galla openapi
  python -m galla live
  python -m galla month-agent
"""
import argparse
import io
import json
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from .api.app import app_routes
from .config import load
from .core.dates import shop_day
from .providers.base import ProviderDown
from .providers.mock import SAMPLE_BILL
from .providers.month_agent import deploy
from .providers.sarvam import BACKUP_MODEL, Sarvam
from .say import Lang, show
from .understand.lines import to_drafts
from .understand.rules import understand
from .understand.settle import Facts, Person, settle


def _person(text: str) -> Person:
    name, _, rupees = text.partition(":")
    balance = int(rupees or 0) * 100
    roles = {"customer"} if balance > 0 else {"supplier"} if balance < 0 else set()
    return Person(uuid4(), name, balance=balance, roles=frozenset(roles))


def live() -> None:
    """Say a sentence, hear it back, understand it and check the direction, all on the real API."""
    config = load()
    if not config.sarvam_api_key:
        raise SystemExit("Put SARVAM_API_KEY in .env first.")
    sarvam = Sarvam(config.sarvam_api_key, charge=lambda paise: None)

    def step[T](name: str, call: Callable[[], T]) -> T:
        started = time.monotonic()
        try:
            result = call()
        except ProviderDown as problem:
            raise SystemExit(f"FAIL {name}: {problem}") from problem
        shown = f"{len(result)} bytes" if isinstance(result, bytes) else result
        print(f"ok   {name} ({time.monotonic() - started:.1f}s): {shown}")
        return result

    audio = step("Bulbul v4 Flash, text to speech", lambda: sarvam.speak("रमेश को ढाई हज़ार का सामान उधार दिया", "hi-IN"))
    words = step("Saaras v4, speech to text", lambda: sarvam.transcribe(audio or b"", "audio/mpeg", ["Ramesh"], None))
    heard = step("Sarvam 105B, words to a draft", lambda: sarvam.understand(words))
    if [(e.type, e.amount_rupees) for e in heard.entries] != [("credit_sale", 2500)]:
        raise SystemExit("FAIL Sarvam 105B read the sentence wrongly")
    backup = step("Token Factory, the backup model", lambda: sarvam._read(BACKUP_MODEL, words))
    if [(e.type, e.amount_rupees) for e in backup.entries] != [("credit_sale", 2500)]:
        raise SystemExit("FAIL the backup model read the sentence wrongly")
    [opinion] = step("Prism, which way the money went", lambda: sarvam.movements([words]))
    if opinion is None or opinion[0] != "goods_went_out":
        raise SystemExit("FAIL Prism read the sentence wrongly")
    [kind] = step("Prism, which entry type", lambda: sarvam.entry_types([words]))
    if kind is None or kind[0] != "credit_sale":
        raise SystemExit("FAIL Prism chose the wrong entry type")
    day, _ = step("Dictate, a whole day into lines", lambda: sarvam.split_day(audio or b"", "audio/mpeg", ["Ramesh"], None))
    if len(day) != 1 or "2500" not in day[0].replace(",", ""):
        raise SystemExit("FAIL Dictate changed what was said")
    photo = Path("web/public/samples/bill.jpg").read_bytes()
    bill = step("Document AI, bill photo to a draft", lambda: sarvam.read_bill(photo, "image/jpeg", 1, str(uuid4())))
    if bill.model_copy(update={"unsure": []}) != SAMPLE_BILL:
        raise SystemExit("FAIL Document AI read the bill wrongly")


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows pipes default to cp1252, which has no Hindi
    parser = argparse.ArgumentParser(prog="galla", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    say = commands.add_parser("say", help="show how a sentence is understood, without a model or database")
    say.add_argument("words")
    say.add_argument("--party", action="append", default=[], help="a known person, as Name:rupees they owe")
    commands.add_parser("try-results", help="print first-time trial results for the README, excluding tests")
    commands.add_parser("openapi", help="print the API description")
    commands.add_parser("live", help="run every Sarvam call once with the key in .env (costs about Rs 2)")
    commands.add_parser("month-agent", help="create or update the monthly summary agent at Sarvam and deploy it")
    args = parser.parse_args()

    if args.command == "try-results":
        from .store.db import Database
        from .trials import report

        db = Database(load().database_url)
        try:
            with db.accounts() as accounts:
                print(report(accounts.trial_results()))
        finally:
            db.close()
        return
    if args.command == "openapi":
        print(json.dumps(app_routes.openapi(), indent=1))
        return
    if args.command == "month-agent":
        agent = deploy(load().sarvam_api_key, Path("cowork/agent.md").read_text(encoding="utf-8"))
        print(f"Deployed. Put this in .env: MONTH_AGENT_ID={agent}")
        return
    if args.command == "live":
        live()
        return
    now = datetime.now(UTC)
    facts = Facts(today=shop_day(now), spoken_at=now, people=[_person(p) for p in args.party])
    heard = understand(args.words)
    print("intent:", heard.intent, "| question:", heard.question.kind if heard.question else "-")
    for draft in to_drafts(heard, args.words, now):
        for line in draft.lines:
            question = settle(line, facts)
            print(line.model_dump_json(exclude_defaults=True))
            print("  asks:", show(question.ask, Lang.HINGLISH) if question else "nothing, ready to confirm")


main()
