"""The web server: API routes, and the built web app from the same address."""
import gzip
import io
from datetime import time, timedelta
from functools import lru_cache
from math import ceil
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic, sleep
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, File, Form, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from .. import desk as desks
from ..core.dates import shop_day
from ..core.entries import EntryType
from ..core.phrase import Phrase, phrase
from ..core.plan import Plan, still_open
from ..core.stock import Insight, Signal, insight, order_like_last_time, sold_at_a_festival, wanted_count
from ..demo import fill
from ..desk import DeskError, Reaction
from ..evening import CallState, EveningCall, Step
from ..month import MonthPage, khata_file
from ..providers.base import ProviderDown
from ..say import Lang, Spoken, show, show_date
from ..store.accounts import PhoneTaken, hash_token
from ..store.shop import Row
from ..understand.message import is_secret
from ..understand.reading import language_of
from . import mcp
from . import schemas as s
from . import show as view
from .session import COOKIE, KEY_START, Services, ServicesDep, Shop, ShopDep, hash_pin, pin_matches, set_session, visitor

CONSENT_VERSION = "2026-12-25"
MAX_AUDIO = 2_000_000
MAX_DAY_AUDIO = 5_000_000  # 5 minutes from a phone is 1 to 3 MB
MAX_BILL = 10_000_000
MAX_BILL_PAGES = 5
MAX_KEPT, MOST_KEPT = 5_000_000, 30  # bytes in one kept bill, and kept bills in one shop
KEEP_VOICE = timedelta(days=30)
PASS_LASTS = timedelta(minutes=10)
AGENT_WAITS = 8.0  # seconds. Sarvam waits 15
AUDIO_TYPES = {"audio/webm", "audio/ogg", "audio/mp4", "audio/wav", "audio/x-wav", "audio/mpeg", "audio/aac"}
WEB = Path(__file__).parents[2] / "web" / "dist"
STATUS = {
    "signed_out": 401, "wrong_pin": 401, "locked": 429, "too_many": 429, "not_found": 404, "phone_taken": 409,
    "changed_elsewhere": 409, "already_closed": 409, "already_an_undo": 409, "not_clear_yet": 409,
    "only_undo": 409, "nothing_changed": 409,
    "no_voice_consent": 403, "voice_down": 503, "bad_audio": 415, "call_ended": 409,
    "bill_down": 503, "translate_down": 503, "bad_bill": 415, "bill_too_long": 413, "bill_locked": 415, "too_many_kept": 409,
    "month_down": 503, "month_too_many": 429, "month_empty": 409,
}

app_routes = FastAPI(title="Galla", docs_url=None, redoc_url=None)
get, post, put, delete = app_routes.get, app_routes.post, app_routes.put, app_routes.delete


# --- signing in -----------------------------------------------------------------------------


@post("/api/shops")
def create_shop(body: s.NewShop, request: Request, response: Response, use: ServicesDep) -> s.Me:
    use.new_shops.check(visitor(request))
    pin_hash = hash_pin(body.pin)
    try:
        with use.db.accounts() as accounts:
            shop_id, user_id = accounts.create_shop(
                shop=body.shop, owner=body.owner, phone=f"+91{body.phone}", pin_hash=pin_hash, language=body.language
            )
    except PhoneTaken as error:
        raise DeskError("phone_taken") from error
    with use.db.shop(shop_id) as store:
        store.add_consent(user_id, "data_use", CONSENT_VERSION)
        if body.voice_ok:
            store.add_consent(user_id, "voice_recording", CONSENT_VERSION)
    set_session(response, use, shop_id, user_id)
    return me(Shop(shop_id, user_id, body.shop, body.owner, body.language, False, use))


@post("/api/demo")
def start_demo(body: s.DemoStart, request: Request, response: Response, use: ServicesDep) -> s.Me:
    """A private copy of the demo shop for this visitor, or an empty shop to try with their own words."""
    use.new_shops.check(visitor(request))
    name, owner = ("Meri Dukaan", "Dukaandaar") if body.empty else ("Sharma General Store", "Sharma")
    with use.db.accounts() as accounts:
        shop_id, user_id = accounts.create_shop(
            shop=name, owner=owner, phone=None, pin_hash=None, language=body.language, demo=True
        )
    with use.db.shop(shop_id) as store:
        store.add_consent(user_id, "data_use", CONSENT_VERSION)
        store.add_consent(user_id, "voice_recording", CONSENT_VERSION)
        if not body.empty:
            fill(store, user_id, use.now())
    set_session(response, use, shop_id, user_id)
    return me(Shop(shop_id, user_id, name, owner, body.language, True, use))


