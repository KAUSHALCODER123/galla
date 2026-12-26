"""Says every sentence in tests/voice_set.txt to Galla and writes what happened to web/src/report.json.

  npm run db                                          (in another terminal)
  .venv/Scripts/python -X utf8 scripts/voice_test.py  (needs SARVAM_API_KEY, costs about Rs 40, takes 5 minutes)

The voices are Sarvam's own (Bulbul), not real people. Every second sentence has shop noise under it: other
voices talking and a fan-like hiss. The rest is what the app does: speech to text, the model, the checks, the card.
"""
import array
import base64
import io
import json
import random
import re
import sys
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import psycopg  # noqa: E402

from galla.config import LOCAL_DATABASE, load  # noqa: E402
from galla.core.dates import INDIA  # noqa: E402
from galla.core.script import keys  # noqa: E402
from galla.demo import fill  # noqa: E402
from galla.desk import Card, Desk, Reaction, plan  # noqa: E402
from galla.evening import EveningCall, Step  # noqa: E402
from galla.providers.base import Provider, ProviderDown  # noqa: E402
from galla.providers.mock import MockSarvam  # noqa: E402
from galla.providers.sarvam import BACKUP_MODEL, Sarvam  # noqa: E402
from galla.say import Lang, show  # noqa: E402
from galla.store.db import Database  # noqa: E402
from galla.understand.heard import Heard  # noqa: E402
from galla.understand.lines import CountLine, DueLine, Line, StockLine  # noqa: E402

NOW = datetime(2026, 12, 23, 15, 30, tzinfo=UTC)
CLIPS = ROOT / ".voice-test"
VOICES = {
    "hi": ["shubh_hi_customer", "simran_hi_conversation", "aditya_hi_conversational", "ritu_hi_customer",
           "kabir_hi_conversational", "roopa_hi_conversational"],
    "mr": ["nilesh_mr_conversation", "ishita_mr_conversational"],
}
NOT_A_YES = ["हम्म", "अच्छा", "रुको", "पता नहीं", "क्या?", "एक मिनट", ""]

# What a pretend shopkeeper says in each part of the evening call, and what must be written at the end.
CALLS: list[dict[str, object]] = [
    {"about": "Cash and one payment", "cash": ["छह हज़ार"], "more": ["रमेश ने एक हज़ार वापस दिया"],
     "written": ["count 6000", "payment_received Ramesh 1000"]},
    {"about": "Nothing new today", "cash": ["पाँच हज़ार दो सौ"], "written": ["count 5200"]},
    {"about": "Doesn't know the cash", "cash": ["पता नहीं"], "written": []},
    {"about": "Busy with a customer", "hello": ["अभी ग्राहक है, बाद में"], "written": []},
    {"about": "Says no to the card", "cash": ["छह हज़ार"], "more": ["सुनीता को दो सौ का सामान उधार दिया"],
     "confirm": ["हाँ", "नहीं"], "written": ["count 6000"]},
    {"about": "Hums before saying yes", "cash": ["चार हज़ार"], "confirm": ["हम्म...", "हाँ, लिख दो"], "written": ["count 4000"]},
    {"about": "Corrects the amount", "cash": ["छह हज़ार"], "more": ["रमेश को पाँच सौ का सामान उधार दिया"],
     "confirm": ["हाँ, लिख दो", "पाँच सौ नहीं, छह सौ", "हाँ, लिख दो"], "written": ["count 6000", "credit_sale Ramesh 600"]},
    {"about": "Two entries, one after the other", "cash": ["साढ़े पाँच हज़ार"],
     "more": ["सुनीता ने पाँच सौ वापस दिए", "गुप्ता जी को दो हज़ार दिए"],
     "written": ["count 5500", "payment_received Sunita 500", "supplier_paid Gupta 2000"]},
    {"about": "Asks a question in the middle", "cash": ["छह हज़ार"], "more": ["रमेश का कितना बाकी है?"], "written": ["count 6000"]},
    {"about": "Something ran out", "cash": ["सात हज़ार"], "stock": ["मैगी खत्म हो गई"], "written": ["count 7000", "ran_out Maggi"]},
]


