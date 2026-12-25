"""Usage:
  python -m dukaan_buddy "Ramesh ko dhai hazaar ka saman udhaar diya, Friday ko dega"
  python -m dukaan_buddy --audio note.wav
"""
import sys

from . import ledger, sarvam
from .check import questions


def main(args):
    if len(args) == 2 and args[0] == "--audio":
        sentence = sarvam.speech_to_text(args[1])
        print("Suna:", sentence)
    elif args:
        sentence = " ".join(args)
    else:
        raise SystemExit(__doc__)

    draft = sarvam.draft_entry(sentence)
    asks = questions(draft)
    if asks:
        print("Abhi save nahi kiya.")
        for ask in asks:
            print("-", ask)
        return

    print(f"{draft['type']} | {draft['party_text'] or '-'} | ₹{draft['amount_rupees']} | {draft['due_text'] or '-'}")
    if input("Likh doon? (haan/nahi) ").strip().lower() in ("haan", "ha", "yes"):
        ledger.save(ledger.connect(), draft)
        print("Likh diya.")
    else:
        print("Nahi likha.")


main(sys.argv[1:])
