"""Command line for developers and agents.

  python -m galla say "Ramesh ko dhai hazaar ka saman diya" [--party "Ramesh:500"]
  python -m galla openapi
"""
import argparse
import json
from datetime import UTC, datetime
from uuid import uuid4

from .api.app import app_routes
from .core.dates import shop_day
from .say import Lang, show
from .understand.lines import to_drafts
from .understand.rules import understand
from .understand.settle import Facts, Person, settle


def _person(text: str) -> Person:
    name, _, rupees = text.partition(":")
    balance = int(rupees or 0) * 100
    roles = {"customer"} if balance > 0 else {"supplier"} if balance < 0 else set()
    return Person(uuid4(), name, balance=balance, roles=frozenset(roles))


def main() -> None:
    parser = argparse.ArgumentParser(prog="galla", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    say = commands.add_parser("say", help="show how a sentence is understood, without a model or database")
    say.add_argument("words")
    say.add_argument("--party", action="append", default=[], help="a known person, as Name:rupees they owe")
    commands.add_parser("openapi", help="print the API description")
    args = parser.parse_args()

    if args.command == "openapi":
        print(json.dumps(app_routes.openapi(), indent=1))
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
