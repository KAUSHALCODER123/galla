"""Read spoken rupee amounts in plain code: Hindi, Marathi, English, digits, either script.

Returns whole rupees, or None when unsure. None means: ask the shopkeeper.
"""
import re
from fractions import Fraction

from .script import key, keys

MAX_RUPEES = 1_000_000

# One line per number. "/" separates spellings that key() does not already merge.
_ONES = """ek/one do/don/two teen/tin/three chaar/char/four paanch/panch/pach/five
chhe/chhah/chhai/saha/six saat/seven aath/eight nau/nav/nou/nine das/dus/daha/ten
gyarah/gyara/akra/eleven barah/bara/twelve terah/tera/thirteen chaudah/chauda/fourteen
pandrah/pandra/pandhra/fifteen solah/sola/sixteen satrah/satra/seventeen
atharah/athara/atthara/eighteen unnees/unnis/ekonis/nineteen bees/vees/twenty
ikkees/ikkis/ekvis baees/bais/bavis teis/tevis chaubees/chovis pachchees/pachees/panchvis
chhabbees/savvis sattaees/sattais/sattavis atthaees/atthais/atthavis untees/unatis tees/thirty
ikattees/iktees battees tetees/taintees chauntees/chautis paintees chhattees saintees/saitis
adtees/artis untalees/unchalis chaalees/chalis/forty iktalees bayalees taintalees/tetalis
chavalees/chauvalis paintalees chhiyalees saintalees adtalees/artalis unchaas pachaas/pannas/fifty
ikyavan/ikavan bavan tirpan/trepan chauvan pachpan chhappan sattavan atthavan unsath saath/sixty
iksath basath tirsath/tresath chausath painsath chhiyasath sarsath/sadsath adsath/arsath
unhattar/unattar sattar/seventy ikhattar/ikattar bahattar tihattar chauhattar pachhattar/pichhattar
chhihattar/chhiyattar satattar/sathattar athattar/athhattar unasi/unnasi assi/ainshi/eighty
ikyasi bayasi tirasi chaurasi pachasi chhiyasi satasi/sattasi athasi/atthasi navasi
nabbe/navvad/ninety ikyanve/ikyanbe banve/banbe tiranve/tiranbe chauranve/chauranbe
pachanve/pachanbe/pichanve chhiyanve/chhiyanbe sattanve/sattanbe atthanve/atthanbe
ninyanve/ninyanbe"""

_WORDS = """एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस
तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस
उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन
तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर
सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी इक्यासी बयासी तिरासी
चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे
अट्ठानवे निन्यानवे""".split()

ONES = {key(word): value for value, word in enumerate(_WORDS, start=1)} | {
    key(spelling): value
    for value, spellings in enumerate(_ONES.split(), start=1)
    for spelling in spellings.split("/")
}
UNITS = {
    key(word): value
    for words, value in {
        "sau so she hundred": 100,
        "hazaar hajaar hazar thousand k": 1000,
        "lakh laakh lac": 100_000,
    }.items()
    for word in words.split()
}
FIXED = {
    key(word): value
    for words, value in {
        "dedh deedh did deed": Fraction(3, 2),
        "dhai adhai dhaai adeech adich": Fraction(5, 2),
        "pavnedon": Fraction(7, 4),
    }.items()
    for word in words.split()
}
SHIFT = {
    key(word): value
    for words, value in {
        "sava savva": Fraction(1, 4),
        "saadhe sadhe saade": Fraction(1, 2),
        "paune pavne pavane": Fraction(-1, 4),
    }.items()
    for word in words.split()
}
FILLER = {key(w) for w in "rupaye rupye rupay rupya rupaya rupiya rupees rupee rs only keval sirf and".split()}
# "Saath" is sixty, and also "with". "Saath sau" is almost surely a misheard "saat sau".
_SIXTY = key("saath")


def _number(word: str) -> Fraction | None:
    if word in ONES:
        return Fraction(ONES[word])
    if word[:1].isdigit():
        return Fraction(word)
    return None


def is_amount_word(word: str) -> bool:
    word = key(word)
    return word in UNITS or word in FIXED or word in SHIFT or _number(word) is not None


def _split_joined(words: list[str]) -> list[str]:
    """Marathi writes साडेतीन (three and a half) as one word."""
    out: list[str] = []
    for word in words:
        for shift in SHIFT:
            rest = word.removeprefix(shift)
            if word not in FIXED and rest != word and rest in ONES:
                out += [shift, rest]
                break
        else:
            out.append(word)
    return out


