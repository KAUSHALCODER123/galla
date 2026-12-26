"""Galla starts on the voice before the app asks, and never makes or pays for the same sentence twice."""
import threading

import pytest
from fastapi.testclient import TestClient

from galla.api.session import Services, Voices
from galla.providers.base import ProviderDown
from galla.providers.mock import MockSarvam

from .helpers import say


class Slow(MockSarvam):
    def __init__(self) -> None:
        super().__init__()
        self.go, self.said, self.broken = threading.Event(), list[str](), False

    def speak(self, speech: str, language: str) -> bytes | None:
        self.said.append(speech)
        self.go.wait(5)
        if self.broken:
            raise ProviderDown("network")
        return speech.encode()


def test_a_sentence_still_being_made_is_waited_for() -> None:
    slow = Slow()
    voices = Voices(slow)
    first, again = voices.ask("haan", "hi-IN"), voices.ask("haan", "hi-IN")
    slow.go.set()
    assert first.result() == again.result() == b"haan" and slow.said == ["haan"]
    voices.ask("haan", "ta-IN").result()
    assert slow.said == ["haan", "haan"]  # another language is another voice


def test_a_failed_sentence_is_tried_again() -> None:
    slow = Slow()
    slow.go.set()
    slow.broken, voices = True, Voices(slow)
    with pytest.raises(ProviderDown):
        voices.ask("haan", "hi-IN").result()
    slow.broken = False
    assert voices.ask("haan", "hi-IN").result() == b"haan"


def test_the_voice_of_a_card_starts_with_the_card(demo: TestClient, services: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    slow = Slow()
    slow.go.set()
    monkeypatch.setattr(services, "voices", Voices(slow))
    text = {"text": "The EMI of Rs. 4,250.00 for your Saral Finance loan is due on 31/12/2026.", "client_id": "a" * 36}
    [card] = demo.post("/api/messages", json=text).json()["cards"]
    heard = demo.post("/api/speech", json={"speech": card["say"]["speech"]})
    assert heard.content.decode() == card["say"]["speech"] and slow.said == [card["say"]["speech"]]
    say(demo, "Ramesh ko 500 ka saman udhaar diya")
    assert len(slow.said) == 1  # typed words are not read out
