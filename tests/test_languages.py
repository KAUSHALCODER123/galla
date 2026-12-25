"""The nine languages beside Hindi and English. tests/heard.json is what Saaras v4 wrote down on 26 December
2026 when these sentences were spoken to it. Real shopkeepers' voices were not tested."""
import json
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from galla.api.session import Services
from galla.core.native import number_alone, only_digits
from galla.core.reply import Reply, read_reply
from galla.say import MESSAGES, Lang, show_date, template
from galla.understand.heard import Heard, HeardQuestion, Intent, QuestionKind

from .helpers import answer, balance, only_card, say
from .test_sarvam import sarvam

ROOT = Path(__file__).parents[1]
HEARD: dict[str, dict[str, str]] = json.loads((ROOT / "tests/heard.json").read_text("utf-8"))
LANGUAGES = sorted(HEARD)
BLANK = re.compile(r"\{(\w+)\}")


@pytest.fixture
def shop(visit: Callable[[], TestClient]) -> Callable[[str], TestClient]:
    def open_demo(language: str) -> TestClient:
        client = visit()
        assert client.post("/api/demo", json={"language": language}).status_code == 200
        return client
    return open_demo


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_sale_waits_for_a_spoken_yes(shop: Callable[[str], TestClient], language: str) -> None:
    client, heard = shop(language), HEARD[language]
    card = only_card(client, heard["sale"])
    assert card["question"] is None, card
    assert "Ramesh" in card["lines"][0]["title"] and card["lines"][0]["amount"] == 50000
    assert balance(client, "Ramesh") == 2500
    assert "Ramesh" in card["say"]["text"] and "₹500" in card["say"]["text"]
    answer(client, card, heard["yes"])
    assert balance(client, "Ramesh") == 3000


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_spoken_no_saves_nothing(shop: Callable[[str], TestClient], language: str) -> None:
    client, heard = shop(language), HEARD[language]
    answer(client, only_card(client, heard["sale"]), heard["no"])
    assert balance(client, "Ramesh") == 2500
    assert client.get("/api/home").json()["open_cards"] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_money_coming_back_is_never_read_as_money_going_out(shop: Callable[[str], TestClient], language: str) -> None:
    client = shop(language)
    card = only_card(client, HEARD[language]["paid"])
    [line] = card["lines"]
    assert line["amount"] == 20000
    assert card["question"] is None and "₹1,800" in line["after"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_question_is_answered_from_the_book(shop: Callable[[str], TestClient], language: str) -> None:
    said = say(shop(language), HEARD[language]["question"])
    assert said["cards"] == [] and "Ramesh" in said["reply"]["text"] and "₹2,500" in said["reply"]["text"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_sentence_is_there_with_the_same_blanks(language: str) -> None:
    for key in MESSAGES:
        assert set(BLANK.findall(template(key, Lang(language)))) == set(BLANK.findall(template(key, Lang.HINDI))), key
    assert not re.search(r"[A-Za-z{}]", show_date(date(2026, 12, 28), Lang(language)))


@pytest.mark.parametrize("words, reply", [
    ("Haan, likho.", Reply.YES), ("हाँ। लिख दो।", Reply.YES), ("Nahi, rehne do.", Reply.NO), ("Haan, nahi.", Reply.UNCLEAR),
])
def test_full_stops_from_the_microphone_do_not_hide_a_yes(words: str, reply: Reply) -> None:
    assert read_reply(words) is reply


@pytest.mark.parametrize("words", ["Ramesh-কে পাঁচ হাজার", "Ramesh-க்கு ஐநூறு"])
def test_a_half_known_number_is_not_an_amount(words: str) -> None:
    assert only_digits(words)


@pytest.mark.parametrize("words, amount", [
    ("₹500-નો માલ", "₹500"), ("₹1,500-യുടെ", "₹1,500"), ("₹500-ର", "₹500"), ("₹500-चा माल", "₹500"),
    ("₹5-હજાર", "₹5-હજાર"), ("₹500-નો ₹600", "₹500-નો ₹600"), ("₹2-3", "₹2-3"),
])
def test_an_ending_on_an_amount_is_left_off(words: str, amount: str) -> None:
    """Sarvam 105B copies the ending along with the number."""
    assert number_alone(words) == amount


def test_a_slow_hearing_is_asked_again_with_the_language() -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if len(seen) < 3:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json={"transcript": "ஆமா"})

    assert sarvam(answer).transcribe(b"x", "audio/wav", [], "ta-IN") == "ஆமா"
    assert [r.extensions["timeout"]["read"] for r in seen] == [7, 7, 20]
    assert b"ta-IN" in seen[-1].read()


def test_a_question_with_a_name_is_about_that_person(
    shop: Callable[[str], TestClient], services: Services, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """On 26 December 2026 Sarvam 105B took "Ramesh எவ்வளவு தரணும்?" for "who must I pay?"."""
    wrong = Heard(intent=Intent.QUESTION, question=HeardQuestion(kind=QuestionKind.WHO_TO_PAY, party_text="Ramesh"))
    monkeypatch.setattr(services.provider, "understand", lambda words: wrong)
    assert "₹2,500" in say(shop("ta"), HEARD["ta"]["question"])["reply"]["text"]


def test_a_gujarati_yes_as_saaras_wrote_it() -> None:
    assert read_reply("હા, લખી દઉં.") is Reply.YES


@pytest.mark.parametrize("lang", [lang for lang in Lang if lang != "hi-Latn"])  # Hinglish speakers hear the Hindi one
def test_every_language_has_its_own_how_to_video(lang: Lang) -> None:
    video = ROOT / "web/public/howto" / f"{lang}.mp4"
    assert video.stat().st_size < 500_000  # a shopkeeper pays for this data
    assert video.with_suffix(".jpg").exists()