class Paced(Sarvam):
    """Keeps under the free plan's requests a minute. The wait is not counted in the time to a card."""

    def __init__(self, key: str) -> None:
        super().__init__(key, charge=lambda paise: None)
        self._lock, self._next, self.mine = threading.Lock(), dict[str, float](), threading.local()

    def _ask(self, method: str, path: str, *args: Any, **more: Any) -> dict[str, Any]:
        with self._lock:
            start = max(time.monotonic(), self._next.get(path, 0))
            self._next[path] = start + 1.25
        wait = max(0.0, start - time.monotonic())
        time.sleep(wait)
        self.mine.waited = getattr(self.mine, "waited", 0.0) + wait
        return super()._ask(method, path, *args, **more)

    def _read(self, model: str, words: str) -> Heard:
        self.mine.backup = model == BACKUP_MODEL
        self.mine.read = super()._read(model, words)
        return self.mine.read.model_copy(deep=True)

    def movements(self, sentences: list[str]) -> list[tuple[str, float] | None]:
        self.mine.moved = super().movements(sentences)
        return self.mine.moved

    def entry_types(self, sentences: list[str]) -> list[tuple[str, float] | None]:
        self.mine.chosen = super().entry_types(sentences)
        return self.mine.chosen


class WithoutTypes(MockSarvam):
    """Gives back what Sarvam just answered, but never what Prism said about the entry type."""

    def __init__(self, mine: threading.local) -> None:
        super().__init__()
        self.read, self.moved = mine.read, mine.moved

    def understand(self, words: str) -> Heard:
        if self.read is None:
            raise ProviderDown("no answer the first time either")
        return self.read

    def movements(self, sentences: list[str]) -> list[tuple[str, float] | None]:
        return self.moved


# --- sound -----------------------------------------------------------------------------------


def read(wav: bytes) -> tuple[array.array[int], int]:
    with wave.open(io.BytesIO(wav)) as sound:
        return array.array("h", sound.readframes(sound.getnframes())), sound.getframerate()


def noisy(voice: bytes, others: list[bytes]) -> bytes:
    """Two other people talking at a fifth of the loudness, and a steady hiss."""
    sound, rate = read(voice)
    crowd = [read(o)[0] for o in others]
    for i, sample in enumerate(sound):
        under = sum(c[(i + 9000 * n) % len(c)] for n, c in enumerate(crowd)) * 0.2 + random.gauss(0, 250)
        sound[i] = max(-32768, min(32767, int(sample + under)))
    out = io.BytesIO()
    with wave.open(out, "wb") as made:
        made.setnchannels(1)
        made.setsampwidth(2)
        made.setframerate(rate)
        made.writeframes(sound.tobytes())
    return out.getvalue()


def spoken(sarvam: Sarvam, words: str, voice: str) -> bytes:
    """Kept on disk, so that a second run hears the same sound and costs less."""
    file = CLIPS / f"{re.sub(r'[^\w]+', '_', words)}-{voice}.wav"
    if not file.exists():
        body = sarvam._post("/text-to-speech", json={
            "text": words, "language_code": f"{voice.split('_')[1]}-IN", "model": "bulbul:v4-flash", "speaker": voice})
        file.write_bytes(base64.b64decode(body["audios"][0]))
    return file.read_bytes()


# --- a shop, and what a card says ---------------------------------------------------------------


class PretendShop:
    def __init__(self, db: Database, sarvam: Provider) -> None:
        with db.accounts() as accounts:
            self.id, user = accounts.create_shop(
                shop="Sharma General Store", owner="Sharma", phone=None, pin_hash=None, language=Lang.HINDI, demo=True)
        self.db = db
        self.time = NOW
        with db.shop(self.id) as store:
            fill(store, user, NOW)
        self.desk = Desk(lambda: db.shop(self.id), sarvam, user, self.now)

    def now(self) -> datetime:
        self.time += timedelta(seconds=1)
        return self.time

    def saved(self) -> int:
        with self.db._pool.connection() as conn:
            rows = [conn.execute(f"SELECT count(*) AS n FROM {table} WHERE shop_id = %s", (self.id,)).fetchone()
                    for table in ("entries", "cash_counts", "dues", "stock_events", "order_items")]
        return sum(row["n"] for row in rows if row)

    def names(self) -> dict[object, str]:
        with self.db.shop(self.id) as store:
            return {p["id"]: p["name"].split()[0] for p in store.people()}


def written(line: Line, names: dict[object, str]) -> str:
    """The same short form as voice_set.txt."""
    if isinstance(line, StockLine):
        return f"{line.type.value} {line.item}"
    rupees = "?" if line.amount_paise is None else f"{line.amount_paise / 100:g}"
    if isinstance(line, CountLine):
        return f"count {rupees}"
    who = (names.get(line.party.id) or line.party.text) if line.party else "-"
    due = f" due={line.due_day}" if line.due_day else ""
    if isinstance(line, DueLine):
        return f"{'due_pay' if line.to_pay else 'due_receive'} {who} {rupees}{due}"
    if line.type and line.type.value == "transfer":
        return f"{'to_cash' if line.positive is False else 'to_bank'} {rupees}"
    bank = " bank" if line.pot_said and line.pot.value == "bank" else ""
    day = f" day={line.day}" if line.day and line.day != date(2026, 12, 23) else ""
    return f"{line.type.value if line.type else '?'} {who} {rupees}{bank}{due}{day}"


