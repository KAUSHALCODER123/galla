"""Understand simple sentences without a model.

Three jobs: the stand-in for Sarvam 105B in mock mode, the fallback when Sarvam is down, and a
second opinion on direction from the ne/ko/se words. It prefers "unclear" to a clever guess.
"""
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise, takewhile

from ..core.amounts import is_amount_word, parse_amount
from ..core.dates import ANY_DATE_WORD, is_weekday
from ..core.entries import EntryType
from ..core.instalments import Every
from ..core.names import HONORIFICS
from ..core.native import only_digits
from ..core.reply import Reply, read_reply
from ..core.script import key, keys, tokens
from .heard import Heard, HeardEntry, HeardQuestion, HeardStock, Intent, QuestionKind, StockType


def _w(words: str) -> frozenset[str]:
    return frozenset(key(w) for w in words.split())


NOT = _w("nahi nahin nai na nako")
PAISA = _w("paisa paise paisay")
GOODS = _w("saman saaman maal mal rashan kirana sauda")
CREDIT = _w("udhaar udhar udhari baaki baki bakaya credit khate naam")
CASH = _w("nakad cash naqad")
BANK = _w("upi online bank gpay phonepe paytm khate-mein account")
CHEQUE = _w("cheque chek check")
BACK = _w("returned wapas vapas lautaya lauta lautaye chukaya chukaye chukta jama")
PAID_OFF = _w("chuka chukaya chukaye chukta lauta lauti lautaya lautaye takle taklet")
LOAN = _w("loan karja karj karz qarz kist kisht emi")
PAYMENT = _w("payment")
SENT_BY = _w("aadmi ladka ladki beta beti naukar")
GAVE = _w("diya diye die di dila dedi dili dile gave paid thama thamae deun")
TOOK = _w("liya liye lie li le ghetla ghetle took")
CAME = _w("aae aaya aayi aaye mila mile mili received utra utri utre utara")
UNLOADED = _w("utra utri utre utara utar")
WILL = _w("dega degi denge dena deni dunga doonga padega deil dyaycha pahunchana pahunchane pahunchani")
KG = _w("kilo kg gram gm litre liter litar packet paiket kartan diba pkt carton dabba peti bori dozen darjan piece pcs tin wala"
        " vala")
SPEND = _w("bijli bill kiraya kharcha petrol chai salary tankha pagaar recharge mazdoori gaadi")
WORKER = _w("mazdoor majdoor hamaal coolie kuli driver plumber electrician mistri mistry")
MONTHLY = _w("mahina mahine month monthly")
HOME = _w("ghar gharche home")
OPENED = _w("khul khula khule khuli khol khola kholi khole")
LAST_ONE = _w("aakhri akhiri last")
INQUIRED = _w("puch pucha puchi puche puchte puchakar puchkar")
BUYER = _w("customer grahak log")
OWN = _w("apne apni khud")
SALES = _w("bikri sale sales vikri")
LOSS = _w("chhod chhoda maaf discount")
QUESTION = _w("kitna kitni kitne kisko kiska kiski kisse kaun kya kab kiti kahan")
OLD_DEBT = _w("purana purane purani pehle")
ORDER = _w("mangwana mangwao mangao order mangana mangwa")
INTEREST = _w("byaaj byaj vyaj interest")

NE, KO, SE, OF = _w("ne unhone"), _w("ko la"), _w("se kadun"), _w("ka ki ke")
PARTICLES = NE | KO | SE | OF
NOT_A_NAME = (
    PARTICLES | GOODS | CREDIT | CASH | BANK | BACK | GAVE | TOOK | CAME | WILL | KG | SPEND | HOME | OWN | SALES
    | LOSS | QUESTION | OLD_DEBT | ORDER | INTEREST | NOT | ANY_DATE_WORD | PAID_OFF | LOAN | PAYMENT | SENT_BY
    | CHEQUE
    | _w("aaj ab aur phir to toh bhi hi hai hain tha thi mein me par liye customer galla galle rupaye rupees rs paisa"
         " paise paisay naya men de deke leke naam hisaab gaya gayi gaye gai gae kul baad likh likho jod"
         " wala lie yahan haath hath utha usko uska usne wo woh maine humne main hum mera sab sabka"
         " i the a to from dukan dukaan")
)


