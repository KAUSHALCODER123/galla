"""Was that a clear yes? Anything short of clear counts as no answer."""
from enum import StrEnum

from .script import key, keys


class Reply(StrEnum):
    YES = "yes"
    NO = "no"
    UNCLEAR = "unclear"


_YES = {key(w) for w in "haan han ha haa ho hoy yes ok okay sahi theek thik bilkul pakka done correct".split()}
_NO = {key(w) for w in "nahi nahin nai na nako no mat galat cancel rehne chhodo".split()}
# "Hmm" as speech to text writes it. Its sound is one letter from "han", so it is named here.
_HUMMED = {"हं", "હં"}
# Words that may sit beside a yes or no without changing it.
_POLITE = {key(w) for w in "ji hai he bhai bhaiya beta likho likh do dijiye de lijiye kar karo save please abhi".split()}


def read_reply(text: str) -> Reply:
    if _HUMMED & set(text.split()):
        return Reply.UNCLEAR
    words = [w for w in keys(text) if w not in ".,!;"]  # a number counts as extra: "500 nahi 600" is a correction, not a no
    yes = any(w in _YES for w in words)
    no = any(w in _NO for w in words)
    extra = any(w not in _YES | _NO | _POLITE for w in words)
    if extra or yes == no:
        # "Likh do" on its own is an instruction to save. "Do" or "ji" alone is not.
        if not extra and not yes and not no and words[:1] in ([key("likh")], [key("likho")]):
            return Reply.YES
        return Reply.UNCLEAR
    return Reply.YES if yes else Reply.NO
