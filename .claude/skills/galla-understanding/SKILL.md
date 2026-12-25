---
name: galla-understanding
description: Change how Galla understands a spoken sentence. Use when a sentence is misread, or when adding a phrase, an entry type, a stock signal, a question Galla can answer, or a language.
---

# Changing what Galla understands

A sentence passes through four stages. Fix the earliest stage that is wrong.

1. `providers/`: the model (or `understand/rules.py` in mock mode and as the fallback) returns `Heard`.
2. `understand/lines.py`: `Heard` becomes draft lines. Nothing is decided here.
3. `understand/settle.py`: code re-reads the amount, person, date and direction, and returns the
   next question or none. This is the safety gate.
4. `desk.py`: a clear yes saves the draft.

## Steps

1. See what happens now: `python -m galla say "<sentence>"`. Add `--party "Ramesh:500"` to give someone a balance.
2. Add the sentence to `tests/test_sentences.py` with the expected type, amount and question. Watch it fail.
3. Fix the stage that is wrong.
   - Number words: `core/amounts.py`. Dates: `core/dates.py`. Names: `core/names.py`.
   - Which way money moved: `understand/settle.py`, `_direction`.
4. A new entry type also needs a row in `EFFECTS` (`core/entries.py`), a label in `say.py`,
   and a mention in the prompt in `providers/sarvam.py`.
5. Run `npm run check`.

## Asking beats guessing

When two readings are both reasonable, the right result is a question. Never make a test pass by
choosing the likelier reading of an amount, a person or a direction.