_GONE = _w("gaya gayi gaye gai gae gain gayin chuka chuki chuke")
_RUPEES = _w("rupaye rupaya rupees rupay rs रुपये रुपए रुपया")
_MONTH_NAMES = _w("january jan february feb march april may june july august september october november december dec"
                  " जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर")


@dataclass
class Clause:
    text: str
    words: list[str] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.words = [t for t in tokens(self.text) if t not in ".?!,;"]
        self.keys = [key(w) for w in self.words]

    def has(self, *groups: frozenset[str]) -> bool:
        return any(k in group for group in groups for k in self.keys)

    def said_not(self) -> bool:
        return self.has(NOT)

    def names_goods(self) -> bool:
        """ "saman", or an amount of something: "120 ka doodh". A loan is never "500 ka"."""
        return self.has(GOODS) or self.priced_goods()

    def priced_goods(self) -> bool:
        return not self.has(LOAN) and any(
            k in OF and i > 0 and self.keys[i + 1] not in PAYMENT | CREDIT | CHEQUE
            and (is_amount_word(self.words[i - 1]) or self.keys[i - 1] in _RUPEES)
            for i, k in enumerate(self.keys[:-1])
        )

    def by_cheque(self) -> bool:
        """ "1500 ka check", and not "galla check kiya"."""
        verbs = _w("kar karo kiya karna karke")
        return any(k in CHEQUE and after not in verbs for k, after in pairwise([*self.keys, ""]))

    def went(self, verb: str) -> bool:
        """ "de gaya" and "de chuka hai": the person named first did it. Hindi leaves out "ne" here."""
        said = " ".join(self.keys).replace(f"{verb} ke ", f"{verb} ").replace(f"{verb}ke ", f"{verb} ").split()
        return any(a == verb and b in _GONE for a, b in pairwise(said))


def as_said(name: Sequence[str], words: str) -> str:
    """The name in the script it was spoken in, not as we spell it to compare."""
    raw = {tuple(Clause(w).words): w.strip(".,!?।") for w in words.split()}
    return " ".join(raw.get((w,), w) for w in name)


_SORRY = re.compile(
    r"[₹\d][\d,]*(?:\s+(?:rupaye|rupees|रुपये|ka|ke|ki|का|के|की))*[\s,.]+(?:sorry|सॉरी)[\s,.]+(?=₹?\d)", re.IGNORECASE)


def without_slip(text: str) -> str:
    """ "400 ka, sorry, 300 ka saman": both models trip over the sorry, so the slip goes before they see it."""
    return _SORRY.sub("", text)


_EACH, _TAREEKH, _WEEK = _w("har every prati"), _w("tareekh tarikh"), _w("hafte hafta week weekly")
_PART, _UNTIL, _FIRST = _w("kist kisht kistein kisten emi instalment installment"), _w("tak until till"), _w("pehli pahli")


@dataclass(frozen=True)
class Parts:
    """ "Har mahine ki 5 tareekh ko 2000, 10 kist": how a debt will be paid, as far as it was said."""

    every: Every
    rupees: int | None = None
    times: int | None = None
    day_text: str | None = None
    until_text: str | None = None


def in_parts(text: str) -> Parts | None:
    said = Clause(text)
    k = [*said.keys, "", ""]
    start = every = None
    for i in range(len(said.keys)):
        if k[i] in _EACH and (k[i + 1] in MONTHLY | _WEEK or is_weekday(k[i + 1])):
            start, every = i, Every.MONTH if k[i + 1] in MONTHLY else Every.WEEK
        elif k[i] in _w("monthly weekly"):
            start, every = i, Every.WEEK if k[i] in _WEEK else Every.MONTH
        elif k[i] in MONTHLY | _WEEK and k[i + 1] in OF and k[i + 2] in _PART:
            start, every = i, Every.MONTH if k[i] in MONTHLY else Every.WEEK
    if start is None or every is None:
        return None
    used: set[int] = set()
    times = day = until = None
    for i, word in enumerate(said.words):
        if k[i + 1] in _TAREEKH and is_amount_word(word):
            day, used = f"{word} tareekh", used | {i}
        elif k[i + 1] in _PART | MONTHLY | _WEEK and is_amount_word(word):
            times, used = parse_amount(word), used | {i}
        elif k[i] in _FIRST and every is Every.MONTH:
            day = "pehli tareekh mahine"
        elif k[i + 1] in _UNTIL and i and k[i] in _MONTH_NAMES:
            number = said.words[i - 1] if said.words[i - 1].isdigit() else ""
            until, used = f"{number} {word}".strip(), used | ({i - 1} if number else set())
        elif is_weekday(word) and i > start:
            day = word
    rest = Clause(" ".join(w for i, w in enumerate(said.words) if i > start and i not in used))
    amount = _amount(rest)
    return Parts(every, parse_amount(amount[0]) if amount else None, times, day, until)