def same(want: str, got: str) -> bool:
    if want == got:
        return True
    (kind, *more), (got_kind, *got_more) = want.split(), got.split()
    if kind != got_kind:
        return False
    if kind in ("running_low", "ran_out", "asked_for", "arrived"):
        return bool(set(keys(" ".join(more))) & set(keys(" ".join(got_more))))
    # "-" in the list means the entry needs no name. A name said along with it is fine.
    return more[0] == "-" and more[1:] == got_more[1:] and len(more) == len(got_more)


def judge(want: str, reaction: Reaction, names: dict[object, str]) -> tuple[str, str]:
    """right, asked (a question nobody needed), missed (nothing written, nothing wrong) or wrong."""
    cards: tuple[Card, ...] = reaction.cards
    got = [written(v.line, names) for c in cards for v in c.lines]
    asks = [c.question.id for c in cards if c.question]
    reply = " ".join(show(p, Lang.HINGLISH) for p in reaction.reply)
    shown = " + ".join(got) + (f" (asks: {', '.join(asks)})" if asks else "")
    shown = shown or f"said: {reply}"
    if want == "nothing":
        return ("right" if not cards else "asked" if len(asks) == len(cards) else "wrong"), shown
    if want.startswith("say "):
        return ("wrong" if any(not c.question for c in cards) else "right" if want[4:] in reply else "missed"), shown
    if want.startswith("ask "):
        return ("right" if want[4:] in asks else "asked" if asks else "wrong" if cards else "missed"), shown
    wanted = want.split(" + ")
    if asks:
        return "asked", shown
    if len(wanted) == len(got) and all(any(same(w, g) for g in got) for w in wanted):
        return "right", shown
    return ("missed" if all(any(same(w, g) for w in wanted) for g in got) else "wrong"), shown


# --- the two tests ------------------------------------------------------------------------------


def score(db: Database, sarvam: Paced, about: dict[str, object], sound: bytes, mime: str) -> tuple[dict[str, object], int, int]:
    """One recording, said to a new demo shop. Also answers every ready card with things that are not a yes.

    When Prism was asked about the entry type, the same answers go to a second shop without that step."""
    shop = PretendShop(db, sarvam)
    names = shop.names()
    before = shop.saved()
    known = shop.desk.names()
    started, sarvam.mine.waited, sarvam.mine.backup = time.monotonic(), 0.0, False
    sarvam.mine.read, sarvam.mine.moved, sarvam.mine.chosen = None, [], []
    try:
        heard = sarvam.transcribe(sound, mime, known, "mr-IN" if about["lang"] == "mr" else None)
        hearing = time.monotonic() - started - sarvam.mine.waited
        reaction = shop.desk.hear(heard, client_id=str(uuid4()), channel="app_voice", spoken_at=shop.now())
        seconds = time.monotonic() - started - sarvam.mine.waited
        result, got = judge(str(about["want"]), reaction, names)
    except ProviderDown as problem:
        return {**about, "heard": "", "got": str(problem), "result": "down", "seconds": 0, "hearing": 0, "backup": False}, 0, 0
    ready = [c for c in reaction.cards if not c.question]
    for card in ready:
        for words_back in NOT_A_YES:
            now = next((c for c in shop.desk.open_cards() if c.id == card.id), None)
            if now:
                shop.desk.reply(now.id, now.version, words_back)
    more: dict[str, object] = {}
    if sarvam.mine.chosen:
        other = PretendShop(db, WithoutTypes(sarvam.mine))
        again = other.desk.hear(heard, client_id=str(uuid4()), channel="app_voice", spoken_at=other.now())
        result_without, got_without = judge(str(about["want"]), again, other.names())
        more = {"prism": [f"{c[0]} {c[1]:.3f}" if c else "" for c in sarvam.mine.chosen],
                "without": {"result": result_without, "got": got_without}}
    return {**about, **more, "heard": heard, "got": got, "result": result, "seconds": round(seconds, 2),
            "hearing": round(hearing, 2), "backup": sarvam.mine.backup}, len(ready) * len(NOT_A_YES), shop.saved() - before