@post("/api/try")
def start_trial(body: s.TrialStart, request: Request, use: ServicesDep) -> s.TrialSession:
    if not body.consent:
        raise DeskError("consent_required")
    use.new_shops.check(visitor(request))
    test = body.test or use.config.mock_sarvam
    with use.db.accounts() as accounts:
        shop_id, user_id = accounts.create_shop(
            shop="Sharma General Store", owner="Sharma", phone=None, pin_hash=None, language=Lang.HINGLISH, demo=True,
        )
    with use.db.shop(shop_id) as store:
        store.add_consent(user_id, "data_use", CONSENT_VERSION)
        store.add_consent(user_id, "voice_recording", CONSENT_VERSION)
        fill(store, user_id, use.now())
        store.begin_trial("test" if test else "participant", "try-v1", use.now())
    with use.db.accounts() as accounts:
        token = accounts.start_session(shop_id, user_id, use.now())
    return s.TrialSession(token=token, test=test)


@post("/api/try/task")
def trial_task(body: s.TrialAction, shop: ShopDep) -> s.TrialStatus:
    with shop.open() as store:
        store.lock()
        current = store.trial_task(body.task)
        if current is None:
            raise DeskError("not_found")
        if current["done"] is not None:
            return s.TrialStatus(done=current["done"])
        if body.action == "stuck":
            store.stuck_on(body.task, body.screen)
            return s.TrialStatus(done=None)
        now = shop.services.now()
        if body.action == "skip" and body.task == 2:
            done = False
        elif body.task == 2:
            done = body.rupees is not None and body.rupees * 100 == desks.plan(store, now).gap
        elif body.task == 1:
            done = store.trial_entry(1, "Ramesh", EntryType.CREDIT_SALE, 50000)
        else:
            done = store.trial_entry(3, "Sunita", EntryType.PAYMENT_RECEIVED, 30000)
        if not done and body.action == "check":
            return s.TrialStatus(done=None)
        seconds = max(0, round((now - current["started_at"]).total_seconds()))
        store.finish_task(body.task, done, seconds)
        if body.task < 3:
            store.start_task(body.task + 1, now)
        return s.TrialStatus(done=done)


@post("/api/try/feedback")
def trial_feedback(body: s.TrialFeedback, shop: ShopDep) -> None:
    with shop.open() as store:
        last = store.trial_task(3)
        if last is None or last["done"] is None:
            raise DeskError("not_found")
        store.finish_trial(body.role, body.feedback or None, body.daily, shop.services.now())


@post("/api/login")
def login(body: s.Login, response: Response, use: ServicesDep) -> s.Me:
    problem = "wrong_pin"
    user = None
    with use.db.accounts() as accounts:
        user = accounts.user_by_phone(f"+91{body.phone}")
        if user and user["locked_until"] and user["locked_until"] > use.now():
            problem, user = "locked", None
        elif user and not pin_matches(user["pin_hash"], body.pin):
            accounts.wrong_pin(user["id"], use.now())
            user = None
        elif user:
            accounts.right_pin(user["id"])
    if user is None:
        raise DeskError(problem)
    set_session(response, use, user["shop_id"], user["id"])
    with use.db.accounts() as accounts:
        row = accounts.shop_of(user["id"])
    return me(Shop(user["shop_id"], user["id"], row["shop"], row["owner"], Lang(row["language"]), row["is_demo"], use))


@post("/api/logout", status_code=204)
def logout(request: Request, response: Response, use: ServicesDep) -> None:
    if token := request.cookies.get(COOKIE):
        with use.db.accounts() as accounts:
            accounts.end_session(token)
    response.delete_cookie(COOKIE)


@get("/api/me")
def me(shop: ShopDep) -> s.Me:
    with shop.services.db.accounts() as accounts:
        accounts.delete_old_voice(shop.services.now())
        accounts.delete_old_month_pages(shop_day(shop.services.now()))
    with shop.open() as store:
        settings, voice_ok = store.settings(), store.has_consent("voice_recording")
        keep_voice, helper_on = store.has_consent("keep_voice"), store.has_helper_key()
        now = shop.services.now()
        ring = desks.next_call(store, now)
    return s.Me(
        shop=shop.name, owner=shop.owner, language=Lang(settings["language"]), is_demo=shop.is_demo, voice_ok=voice_ok,
        keep_voice=keep_voice, helper_on=helper_on, mock=shop.services.config.mock_sarvam,
        live_calls=shop.services.agent is not None, month_page=shop.services.month is not None,
        rings_in=max(0, ceil((ring - now).total_seconds())) if ring else None,
        keep_aside_rupees=settings["keep_aside_paise"] // 100,
    )


# --- saying things --------------------------------------------------------------------------