def _corrected(text: str) -> str:
    """ "1500, nahi nahi, 1600 ka saman": only the last version counts."""
    text = last_amount(text)
    parts = re.split(r"[,.]?\s*(?:nahi|nahin|नहीं|नही)[\s,]+(?:nahi|nahin|नहीं|नही)[\s,]*", text, flags=re.IGNORECASE)
    if len(parts) < 2:
        return text
    before = Clause(parts[0])
    amount = _amount(before)
    kept = [w for i, w in enumerate(before.words) if not amount or i not in amount[1]]
    return " ".join([*kept, parts[-1]])


def last_amount(text: str) -> str:
    """ "700 nahi 800" and "500 ka nahi, 600 ka": the first number was a slip."""
    said = tokens(text)
    for i, word in enumerate(said):
        after = i + 2 if said[i + 1:i + 2] == [","] else i + 1
        if key(word) not in NOT or after >= len(said) or not is_amount_word(said[after]):
            continue
        start = i
        while start > 0 and (key(said[start - 1]) in OF | _RUPEES or said[start - 1] == ","):
            start -= 1
        slip = start
        while start > 0 and is_amount_word(said[start - 1]):
            start -= 1
        if start < slip:
            return " ".join(said[:start] + said[after:])
    return text


def _amount(clause: Clause) -> tuple[str, range] | None:
    """The words that name money. A weight, a pack size and a date are not money."""
    runs: list[range] = []
    i = 0
    while i < len(clause.words):
        if not _is_money_word(clause, i):
            i += 1
            continue
        start = i
        while i < len(clause.words) and _is_money_word(clause, i):
            i += 1
        following = clause.keys[i] if i < len(clause.keys) else ""
        if following == "ke" and i + 1 < len(clause.words) and clause.words[start].count("-"):
            if is_amount_word(clause.words[i + 1]):
                i += 2
        elif following in _w("mein में me") and clause.keys[i + 1:i + 2] == [key("se")]:
            continue  # "2000 mein se 1500 diye": the first number is the whole debt
        elif following in KG | BUYER or following in _w("tareekh tarikh din hafte january december"):
            continue
        if only_digits(clause.text) and not clause.words[start][0].isdigit():
            continue
        runs.append(range(start, i))
    if not runs:
        return None
    best = max(runs, key=lambda r: (parse_amount(" ".join(clause.words[r.start:r.stop])) or 0, len(r)))
    return " ".join(clause.words[best.start:best.stop]), best


def _is_money_word(clause: Clause, i: int) -> bool:
    word = clause.words[i]
    if "-" in word:
        return all(is_amount_word(part) for part in word.split("-"))
    # "likh do" and "de do" end with the verb do, not the number two.
    if clause.keys[i] == "do" and i > 0 and clause.keys[i - 1] in _w("likh de bata kar hata kal kaat"):
        return False
    return is_amount_word(word)


_AT_THEIRS = re.compile(r"\b(?:ke|के)\s+(?:yahan|yahaan|यहाँ|यहां|paas|पास)\s+(?=se\b|से\b|से\s)", re.IGNORECASE)
_IN_HAND = re.compile(
    r"\b(?:ke|के)\s+(?:(?:haath|hath|हाथ)\s+(?:mein|me|में)|(?:khate|khaate|खाते)\s+(?:mein|me|में)(?=.*\b(?:online|upi|bank|gpay|phonepe|paytm))"
    r"|(?:ghar|घर)(?=\s+₹?\d))(?=\s)", re.IGNORECASE)


