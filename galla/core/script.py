"""Compare words across scripts and spellings: हज़ार, hazaar and hazar are one word."""
import re

_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j",
    "झ": "jh", "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t",
    "थ": "th", "द": "d", "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh",
    "म": "m", "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v", "श": "sh", "ष": "sh",
    "स": "s", "ह": "h",
}
_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri", "ए": "e",
    "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ॲ": "e",
}
_SIGNS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e", "ै": "ai",
    "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e",
}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUKTA, _VIRAMA = "\u093c", "\u094d"
_DEVANAGARI = re.compile(r"[\u0900-\u097f]+")
_SCHWA = "\u0259"


def _roman_word(match: re.Match[str]) -> str:
    out: list[str] = []
    for char in match.group():
        if char in _CONSONANTS:
            out += [_CONSONANTS[char], _SCHWA]
        elif char in _SIGNS and out and out[-1] == _SCHWA:
            out[-1] = _SIGNS[char]
        elif char == _VIRAMA and out and out[-1] == _SCHWA:
            out.pop()
        elif char in _VOWELS:
            out.append(_VOWELS[char])
        elif char in "\u0902\u0901":
            if out and out[-1] == _SCHWA:
                out[-1] = "a"
            out.append("n")
        elif char != _NUKTA:
            out.append(char)
    word = "".join(out)
    if len(word) > 2 and word.endswith(_SCHWA):
        word = word[:-1]
    # Hindi drops the unspoken "a" in the middle: कितना is kitna, not kitana.
    spoken = re.sub(rf"([aeiou{_SCHWA}][^aeiou{_SCHWA}]+){_SCHWA}(?=(?:[kgcjtdpb]h|chh|sh|[^aeiou{_SCHWA}])[aeiou])", r"\1", word)
    return spoken.replace(_SCHWA, "a")


def romanise(text: str) -> str:
    """Devanagari to plain Roman letters. Roman text passes through."""
    return _DEVANAGARI.sub(_roman_word, text.replace("।", ".").translate(_DIGITS))


def key(word: str) -> str:
    """A spelling-proof form of one word."""
    word = romanise(word).lower()
    for spelling, sound in (
        ("aa", "a"), ("ee", "i"), ("oo", "u"), ("z", "j"), ("w", "v"), ("ph", "f"), ("chh", "ch"),
    ):
        word = word.replace(spelling, sound)
    return re.sub(r"([a-z])\1+", r"\1", word)


_TOKEN = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+(?:-[^\W\d_]+)*|[.?!,;]")


def tokens(text: str) -> list[str]:
    """Words, numbers and sentence marks. 1,25,000 stays one number and 5k becomes 5 and k."""
    text = re.sub(r"(?<=\d),(?=\d)", "", romanise(text)).replace("₹", " ")
    return _TOKEN.findall(text)


def keys(text: str) -> list[str]:
    return [key(token) for token in tokens(text)]