def _heard(reaction: Reaction, lang: Lang) -> s.Heard:
    return s.Heard(
        words=reaction.words,
        cards=[view.card(c, lang) for c in reaction.cards if c.status == "open"],
        reply=view.spoken(reaction.reply, lang) if reaction.reply else None,
    )


def _aloud(shop: Shop, heard: s.Heard) -> s.Heard:
    """Starts on the voice before the app asks for it. The app always reads this sentence out."""
    first = heard.reply or (heard.cards[0].say if heard.cards else None)
    if first:
        shop.services.voices.ask(first.speech, shop.lang.spoken_code)
    return heard


@post("/api/words")
def say_words(body: s.Say, shop: ShopDep) -> s.Heard:
    shop.services.voice.check(str(shop.id))
    spoken_at = shop.services.now() - timedelta(seconds=body.age_seconds)
    reaction = shop.desk().hear(body.words, client_id=body.client_id, channel="app_text", spoken_at=spoken_at)
    return _heard(reaction, shop.lang)


@post("/api/first-names")
def first_names(body: s.Say, shop: ShopDep) -> s.Heard:
    return _heard(shop.desk().first_names(body.words, client_id=body.client_id), shop.lang)


def _hint(lang: Lang) -> str | None:
    """Hindi, Hinglish and English speakers mix languages, so there Saaras decides for itself."""
    return None if lang in (Lang.HINGLISH, Lang.HINDI, Lang.ENGLISH) else lang.spoken_code


def _recording(shop: Shop, audio: UploadFile, longest: int) -> tuple[bytes, str]:
    with shop.open() as store:
        if not store.has_consent("voice_recording"):
            raise DeskError("no_voice_consent")
    mime = (audio.content_type or "").split(";")[0]
    data = audio.file.read(longest + 1)
    if mime not in AUDIO_TYPES or not data or len(data) > longest:
        raise DeskError("bad_audio")
    return data, mime


def _listen(shop: Shop, audio: UploadFile) -> str:
    """Speech to text, for words that are not kept with their sound."""
    return _words(shop, *_recording(shop, audio, MAX_AUDIO))


def _words(shop: Shop, data: bytes, mime: str) -> str:
    shop.services.voice.check(str(shop.id))
    try:
        return shop.services.provider.transcribe(data, mime, shop.desk().names(), _hint(shop.lang))
    except ProviderDown as error:
        raise DeskError("voice_down") from error


@post("/api/voice")
def say_voice(
    audio: Annotated[UploadFile, File()],
    client_id: Annotated[s.ClientId, Form()],
    shop: ShopDep,
    age_seconds: Annotated[s.Age, Form()] = 0,
) -> s.Heard:
    desk = shop.desk()
    if repeat := desk.already_heard(client_id):
        return _heard(repeat, shop.lang)
    spoken_at = shop.services.now() - timedelta(seconds=age_seconds)
    data, mime = _recording(shop, audio, MAX_AUDIO)
    reaction = desk.hear(_words(shop, data, mime), client_id=client_id, channel="app_voice", spoken_at=spoken_at)
    if reaction.cards:
        with shop.open() as store:
            if store.has_consent("keep_voice"):
                store.keep_voice(client_id, mime, data, shop.services.now() + KEEP_VOICE)
    heard = _heard(reaction, shop.lang)
    return _aloud(shop, heard) if age_seconds < 30 else heard  # an old note that waited for the network is not read out


@post("/api/day")
def say_whole_day(
    audio: Annotated[UploadFile, File()], client_id: Annotated[s.ClientId, Form(max_length=60)], shop: ShopDep,
    request: Request, age_seconds: Annotated[s.Age, Form()] = 0,
) -> s.Heard:
    """The whole day in one recording of up to 5 minutes. Sarvam's copy is deleted once it is read."""
    data, mime = _recording(shop, audio, MAX_DAY_AUDIO)
    desk = shop.desk()
    if desk.already_heard(f"{client_id}-0") is None:
        shop.services.bills.check(visitor(request))
    spoken_at = shop.services.now() - timedelta(seconds=age_seconds)
    try:
        heard = desk.hear_day(data, mime, _hint(shop.lang), client_id=client_id, spoken_at=spoken_at)
    except ProviderDown as error:
        raise DeskError("voice_down") from error
    return _heard(heard, shop.lang)