def _plainly(clause: Clause) -> Clause:
    """ "Gupta ji ke yahan se" is from Gupta ji. "Ke haath mein", "ke ghar 420 ka" and "ke khate mein online" are to them."""
    text = _IN_HAND.sub("ko", _AT_THEIRS.sub("", clause.text))
    return clause if text == clause.text else Clause(text)


def _named(clause: Clause, particles: frozenset[str]) -> str | None:
    """The name in front of ne, ko, se or ka."""
    for i, word in enumerate(clause.keys):
        if word not in particles:
            continue
        start = i
        while start > 0 and i - start < 3:
            before = clause.keys[start - 1]
            if (before in NOT_A_NAME and before not in HONORIFICS) or is_amount_word(before):
                break
            start -= 1
        name = clause.words[start:i]
        if any(key(w) not in HONORIFICS for w in name):
            return " ".join(name)
    return None


def _first_name(clause: Clause) -> str | None:
    """Southern and eastern languages have no word for "ne": the giver simply comes first."""
    name: list[str] = []
    for word, k in zip(clause.words, clause.keys, strict=True):
        if not name and k in ANY_DATE_WORD:
            continue  # "kal Sunita 300 de gayi"
        if (k in NOT_A_NAME and k not in HONORIFICS) or is_amount_word(word) or len(name) == 3:
            break
        name.append(word)
    return " ".join(name) or None


def _date_text(clause: Clause) -> str | None:
    found = [i for i, k in enumerate(clause.keys) if k in ANY_DATE_WORD and k not in _w("abhi pichla gaya gayi gaye")]
    if not found:
        return None
    start, stop = found[0], found[-1] + 1
    while start > 0 and is_amount_word(clause.words[start - 1]) and clause.keys[start] in _w(
        "tareekh tarikh din hafte january february march april may june july august september october november december"
    ):
        start -= 1
    if stop < len(clause.keys) and clause.keys[stop] in _w("ke ki"):
        stop = min(stop + 2, len(clause.words))
    return " ".join(clause.words[start:stop])