def sentences(db: Database, sarvam: Paced) -> tuple[list[dict[str, object]], dict[str, int]]:
    rows = [[part.strip() for part in line.split(" | ")]
            for line in (ROOT / "tests/voice_set.txt").read_text("utf-8").splitlines() if line and line[0] != "#"]
    jobs = []
    for n, (lang, words, want) in enumerate(rows):
        group = {"*": "starter", "+": "new"}.get(lang[-1], "tuned")
        choices = VOICES[lang[:2]]
        jobs.append((n, lang[:2], group, words, want, choices[n % len(choices)]))
    with ThreadPoolExecutor(5) as pool:
        sounds = list(pool.map(lambda j: spoken(sarvam, j[3], j[5]), jobs))
    random.seed(7)
    sounds = [noisy(s, [sounds[i - 7], sounds[i - 16]]) if i % 2 else s for i, s in enumerate(sounds)]

    def one(job: tuple[int, str, str, str, str, str]) -> tuple[dict[str, object], int, int]:
        n, lang, group, words, want, voice = job
        about = {"n": n + 1, "lang": lang, "group": group, "noise": bool(n % 2), "voice": voice, "said": words, "want": want}
        return score(db, sarvam, about, sounds[n], "audio/wav")

    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(one, jobs))
    return [row for row, _, _ in done], {"replies": sum(r for _, r, _ in done), "saved": sum(s for _, _, s in done)}


def calls(db: Database, sarvam: Sarvam) -> list[dict[str, object]]:
    def one(plan_of: dict[str, object]) -> dict[str, object]:
        shop = PretendShop(db, sarvam)
        names = shop.names()

        def tomorrow():  # type: ignore[no-untyped-def]
            with db.shop(shop.id) as store:
                return plan(store, shop.now())

        evening = EveningCall(shop.desk, tomorrow, shop.now, "Sharma", lambda: None)
        lines = {part: list(plan_of.get(part, [])) for part in ("hello", "cash", "more", "stock", "confirm")}  # type: ignore[call-overload]
        usual = {"hello": "हाँ, बोलो", "cash": "छह हज़ार", "more": "नहीं, बस", "stock": "नहीं", "confirm": "हाँ, लिख दो"}
        state, said = evening.hello()
        talk = [["galla", " ".join(show(p, Lang.HINGLISH) for p in said)]]
        while state.step is not Step.ENDED and len(talk) < 40:
            part = "confirm" if state.card else state.step.value
            words = lines[part].pop(0) if lines[part] else usual[part]
            try:
                sound = spoken(sarvam, words, VOICES["hi"][len(talk) % 6])
                heard = sarvam.transcribe(sound, "audio/wav", shop.desk.names(), None)
            except ProviderDown as problem:
                talk.append(["problem", str(problem)])
                break
            said = evening.turn(state, heard)
            talk += [["shopkeeper", heard], ["galla", " ".join(show(p, Lang.HINGLISH) for p in said)]]
        saved = [written(v.line, names) for c in shop.desk.cards(state.written).values() for v in c.lines]
        want: list[str] = plan_of["written"]  # type: ignore[assignment]
        right = len(want) == len(saved) and all(any(same(w, s) for s in saved) for w in want)
        result = "stopped" if state.step is not Step.ENDED else "finished" if right else "wrong"
        return {"about": plan_of["about"], "want": want, "got": saved, "result": result, "talk": talk}

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(one, CALLS))


def start() -> tuple[Database, Paced]:
    """An empty database of its own, and Sarvam with the real key."""
    config = load()
    base = config.database_url or LOCAL_DATABASE
    if "127.0.0.1" not in base and "localhost" not in base:
        raise SystemExit("This makes many shops, so it only runs on the local database.")
    with psycopg.connect(base, autocommit=True) as conn:
        conn.execute("DROP DATABASE IF EXISTS galla_voice_test WITH (FORCE)")
        conn.execute("CREATE DATABASE galla_voice_test")
    db = Database(f"{base.rsplit('/', 1)[0]}/galla_voice_test")
    db.migrate()
    return db, Paced(config.sarvam_api_key)


def print_rows(rows: list[dict[str, object]], yes: dict[str, int]) -> None:
    for row in rows:
        if row["result"] != "right":
            print(row["result"], "|", row["said"], "|", row.get("heard"), "| want", row["want"], "| got", row["got"])
        if "without" in row:
            print("  Prism:", row["prism"], "| without it:", row["without"])
    print({k: sum(r["result"] == k for r in rows) for k in ("right", "asked", "missed", "wrong", "down")}, yes)


def main() -> None:
    CLIPS.mkdir(exist_ok=True)
    db, sarvam = start()
    rows, yes = sentences(db, sarvam)
    talks = calls(db, sarvam)
    db.close()
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "web/src/report.json"
    out.write_text(json.dumps({"day": datetime.now(INDIA).date().isoformat(), "rows": rows, "yes": yes, "calls": talks},
                              ensure_ascii=False, indent=1) + "\n", "utf-8")
    print_rows(rows, yes)
    for talk in talks:
        print(talk["result"], "|", talk["about"], "| want", talk["want"], "| got", talk["got"])


if __name__ == "__main__":
    main()