def _bill_pages(data: bytes) -> tuple[str, int]:
    """The real file type, judged by its first bytes, and how many pages will be read."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", 1
    if data.startswith(b"\x89PNG\r\n"):
        return "image/png", 1
    if not data.startswith(b"%PDF"):
        raise DeskError("bad_bill")
    # Keep the PDF parser off the startup path for every other request.
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        pdf = PdfReader(io.BytesIO(data))
        if pdf.is_encrypted:
            raise DeskError("bill_locked")
        pages = len(pdf.pages)
    except (PyPdfError, ValueError, KeyError, TypeError) as error:
        raise DeskError("bad_bill") from error
    if not 0 < pages <= MAX_BILL_PAGES:
        raise DeskError("bill_too_long")
    return "application/pdf", pages


@post("/api/bills")
def read_bill(
    file: Annotated[UploadFile, File()], client_id: Annotated[s.ClientId, Form()], shop: ShopDep, request: Request
) -> s.Heard:
    """A photo or PDF of a bill or loan paper. It is read by Sarvam and not kept here."""
    if repeat := shop.desk().already_heard(client_id):
        return _heard(repeat, shop.lang)
    shop.services.bills.check(visitor(request))
    data = file.file.read(MAX_BILL + 1)
    if len(data) > MAX_BILL:
        raise DeskError("bill_too_long")
    mime, pages = _bill_pages(data)
    try:
        read = shop.desk().read_bill(data, mime, pages, client_id=client_id, shop=shop.name, owner=shop.owner)
    except ProviderDown as error:
        raise DeskError("bill_down") from error
    return _aloud(shop, _heard(read, shop.lang))


@get("/api/originals")
def originals(shop: ShopDep) -> list[s.Original]:
    """The bills the shopkeeper asked to keep."""
    with shop.open() as store:
        kept = store.originals()
    return [s.Original(id=o["id"], words=o["words"], day=show_date(shop_day(o["kept_at"]), shop.lang)) for o in kept]


@put("/api/originals/{draft_id}", status_code=204)
def keep_original(draft_id: UUID, file: Annotated[UploadFile, File()], shop: ShopDep) -> None:
    """The phone sends the file again, because it was not kept when it was read."""
    data = file.file.read(MAX_KEPT + 1)
    if len(data) > MAX_KEPT:
        raise DeskError("bill_too_long")
    mime, _ = _bill_pages(data)
    with shop.open() as store:
        if problem := store.keep_original(draft_id, mime, data, shop.services.now(), MOST_KEPT):
            raise DeskError(problem)


@get("/api/originals/{draft_id}", response_class=Response)
def original(draft_id: UUID, shop: ShopDep) -> Response:
    with shop.open() as store:
        kept = store.original(draft_id)
    if kept is None:
        raise DeskError("not_found")
    return Response(kept["file"], media_type=kept["mime"], headers={"Cache-Control": "no-store"})


@delete("/api/originals/{draft_id}", status_code=204)
def delete_original(draft_id: UUID, shop: ShopDep) -> None:
    with shop.open() as store:
        if not store.delete_original(draft_id):
            raise DeskError("not_found")


@post("/api/messages")
def read_message(body: s.MessageIn, shop: ShopDep, request: Request) -> s.Heard:
    """A pasted SMS, email or statement. It is read by Sarvam and not kept here."""
    shop.services.bills.check(visitor(request))
    try:
        read = shop.desk().read_message(body.text, client_id=body.client_id, shop=shop.name, owner=shop.owner)
    except ProviderDown as error:
        raise DeskError("bill_down") from error
    other = not is_secret(body.text) and language_of(body.text) != shop.lang.value.partition("-")[0]
    return _aloud(shop, _heard(read, shop.lang)).model_copy(update={"other_language": other})


@post("/api/messages/translate")
def translate_message(body: s.ToRead, shop: ShopDep, request: Request) -> s.MyLanguage:
    """The message in the shop's language, only to be read. Nothing is saved, and no card is made."""
    shop.services.reading.check(visitor(request))
    try:
        return s.MyLanguage(text=shop.desk().in_my_language(body.text, shop.lang))
    except ProviderDown as error:
        raise DeskError("translate_down") from error


@post("/api/transcripts")
def transcribe(audio: Annotated[UploadFile, File()], shop: ShopDep) -> s.CallWords:
    """Words only, for answering a card or the evening call by voice."""
    return s.CallWords(words=_listen(shop, audio)[:600])


@post("/api/speech", response_class=Response, responses={200: {"content": {"audio/mpeg": {}}}, 204: {}})
def speech(body: s.SpeechIn, shop: ShopDep) -> Response:
    """Audio for a sentence. 204 means: use the phone's own voice."""
    shop.services.voice.check(str(shop.id))
    try:
        audio = shop.services.voices.ask(body.speech, shop.lang.spoken_code).result()
    except ProviderDown:
        audio = None
    return Response(audio, media_type="audio/mpeg") if audio else Response(status_code=204)