def _entry(clause: Clause) -> HeardEntry | None:
    said, clause = clause, _plainly(clause)
    amount = _amount(clause)
    giver, receiver, source = _named(clause, NE), _named(clause, KO), _named(clause, SE)
    owner = _named(clause, OF)
    has = clause.has
    came_and_gave, took_away, left_here = clause.went("de"), clause.went("le"), clause.went("chhod") or clause.went("chod")
    if (clause.has(_w("unhone")) or came_and_gave or took_away or left_here) and not (giver or receiver or source):
        giver = _first_name(clause)
    if not (giver or receiver or source or owner) and has(_w("returned")):
        giver = _first_name(clause)  # "Sunita returned 300"
    if not (giver or receiver or source or owner) and clause.keys[:1] == ["paid"]:
        receiver = _first_name(Clause(" ".join(clause.text.split()[1:])))  # "Paid Gupta ji 1000"
    party = giver or receiver or source or owner
    gave, goods = has(GAVE) or came_and_gave or (has(PAYMENT) and has(_w("kar kiya ki"))), clause.names_goods()
    kind: EntryType | str = "unclear"
    side = "unknown"
    refunded = False
    due: str | None = None
    happened: str | None = _date_text(clause)
    E = EntryType

    if has(NOT) and has(_w("ab kabhi")) and has(_w("ayega aayega milega dega denge")) and party and amount is None:
        kind = E.WRITE_OFF
    elif has(WILL) and not has(GAVE):
        kind = "due_to_receive" if giver or (has(_w("dega degi denge")) and not receiver) else "due_to_pay"
        due, happened = happened, None
    elif has(NOT):
        return None  # "paisa nahi diya" is news, not money
    elif has(_w("galla galle gulle box")) and not has(GAVE, TOOK):
        kind, party = "cash_count", None
    elif has(SALES):
        kind, party = E.DAILY_SALES, None
    elif has(_w("bank")) and has(_w("dala daala jama nikala nikale")):
        kind, party = E.TRANSFER, None
        side = "to_cash" if has(_w("nikala nikale")) else "to_bank"
    elif has(INTEREST) and has(GAVE):
        kind = E.INTEREST_PAID
    elif has(LOSS) and not left_here:
        kind = E.DISCOUNT_RECEIVED if giver else E.DISCOUNT_GIVEN
    elif has(HOME) and has(TOOK, GAVE):
        kind, party = E.OWNER_TOOK, None
    elif has(OWN) and has(_w("dala daala lagaya")):
        kind, party = E.OWNER_ADDED, None
    elif has(OLD_DEBT) and has(CREDIT):
        kind, side = E.OPENING_BALANCE, "shop_owes_them" if receiver and has(_w("dena")) else "they_owe_shop"
    elif has(BACK) and goods:
        kind = E.SUPPLIER_RETURN if receiver else E.CUSTOMER_RETURN
        refunded = has(CASH) or has(_w("refund"))
    elif has(SPEND) and has(GAVE, _w("hua bhara")) and not (receiver and has(CREDIT, OLD_DEBT)):
        kind, party = E.EXPENSE, None
    elif giver and (came_and_gave or left_here) and has(GOODS) and not has(BACK):
        kind = E.PURCHASE_CREDIT if has(CREDIT, _w("baad")) else "unclear"  # goods dropped off. Were they paid for?
    elif has(LOAN, PAID_OFF) and gave and owner and not (giver or receiver):
        kind, party = E.LOAN_REPAID if has(LOAN) else E.SUPPLIER_PAID, owner
    elif owner and has(_w("khate khata naam")) and has(_w("likh likho jod jodo")) and not has(BACK, GAVE):
        kind = E.CREDIT_SALE
    elif source and has(GOODS):
        kind = E.PURCHASE_CREDIT if has(CREDIT, _w("baad")) else E.PURCHASE_CASH
    elif not party and has(GOODS) and has(TOOK, CAME):
        kind = E.PURCHASE_CASH if has(CASH) else "unclear"
    elif source and has(TOOK):
        kind = E.LOAN_TAKEN
    elif (
        (source and has(CAME, BACK))
        or (giver and (gave or has(BACK)))
        or (owner and not (giver or receiver) and not goods and (has(CAME) or clause.went("mil")))  # "Imran ka 400 mil gaya"
    ):
        kind = E.PAYMENT_RECEIVED
    elif giver and has(TOOK):
        kind = E.CREDIT_SALE if goods or has(CREDIT) else E.CASH_LENT if has(CASH) else "unclear"
    elif receiver and has(BACK) and has(GAVE):
        kind = E.LOAN_REPAID
    elif receiver and (goods or has(CREDIT)) and (gave or has(CREDIT)):
        kind = E.CASH_LENT if has(CASH) and not goods else E.CREDIT_SALE
    elif receiver and gave:
        kind = E.SUPPLIER_PAID
    elif amount is None:
        return None

    return HeardEntry(
        type=kind,  # type: ignore[arg-type]
        party_text=party,
        amount_text=amount[0] if amount else None,
        amount_rupees=parse_amount(amount[0]) if amount else None,
        money_pot="bank" if (has(BANK) or clause.by_cheque()) and kind != E.TRANSFER else "cash" if has(CASH) else "unknown",
        refunded=refunded,
        side=side,  # type: ignore[arg-type]
        due_text=due,
        happened_text=happened,
        source_words=said.text.strip(),
    )


_STOCK = (
    (StockType.RUNNING_LOW, _w("khatam-ho kam")),
    (StockType.EXPIRED, _w("expire expired kharab phenkna phenk phenki")),
    (StockType.ASKED_FOR, _w("maang mang maangi")),
    (StockType.STILL_THERE, _w("pada padi pade")),
    (StockType.RAN_OUT, _w("khatam khallas samaapt")),
)
_STOCK_NOISE = _w("khatam ho gaya gayi gaye rahi raha rahe kam hai hain abhi bhi customer log ek koi expire expired kharab"
                  " maang mang tha thi pada padi pade aaya aayi aaye wala vala carton packet peti bori mangwana mangwao"
                  " mangao order mangana mangwa karo do kar lo naya the ka ki ke ko sirf bacha bachi bache"
                  " khatta khatti phenkna phenk phenki pada"
                  " grahak rakhte kya the diya di de la last gai gae kar") | GOODS | OPENED | LAST_ONE | INQUIRED | BUYER


