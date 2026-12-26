"""Real people read the sentences in tests/real_voice_set.txt. This scores them the way voice_test.py does.

  .venv/Scripts/python -X utf8 scripts/real_voices.py messages   (makes one WhatsApp message for each reader)
  npm run db                                                     (in another terminal)
  .venv/Scripts/python -X utf8 scripts/real_voices.py try        (scores and prints. Costs about Rs 10 for 60 clips)
  .venv/Scripts/python -X utf8 scripts/real_voices.py publish    (the same, and writes web/src/people.json for /report)

Each reader's voice notes go in .voice-test/people/<set>/. That folder is never uploaded to GitHub.
Fifteen files are taken in the order they were sent. If one is missing or was read wrongly, delete it and name the
others by their sentence number, such as 7.ogg. The report says how many were left out.
"""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from voice_test import CLIPS, INDIA, ROOT, print_rows, score, start

PEOPLE = CLIPS / "people"
MIMES = {".ogg": "audio/ogg", ".opus": "audio/ogg", ".m4a": "audio/mp4", ".mp4": "audio/mp4", ".aac": "audio/aac",
         ".mp3": "audio/mpeg", ".wav": "audio/wav", ".webm": "audio/webm"}
QUIET = 8  # the first eight are read in a quiet place, the rest with noise around

MESSAGE = """Namaste! Ek chhoti si madad chahiye, 5 minute lagenge.

Galla ek app hai: dukaandaron ke liye bolne wala khata. Neeche 15 vaakya hain. Har vaakya ka ek alag WhatsApp voice note bhejiye, isi order mein, kul 15.

- Waise boliye jaise dukaan par bolte hain. Number mat boliye, sirf vaakya.
- 1 se 8: shaant jagah par.
- 9 se 15: jahan aas paas awaaz ho, jaise TV, sadak ya bazaar.
- Galti ho jaye to voice note delete karke dobara bhejiye.

Naam aur paise sab banawati hain. Aapki awaaz sirf test ke liye hai: Sarvam AI use shabdon mein badlega. Hum recording kahin nahi daalenge. Test ke page par sirf likhe hue shabd aur result dikhenge, aapka naam nahi. Theek lage tabhi bhejiye.

{sentences}

Dhanyavaad!
"""


def sets() -> dict[str, list[tuple[str, str, str]]]:
    """Set letter to its (group, words, expected) rows, in reading order."""
    out = dict[str, list[tuple[str, str, str]]]()
    for line in (ROOT / "tests/real_voice_set.txt").read_text("utf-8").splitlines():
        if line and line[0] != "#":
            name, words, want = (part.strip() for part in line.split(" | "))
            out.setdefault(name[0], []).append(("starter" if name.endswith("*") else "new", words, want))
    return out


def order(name: str) -> list[int]:
    """WhatsApp puts the date and time, or a running number, in the file name."""
    numbers = [int(n) for n in re.findall(r"\d+", name)]
    late = re.search(r"at (\d+)\.\d+\.\d+\s*([AP])M", name, re.I)
    if late:  # 12-hour clock
        numbers[3] = int(late[1]) % 12 + (12 if late[2].upper() == "P" else 0)
    return numbers


def clips(name: str, files: list[Path], count: int) -> dict[int, Path]:
    """Which file is which sentence, counted from 0. Stops when it can't be sure."""
    if files and all(f.stem.isdigit() for f in files):
        numbered = {int(f.stem) - 1: f for f in files}
        if len(numbered) == len(files) and set(numbered) <= set(range(count)):
            return numbered
    elif len(files) == count and len({tuple(order(f.name)) for f in files}) == count:
        return dict(enumerate(sorted(files, key=lambda f: order(f.name))))
    raise SystemExit(f"Set {name} has {len(files)} recordings and I can't tell which is which. "
                     f"Keep one for each sentence and name them 1 to {count}, such as 7.ogg.")


def messages() -> None:
    for name, rows in sets().items():
        folder = PEOPLE / name
        folder.mkdir(parents=True, exist_ok=True)
        lines = "\n".join(f"{n}. {words}" for n, (_, words, _) in enumerate(rows, 1))
        (folder / "message.txt").write_text(MESSAGE.format(sentences=lines), "utf-8")
        print(folder / "message.txt")


def main(publish: bool) -> None:
    jobs, left_out, readers = list[tuple[dict[str, object], Path]](), 0, 0
    for name, rows in sets().items():
        files = [f for f in (PEOPLE / name).glob("*") if f.suffix.lower() in MIMES]
        if not files:
            continue
        chosen = clips(name, files, len(rows))
        readers += 1
        left_out += len(rows) - len(chosen)
        for i, file in sorted(chosen.items()):
            group, words, want = rows[i]
            jobs.append(({"n": len(jobs) + 1, "lang": "mr" if name == "E" else "hi", "group": group, "noise": i >= QUIET,
                          "voice": name, "said": words, "want": want}, file))
    if not jobs:
        raise SystemExit(f"No recordings yet. Put them in {PEOPLE}\\A, B, C, D or E.")
    db, sarvam = start()
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(lambda j: score(db, sarvam, j[0], j[1].read_bytes(), MIMES[j[1].suffix.lower()]), jobs))
    db.close()
    found, yes = [row for row, _, _ in done], {"replies": sum(r for _, r, _ in done), "saved": sum(s for _, _, s in done)}
    for row in found:  # to see at a glance whether each file is the sentence we think it is
        print(row["voice"], row["n"], "|", row["said"], "|", row["heard"])
    print()
    print_rows(found, yes)
    if publish:
        (ROOT / "web/src/people.json").write_text(json.dumps(
            {"day": datetime.now(INDIA).date().isoformat(), "readers": readers, "left_out": left_out, "rows": found, "yes": yes},
            ensure_ascii=False, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["messages"]:
            messages()
        case ["try" | "publish" as word]:
            main(publish=word == "publish")
        case _:
            raise SystemExit(__doc__)