def _read(words: list[str]) -> Fraction | None:
    total = Fraction(0)
    last_unit: int | None = None
    i = 0
    while i < len(words):
        word = words[i]
        needs_unit = False
        if word in FIXED:
            value, i, needs_unit = FIXED[word], i + 1, True
        elif word in SHIFT:
            following = _number(words[i + 1]) if i + 1 < len(words) else None
            if following is not None:
                value, i = following + SHIFT[word], i + 2
                # Speech to text writes "paune do sau" as "पौने 200". The quarter is still a quarter of a hundred.
                written = next((u for u in (100_000, 1000, 100) if following >= u and following % u == 0), None)
                if written and (i == len(words) or words[i] not in UNITS):
                    total, last_unit = following + SHIFT[word] * written, 1
                    continue
            elif word != key("saadhe"):  # sava sau is 125, paune sau is 75
                value, i = 1 + SHIFT[word], i + 1
            else:
                return None
            needs_unit = True
        elif word in UNITS:  # "sau ka saman" is one hundred
            value = Fraction(1)
        else:
            number = _number(word)
            if number is None:
                return None
            value, i = number, i + 1

        unit = 1
        if i < len(words) and words[i] in UNITS:
            unit, i = UNITS[words[i]], i + 1
            if word == _SIXTY and unit == 100:
                return None
        elif needs_unit:
            return None
        # "do teen sau" is a range, not a number. Each part must be smaller than the last unit.
        if last_unit is not None and value * unit >= last_unit:
            return None
        total, last_unit = total + value * unit, unit
    return total


def parse_amount(text: str) -> int | None:
    words = _split_joined([w for w in keys(text) if w not in FILLER and w not in ".,"])
    if not words:
        return None

    # "paanch-paanch sau ke do" is two notes of 500.
    times = Fraction(1)
    if len(words) >= 3 and words[-2] == "ke" and (count := _number(words[-1])) is not None:
        times, words = count, words[:-2]
        if len(words) == 1 and "-" in words[0]:
            return None
    first = words[0].split("-")
    if len(first) == 2:
        if first[0] != first[1]:  # "do-teen sau"
            return None
        if times == 1:
            return None
        words = [first[0], *words[1:]]
    elif len(words) >= 2 and words[0] == words[1] and times > 1:
        words = words[1:]

    each = _read(words)
    if each is None:
        return None
    total = each * times
    if total.denominator != 1 or not 0 < total <= MAX_RUPEES:
        return None
    return int(total)


_PRINTED = re.compile(r"\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?")


# "Rupees" and its short forms as printed in each script. Endings such as "ய்" in "ரூபாய்" come after these.
RUPEES_PRINTED = "रु|টাকা|রুপি|৳|રૂ|ರೂ|രൂ|രൂപ|ଟଙ୍କା|ଟ\\.|ਰੁ|ரூ|రూ"
_NOT_FIGURE = re.compile(rf"(?i)rs\.?|inr|₹|(?:{RUPEES_PRINTED})[^\d\s,]*|/-|\s|only")


def parse_printed_amount(text: str) -> int | None:
    """Paise from a figure printed on a bill: "₹6,840.00", "Rs. 1,25,000/-", "ரூ. 1,840". Digits of any script."""
    figure = _NOT_FIGURE.sub("", text)
    if not _PRINTED.fullmatch(figure):
        return None
    paise = Fraction(figure.replace(",", "")) * 100
    return int(paise) if 0 < paise <= MAX_RUPEES * 100 else None


def in_words(paise: int) -> str:
    """Hindi words for the voice: 2,500 rupees becomes ढाई हज़ार रुपये."""
    rupees, rest = divmod(abs(paise), 100)
    parts: list[str] = []
    for unit, name in ((10_000_000, "करोड़"), (100_000, "लाख"), (1000, "हज़ार"), (100, "सौ")):
        if rupees == unit * 5 // 2:
            parts, rupees = [*parts, f"ढाई {name}"], 0
        elif rupees == unit * 3 // 2:
            parts, rupees = [*parts, f"डेढ़ {name}"], 0
        elif rupees >= unit:
            count, rupees = divmod(rupees, unit)
            parts.append(f"{_WORDS[count - 1] if count < 100 else count} {name}")
    if rupees:
        parts.append(_WORDS[rupees - 1])
    text = f"{' '.join(parts) or 'शून्य'} रुपये"
    return f"{text} {_WORDS[rest - 1]} पैसे" if rest else text


def in_digits(paise: int) -> str:
    """₹1,25,000"""
    rupees, rest = divmod(abs(paise), 100)
    text = str(rupees)
    head, tail = text[:-3], text[-3:]
    groups: list[str] = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    sign = "-" if paise < 0 else ""
    return f"{sign}₹{','.join([*groups, tail])}{f'.{rest:02d}' if rest else ''}"