# --- cards ----------------------------------------------------------------------------------


def _whose(shop: Shop, draft_id: UUID) -> UUID | None:
    """The one person whose khata this card changed."""
    with shop.open() as store:
        people = {e["party_id"] for e in store.entries_of_draft(draft_id)}
    return people.pop() if len(people) == 1 else None


@post("/api/drafts/{draft_id}/answer")
def answer(draft_id: UUID, body: s.Answer, shop: ShopDep) -> s.Answered:
    after = shop.desk().reply(draft_id, body.version, body.words)
    return s.Answered(
        card=view.card(after.card, shop.lang) if after.card else None,
        understood=after.understood,
        done=view.spoken(after.done, shop.lang) if after.done else None,
        person=None if after.card else _whose(shop, draft_id),
    )


@post("/api/drafts/{draft_id}/pot")
def choose_pot(draft_id: UUID, body: s.PotChoice, shop: ShopDep) -> s.CardOut:
    return view.card(shop.desk().set_pot(draft_id, body.version, body.bank), shop.lang)


@post("/api/drafts/{draft_id}/confirm")
def confirm(draft_id: UUID, body: s.Version, shop: ShopDep) -> s.Done:
    said = shop.desk().confirm(draft_id, body.version, "app")
    return s.Done(say=view.spoken(said, shop.lang), person=_whose(shop, draft_id))


@post("/api/drafts/{draft_id}/reject")
def reject(draft_id: UUID, shop: ShopDep) -> s.Done:
    return s.Done(say=view.spoken(shop.desk().reject(draft_id), shop.lang))


@post("/api/entries/{entry_id}/reverse")
def reverse(entry_id: UUID, shop: ShopDep) -> s.Done:
    return s.Done(say=view.spoken(shop.desk().reverse(entry_id, "app"), shop.lang))


@post("/api/entries/{entry_id}/fix")
def fix(entry_id: UUID, body: s.EntryFix, shop: ShopDep) -> s.CardOut:
    """The card that would put this entry right. Nothing changes before its yes."""
    return view.card(shop.desk().fix_entry(entry_id, client_id=body.client_id, amount=body.amount, name=body.name), shop.lang)


@get("/api/entries/{entry_id}/voice", response_class=Response)
def play_voice(entry_id: UUID, shop: ShopDep) -> Response:
    with shop.open() as store:
        note = store.voice(entry_id, shop.services.now())
    if note is None:
        raise DeskError("not_found")
    return Response(note["audio"], media_type=note["mime"])


@delete("/api/entries/{entry_id}/voice", status_code=204)
def delete_voice(entry_id: UUID, shop: ShopDep) -> None:
    with shop.open() as store:
        if not store.delete_voice(entry_id):
            raise DeskError("not_found")


# --- screens --------------------------------------------------------------------------------


@get("/api/home")
def home(shop: ShopDep) -> s.Home:
    with shop.open() as store:
        plan, usual = desks.plan(store, shop.services.now()), desks.usual_day(store, shop.services.now())
    cards = shop.desk().open_cards()
    return s.Home(plan=view.plan(plan, usual, shop.lang), open_cards=[view.card(c, shop.lang) for c in cards])


@get("/api/people")
def people(shop: ShopDep) -> list[s.PersonOut]:
    with shop.open() as store:
        return [view.person(p, shop_day(shop.services.now())) for p in store.people()]


@get("/api/people/{party_id}")
def person_page(party_id: UUID, shop: ShopDep) -> s.PersonPage:
    with shop.open() as store:
        person = store.person(party_id)
        if person is None:
            raise DeskError("not_found")
        dues = still_open(store.open_dues(party_id), int(person["balance"]))
        entries = store.entries(party_id)
    return s.PersonPage(
        person=view.person(person, shop_day(shop.services.now())),
        dues=[
            s.DueOut(id=d.id, to_pay=d.to_pay, amount=d.amount, day=show_date(d.day, shop.lang) if d.day else None)
            for d in dues
        ],
        entries=[view.entry(e, shop.lang) for e in entries],
    )


@put("/api/people/{party_id}", status_code=204)
def change_person(party_id: UUID, body: s.PersonChange, shop: ShopDep) -> None:
    with shop.open() as store:
        if not store.change_person(party_id, detail=body.detail or None, dont_remind=body.dont_remind,
                                   until=body.dont_remind_until):
            raise DeskError("not_found")


@post("/api/people/{party_id}/asked", status_code=204)
def asked(party_id: UUID, shop: ShopDep) -> None:
    with shop.open() as store:
        if store.person(party_id) is None:
            raise DeskError("not_found")
        store.mark_asked(party_id, shop_day(shop.services.now()))