def _stock(clause: Clause) -> HeardStock | None:
    if clause.said_not():
        return None
    order = clause.has(ORDER)
    kind: StockType | None = None
    ending = clause.has(_w("khatam")) and clause.has(_w("rahi raha rahe hone"))
    if clause.has(INQUIRED):
        kind = StockType.ASKED_FOR
    elif clause.has(LAST_ONE) and clause.has(OPENED):
        kind = StockType.RUNNING_LOW  # the last box was opened, so there is still some
    elif ending or (clause.has(_w("kam")) and clause.has(_w("bacha bachi hai"))):
        kind = StockType.RUNNING_LOW
    else:
        kind = next((k for k, words in _STOCK if clause.has(words)), None)
    if kind is None and clause.has(_w("aaya aayi aaye")) and clause.has(KG):
        kind = StockType.ARRIVED
    if kind is None and not order:
        return None
    quantity = next(
        (f"{clause.words[i]} {clause.words[i + 1]}" for i in range(len(clause.words) - 1)
         if is_amount_word(clause.words[i]) and clause.keys[i + 1] in KG),
        None,
    )
    item = " ".join(
        w for w, k, after in zip(clause.words, clause.keys, [*clause.keys[1:], ""], strict=True)
        # "chai" also sounds like six, so a word is a number only in front of what it counts.
        if k not in _STOCK_NOISE | KG and not (is_amount_word(w) and (w[0].isdigit() or after in KG | BUYER))
    )
    if not item:
        return None
    return HeardStock(
        type=kind or StockType.RUNNING_LOW,
        item_text=item,
        quantity_text=quantity,
        order=order or kind in (StockType.RUNNING_LOW, StockType.RAN_OUT),
    )


def asks_price(text: str) -> bool:
    """ "Cheeni kitne ki aayi thi?" and "cheeni ka rate"."""
    said = " ".join(keys(text))
    return bool(re.search(r"\bkitne (?:ki|ka|ke|mein)\b|\b(?:rate|ret|bhav|dam|price|prais)\b", said))


_ONE = _w("ek 1")


def just_one(quantity: str | None) -> bool:
    return bool(quantity) and key((quantity or "").split()[0]) in _ONE


def rate_said(text: str) -> tuple[int, str] | None:
    """ "44 rupaye kilo", "₹44 ka packet": what one of them costs, in rupees. "50 kilo" alone is only how much came.

    "Ek peti 300 ki" is the same thing, said the other way round.
    """
    said = Clause(re.sub(r"₹\s?(\d[\d,]*)", r"\1 rupaye", text))
    k = said.keys
    for i in range(1, len(k)):
        if k[i] not in KG:
            continue
        if k[i - 1] in _ONE:
            after = " ".join(takewhile(is_amount_word, said.words[i + 1:]))
            if after and (rupees := parse_amount(after)):
                return rupees, said.words[i]
        j = i - 1
        while j >= 0 and (k[j] in OF | _RUPEES | _w("per prati har ek bhaav rate")):
            j -= 1
        if j < i - 1 and j >= 0 and is_amount_word(said.words[j]) and (rupees := parse_amount(said.words[j])):
            return rupees, said.words[i]
    return None


def goods_were_left(text: str) -> bool:
    """ "maal utra", "saman chhod gaya": goods that came to the shop."""
    clause = Clause(text)
    return clause.has(GOODS) and (clause.has(UNLOADED) or clause.went("chhod") or clause.went("chod"))


def last_one_opened(text: str) -> bool:
    clause = Clause(text)
    return clause.has(LAST_ONE) and clause.has(OPENED) and not clause.said_not()


def _question(clause: Clause) -> HeardQuestion:
    has = clause.has
    party = _named(clause, OF | KO | SE)
    if party is None and only_digits(clause.text) and has(_w("dena lena")):
        party = _first_name(clause)
    kind = QuestionKind.UNSUPPORTED
    if has(_w("kahan")) and has(_w("gaya gaye")):
        kind = QuestionKind.MONEY_WENT
    elif has(_w("kisko")) and has(_w("dena deni")):
        kind = QuestionKind.WHO_TO_PAY
    elif has(_w("kisse")):
        kind = QuestionKind.WHO_TO_ASK
    elif has(_w("sabse")) and has(CREDIT, _w("zyada")):
        kind = QuestionKind.TOP_DEBTOR
    elif has(_w("kharcha")):
        kind = QuestionKind.SPENT
    elif has(_w("galla galle")) or has(CASH):
        kind = QuestionKind.CASH
    elif party and has(CREDIT, _w("bacha dena lena hisaab")):
        kind = QuestionKind.BALANCE
    elif has(CREDIT, _w("lena")) and not party:
        kind = QuestionKind.TOTAL_UDHAAR
    elif has(_w("aayi aaya aaye bhaav rate ret")):
        kind = QuestionKind.LAST_ARRIVAL
    item = None
    if kind is QuestionKind.LAST_ARRIVAL:
        item = clause.words[0]
        party = None
    return HeardQuestion(kind=kind, party_text=party, item_text=item, when_text=_date_text(clause) or _span(clause))


