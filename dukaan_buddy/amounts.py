"""Read spoken Hindi/Hinglish rupee amounts in plain code.

Returns whole rupees, or None when unsure. None means: ask the shopkeeper.
"""
import re

ONES = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "chhah": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "gyarah": 11, "barah": 12, "terah": 13, "chaudah": 14, "pandrah": 15,
    "solah": 16, "satrah": 17, "atharah": 18, "unnees": 19, "bees": 20,
    "pachees": 25, "tees": 30, "chalis": 40, "chaalis": 40, "pachaas": 50,
    "pachas": 50, "saath": 60, "sattar": 70, "assi": 80, "nabbe": 90,
}
UNITS = {
    "sau": 100, "hundred": 100, "hazaar": 1000, "hazar": 1000, "thousand": 1000,
    "lakh": 100000,
}
FIXED = {"dedh": 1.5, "dhai": 2.5}
SHIFT = {"sava": 0.25, "saadhe": 0.5, "sadhe": 0.5, "paune": -0.25}
IGNORE = {"rupaye", "rupay", "rupees", "rupee", "rs", "₹"}


def _number(word):
    if word in ONES:
        return ONES[word]
    if re.fullmatch(r"\d+(\.\d+)?", word):
        return float(word)
    return None


def parse_amount(text):
    text = text.lower().replace(",", "").replace("₹", " ")
    text = re.sub(r"(\d)k\b", r"\1 hazaar", text)
    words = [w for w in text.split() if w not in IGNORE]
    if not words:
        return None

    total, last_unit, i = 0.0, float("inf"), 0
    while i < len(words):
        word = words[i]
        if word in FIXED:
            value, i = FIXED[word], i + 1
        elif word in SHIFT:
            nxt = _number(words[i + 1]) if i + 1 < len(words) else None
            if nxt is not None:
                value, i = nxt + SHIFT[word], i + 2
            elif word in ("sava", "paune"):  # sava sau = 125, paune sau = 75
                value, i = 1 + SHIFT[word], i + 1
            else:
                return None
            if i >= len(words) or words[i] not in UNITS:
                return None
        else:
            value = _number(word)
            if value is None:
                return None
            i += 1

        unit = 1
        if i < len(words) and words[i] in UNITS:
            unit, i = UNITS[words[i]], i + 1
        # "do teen sau" is a range, not a number. Units must get smaller.
        if unit >= last_unit:
            return None
        total, last_unit = total + value * unit, unit

    if total <= 0 or total != int(total):
        return None
    return int(total)