@post("/api/dues/{due_id}/done", status_code=204)
def due_done(due_id: UUID, shop: ShopDep) -> None:
    with shop.open() as store:
        if not store.close_dues([due_id], "done"):
            raise DeskError("not_found")


@get("/api/stock")
def stock(shop: ShopDep) -> s.StockPage:
    now = shop.services.now()
    with shop.open() as store:
        orders, events = store.open_orders(), store.stock_events()
    signals: dict[str, list[Signal]] = {}
    for event in events:
        signals.setdefault(event["name"], []).append(Signal(event["type"], event["happened_at"], event["quantity"]))
    found: dict[Insight, list[s.ItemInsight]] = {kind: [] for kind in Insight}
    for name, seen in signals.items():
        if kind := insight(seen, now):
            args = {"count": wanted_count(seen, now)} if kind is Insight.WANTED else {}
            said = [phrase(f"stock_{kind.value}", **args)]
            if kind is Insight.FAST and sold_at_a_festival(seen):
                said.append(phrase("stock_festival"))
            found[kind].append(s.ItemInsight(name=name, say=view.spoken(said, shop.lang).text))

    def suggest(order: Row) -> s.Suggested | None:
        if order["quantity"] or not (this := order_like_last_time(signals.get(order["name"], []))):
            return None
        said = [phrase("stock_more" if this.more else "stock_same", last=this.last, quantity=this.quantity)]
        if this.festival:
            said.append(phrase("stock_festival"))
        return s.Suggested(quantity=this.quantity, say=view.spoken(said, shop.lang).text)

    return s.StockPage(
        orders=[s.OrderOut(id=o["id"], name=o["name"], quantity=o["quantity"], suggest=suggest(o)) for o in orders],
        fast=found[Insight.FAST], stuck=found[Insight.STUCK], wanted=found[Insight.WANTED],
    )


@get("/api/week")
def money_week(shop: ShopDep) -> s.WeekPage:
    now = shop.services.now()
    with shop.open() as store:
        week, tip = desks.money_week(store, now), desks.tip_today(store, now)
    return s.WeekPage(
        rows=[s.WeekRow(title=show(phrase(f"week_{part.value}"), shop.lang), amount=paise) for part, paise in week.parts]
        if week else [],
        left=week.left if week else None,
        new_udhaar=week.new_udhaar if week else 0,
        missing=show(phrase("week_missing", count=week.missing_days), shop.lang) if week and week.missing_days else None,
        say=view.spoken(desks.week_phrases(week), shop.lang),
        tip=view.spoken((tip.say,), shop.lang) if tip else None,
    )


@post("/api/tip/put-away", status_code=204)
def put_tip_away(shop: ShopDep) -> None:
    now = shop.services.now()
    with shop.open() as store:
        if tip := desks.tip_today(store, now):
            store.put_tip_away(tip.kind, shop_day(now))


@post("/api/orders/{order_id}", status_code=204)
def change_order(order_id: UUID, body: s.OrderChange, shop: ShopDep) -> None:
    with shop.open() as store:
        if not store.close_order(order_id, body.status):
            raise DeskError("not_found")


@put("/api/orders/{order_id}/quantity", status_code=204)
def order_quantity(order_id: UUID, body: s.OrderQuantity, shop: ShopDep) -> None:
    with shop.open() as store:
        if not store.set_order_quantity(order_id, body.quantity):
            raise DeskError("not_found")


# --- evening call ---------------------------------------------------------------------------


def _evening(shop: Shop) -> EveningCall:
    def current_plan() -> Plan:
        with shop.open() as store:
            return desks.plan(store, shop.services.now())

    def tip() -> Phrase | None:
        with shop.open() as store:
            found = desks.tip_today(store, shop.services.now())
        return found.say if found else None

    return EveningCall(shop.desk(), current_plan, shop.services.now, shop.owner, tip)


def _galla(spoken: Spoken) -> dict[str, str]:
    return {"who": "galla", "text": spoken.text, "speech": spoken.speech}


@post("/api/calls")
def start_call(shop: ShopDep) -> s.CallTurn:
    state, said = _evening(shop).hello()
    spoken = view.spoken(said, shop.lang)
    with shop.open() as store:
        call_id = store.add_call(state.model_dump_json(), shop.services.now())
        store.save_call(call_id, state.model_dump_json(), [_galla(spoken)], None)
    return s.CallTurn(id=call_id, say=spoken, ended=False)


