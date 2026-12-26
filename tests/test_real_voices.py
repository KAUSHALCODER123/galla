"""The recordings themselves are private, so these only check the sentence list and the matching of files to sentences."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from real_voices import clips, sets  # type: ignore[import-not-found]

ROOT = Path(__file__).parent.parent


def test_every_reader_gets_15_and_the_new_ones_are_new() -> None:
    others = [f for f in (ROOT / "tests").iterdir() if f.suffix in (".txt", ".py", ".json") and f.name != "real_voice_set.txt"]
    used = "\n".join(f.read_text("utf-8") for f in others)
    assert [len(rows) for rows in sets().values()] == [15] * 5
    rows = [row for each in sets().values() for row in each]
    assert len({words for _, words, _ in rows}) == 75
    assert sum(group == "starter" for group, _, _ in rows) == 20
    for group, words, _ in rows:
        assert (words in used) is (group == "starter"), words


@pytest.mark.parametrize("names", [
    ["WhatsApp Ptt 2026-12-27 at 9.59.58 AM.ogg", "WhatsApp Ptt 2026-12-27 at 12.01.00 PM.ogg",
     "WhatsApp Ptt 2026-12-27 at 1.00.05 PM.ogg"],
    ["WhatsApp Ptt 2026-12-27 at 09.59.58.ogg", "WhatsApp Ptt 2026-12-27 at 10.00.03.ogg",
     "WhatsApp Ptt 2026-12-28 at 08.00.00.ogg"],
    ["PTT-20261227-WA0009.opus", "PTT-20261227-WA0010.opus", "PTT-20261227-WA0011.opus"],
    ["1.ogg", "2.ogg", "3.ogg"],
])
def test_files_are_taken_in_the_order_they_were_sent(names: list[str]) -> None:
    got = clips("A", [Path(n) for n in reversed(names)], 3)
    assert [got[i].name for i in range(3)] == names


def test_it_stops_instead_of_guessing() -> None:
    assert list(clips("A", [Path("3.ogg")], 3)) == [2]
    for names in (["PTT-1-WA0001.opus", "PTT-1-WA0002.opus"], ["4.ogg"], ["2.ogg", "2.opus"], ["a.ogg", "b.ogg", "c.ogg"]):
        with pytest.raises(SystemExit):
            clips("A", [Path(n) for n in names], 3)