def _span(clause: Clause) -> str | None:
    return " ".join(w for w, k in zip(clause.words, clause.keys, strict=True) if k in _w("is hafte mahine")) or None


def _complete(clause: Clause) -> bool:
    return bool(_amount(clause)) or clause.has(QUESTION, WILL, NOT) or _stock(clause) is not None


def _clauses(text: str) -> list[Clause]:
    parts = re.split(r"[;!?।\n]+|[.,](?!\d)|\s+(?:aur|phir|और|फिर|ani|आणि|and)\s+", text)
    clauses = [Clause(p) for p in parts if p and p.strip()]
    joined: list[Clause] = []
    for clause in clauses:
        complete = _complete(clause)
        # "Ramesh aaya tha, 800 de gaya": the amount needs the name before the pause.
        nameless = _amount(clause) is not None and not _named(clause, PARTICLES) and not clause.has(QUESTION, WILL, NOT)
        if joined and (not complete or (nameless and not _complete(joined[-1]))):
            joined[-1] = Clause(f"{joined[-1].text} {clause.text}")
        else:
            joined.append(clause)
    return joined


_NAME_THEN_PAUSE = re.compile(r"^(\s*[A-Za-z]+),(?=\s*\S)")


def understand(text: str) -> Heard:
    if only_digits(text):  # Saaras writes a pause after the name as a comma: "Sunita, ₹200 ফেরত দিয়েছে"
        text = _NAME_THEN_PAUSE.sub(r"\1", text)
    reply = read_reply(text)
    if reply is not Reply.UNCLEAR:
        intent = Intent.CONFIRM if reply is Reply.YES else Intent.REJECT
        return Heard(intent=intent, entries=[], stock=[], question=None)

    entries: list[HeardEntry] = []
    stock: list[HeardStock] = []
    question: HeardQuestion | None = None
    party: str | None = None
    for clause in _clauses(_corrected(text)):
        inquired = clause.has(INQUIRED) and clause.has(BUYER) and not _amount(clause)  # "log pooch rahe the, Diaper hai kya?"
        if clause.has(QUESTION) and not inquired:
            question = _question(clause)
            question.party_text = question.party_text or (party if question.kind is QuestionKind.TOTAL_UDHAAR else None)
            if question.party_text and question.kind is QuestionKind.TOTAL_UDHAAR:
                question.kind = QuestionKind.BALANCE
            continue
        if (signal := _stock(clause)) and not (_amount(clause) and _named(clause, NE | KO | SE)):
            stock.append(signal)
            continue
        entry = _entry(clause)
        if entry is None:
            continue
        previous = entries[-1] if entries else None
        # "..., Friday ko dega" adds a date to the udhaar just mentioned.
        if entry.type in ("due_to_receive", "due_to_pay") and entry.amount_text is None and previous:
            previous.due_text = entry.due_text
            continue
        # "500 ka saman, 200 diya" is one part-paid sale.
        if entry.party_text is None and previous and previous.type == EntryType.CREDIT_SALE and clause.has(GAVE):
            entry.type, entry.party_text = EntryType.PAYMENT_RECEIVED, previous.party_text
            entry.source_words = previous.source_words = f"{previous.source_words}, {clause.text.strip()}"
        entries.append(entry)
        party = entry.party_text or party
    if entries or stock:
        return Heard(intent=Intent.RECORD, entries=entries, stock=stock, question=question)
    if question:
        return Heard(intent=Intent.QUESTION, entries=[], stock=[], question=question)
    return Heard(intent=Intent.UNCLEAR, entries=[], stock=[], question=None)