@post("/api/calls/{call_id}/turn")
def call_turn(call_id: UUID, body: s.CallWords, shop: ShopDep) -> s.CallTurn:
    shop.services.voice.check(str(shop.id))
    with shop.open() as store:
        row = store.call(call_id)
    if row is None:
        raise DeskError("not_found")
    state = CallState.model_validate(row["state"])
    if row["ended_at"]:
        raise DeskError("call_ended")
    spoken = view.spoken(_evening(shop).turn(state, body.words), shop.lang)
    ended = state.step is Step.ENDED
    turns = [*row["turns"], {"who": "shopkeeper", "text": body.words}, _galla(spoken)]
    with shop.open() as store:
        store.save_call(call_id, state.model_dump_json(), turns, shop.services.now() if ended else None)
    return s.CallTurn(id=call_id, say=spoken, ended=ended)


@post("/api/calls/{call_id}/live")
def go_live(call_id: UUID, shop: ShopDep) -> s.LiveCall:
    """Hands a new call to Sarvam's voice agent. The app sends every sentence it hears to call_turn, as before."""
    shop.services.voice.check(str(shop.id))
    call_pass = token_urlsafe(32)
    with shop.open() as store:
        row = store.call(call_id)
        if row is None:
            raise DeskError("not_found")
        if not store.has_consent("voice_recording"):
            raise DeskError("no_voice_consent")
        if row["ended_at"]:
            raise DeskError("call_ended")
        if shop.services.agent is None:
            raise DeskError("voice_down")
        store.give_call_to_agent(call_id, hash_token(call_pass))
    try:
        url = shop.services.agent.open()
    except ProviderDown as error:
        raise DeskError("voice_down") from error
    return s.LiveCall(url=url, call_pass=call_pass, language=shop.lang.spoken_name, greeting=row["turns"][-1]["speech"])


@post("/api/agent/turn")
def agent_turn(body: s.AgentTurn, use: ServicesDep) -> s.AgentSays:
    """The voice agent asks what to say. It gets Galla's sentences and can send no words or amounts of its own.

    The app and the agent hear the shopkeeper at the same moment, so the answer may still be on its way.
    """
    with use.db.accounts() as accounts:
        call = accounts.call_by_pass(body.call_pass, use.now() - PASS_LASTS)
    if call is None:
        raise DeskError("not_found")
    give_up = monotonic() + AGENT_WAITS
    extra = 0
    while True:
        with use.db.shop(call["shop_id"]) as store:
            row = store.call(call["id"])
            assert row
            fresh = [turn["speech"] for turn in row["turns"][row["agent_heard"]:] if turn["who"] == "galla"]
            if fresh:
                minutes = max(row["agent_minutes"], ceil((use.now() - row["started_at"]) / timedelta(minutes=1)))
                extra = minutes - row["agent_minutes"]
                store.agent_has(call["id"], len(row["turns"]), minutes)
        if fresh or monotonic() > give_up:
            break
        sleep(0.2)
    if extra and use.agent:
        use.agent.more_minutes(extra)
    # Nothing new was heard: ask the same thing again.
    return s.AgentSays(say=" ".join(fresh) or row["turns"][-1]["speech"], ended=row["ended_at"] is not None)


@get("/api/calls")
def calls(shop: ShopDep) -> s.DailyCall:
    with shop.open() as store:
        daily, past, ring = store.daily_call(), store.past_calls(), desks.next_call(store, shop.services.now())
    written = {c["id"]: CallState.model_validate(c["state"]).written for c in past}
    return view.daily_call(daily, ring, past, written, shop.desk().cards([d for ids in written.values() for d in ids]), shop.lang)


@put("/api/calls/daily")
def set_daily_call(body: s.DailyCallChange, shop: ShopDep) -> s.DailyCall:
    with shop.open() as store:
        store.set_daily_call(body.mode, time.fromisoformat(body.time), sorted(set(body.days)), shop.services.now())
    return calls(shop)


@post("/api/calls/missed", status_code=204)
def missed_call(shop: ShopDep) -> None:
    """The app rang and nobody picked up. A second tab ringing at the same time counts once."""
    with shop.open() as store:
        store.lock()
        now = shop.services.now()
        ring = desks.next_call(store, now)
        if ring and ring <= now:
            store.add_missed_call(now)


# --- settings and data ----------------------------------------------------------------------


@put("/api/settings", status_code=204)
def settings(body: s.Settings, shop: ShopDep) -> None:
    with shop.open() as store:
        store.change_settings(language=body.language, keep_aside=body.keep_aside_rupees * 100)


@put("/api/settings/voice", status_code=204)
def keep_voice(body: s.KeepVoice, shop: ShopDep) -> None:
    """A separate permission. Taking it back deletes every recording at once."""
    with shop.open() as store:
        if not body.keep:
            store.withdraw_consent("keep_voice", shop.services.now())
            store.delete_all_voice()
        elif not store.has_consent("voice_recording"):
            raise DeskError("no_voice_consent")
        elif not store.has_consent("keep_voice"):
            store.add_consent(shop.user_id, "keep_voice", CONSENT_VERSION)


@put("/api/settings/helper")
def set_helper(body: s.HelperChange, shop: ShopDep) -> s.HelperKey:
    """On makes a new private key and ends the old one. Off ends it."""
    key = KEY_START + token_urlsafe(32) if body.on else None
    with shop.open() as store:
        store.set_helper_key(hash_token(key) if key else None)
    return s.HelperKey(key=key)


FILE_OF_KHATA = {"Content-Disposition": 'attachment; filename="galla-khata.csv"'}


@get("/api/export", response_class=Response)
def export(shop: ShopDep) -> Response:
    with shop.open() as store:
        rows = store.entries(limit=1_000_000)
    return Response(khata_file(rows), media_type="text/csv; charset=utf-8", headers=FILE_OF_KHATA)


def _month_out(page: MonthPage) -> s.MonthOut:
    return s.MonthOut.model_validate({"state": page.state, "month": page.month, **page.totals})


@post("/api/month")
def make_month(shop: ShopDep, request: Request) -> s.MonthOut:
    """Sends the khata file to Sarvam's agent. The screen has asked the shopkeeper first. Writes nothing in the khata."""
    desk = shop.month()
    if desk is None:
        raise DeskError("month_down")
    shop.services.months.check(visitor(request))
    return _month_out(desk.start(shop.name))


@get("/api/month")
def month(shop: ShopDep) -> s.MonthOut | None:
    desk = shop.month()
    page = desk.latest() if desk else None
    return _month_out(page) if page else None


@get("/api/month/page", response_class=Response)
def month_page(shop: ShopDep) -> Response:
    with shop.open() as store:
        pdf = store.month_page(shop_day(shop.services.now()))
    if pdf is None:
        raise DeskError("not_found")
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="galla-hisaab.pdf"'})


@delete("/api/shop", status_code=204)
def erase(body: s.Erase, shop: ShopDep, response: Response) -> None:
    with shop.services.db.accounts() as accounts:
        pin_hash = accounts.shop_of(shop.user_id)["pin_hash"]
    if pin_hash and not pin_matches(pin_hash, body.pin or ""):
        raise DeskError("wrong_pin")
    if desk := shop.month():
        desk.forget_old(open_too=True)
    with shop.open() as store:
        store.erase()
    response.delete_cookie(COOKIE)


@get("/api/health")
def health(use: ServicesDep) -> dict[str, bool]:
    with use.db.accounts() as accounts:
        accounts.ping()
    return {"ok": True, "mock": use.config.mock_sarvam}


app_routes.include_router(mcp.router)


@get("/api/{rest:path}", include_in_schema=False)
def no_such_route(rest: str) -> None:
    raise DeskError("not_found")


@lru_cache(maxsize=8)
def _compressed(file: Path) -> bytes:
    """Only Vite bundles, whose filenames change with their contents."""
    return gzip.compress(file.read_bytes(), compresslevel=6)


@get("/{path:path}", include_in_schema=False)
def web(path: str, request: Request) -> Response:
    file = (WEB / path).resolve()
    if path and file.is_relative_to(WEB) and file.is_file():
        if file.parent == WEB / "assets":
            cache = {"Cache-Control": "public, max-age=31536000, immutable"}
            if file.suffix in (".js", ".css"):
                cache["Vary"] = "Accept-Encoding"
                encodings = request.headers.get("accept-encoding", "").lower().split(",")
                if "gzip" in (item.strip() for item in encodings) and "range" not in request.headers:
                    cache["Content-Encoding"] = "gzip"
                    mime = "text/javascript" if file.suffix == ".js" else "text/css"
                    return Response(_compressed(file), headers=cache, media_type=mime)
            return FileResponse(file, headers=cache)
        return FileResponse(file)
    if not (WEB / "index.html").exists():
        return JSONResponse({"code": "web_not_built"}, status_code=404)
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


@app_routes.exception_handler(DeskError)
def on_desk_error(_: Request, error: Exception) -> JSONResponse:
    code = error.code if isinstance(error, DeskError) else "error"
    return JSONResponse({"code": code}, status_code=STATUS.get(code, 400))


@app_routes.middleware("http")
async def headers(request: Request, call_next):  # type: ignore[no-untyped-def]
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith(("/api/", "/mcp")):
        response.headers["Cache-Control"] = "no-store"
    return response


def with_services(use: Services) -> FastAPI:
    app_routes.state.services = use
    return app_routes
