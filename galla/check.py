"""Decide what is still unclear in a draft. Unclear means ask, never guess."""
from .amounts import parse_amount


def questions(draft):
    asks = []
    if draft["type"] == "unclear":
        asks.append("Kya hua tha? Udhaar diya, paisa mila, ya kharcha?")
    if draft["type"] != "expense" and not draft["party_text"]:
        asks.append("Kiska naam likhoon?")
    ours = parse_amount(draft["amount_text"] or "")
    # The model's number is used only when our own reading of the words agrees.
    if ours is None or ours != draft["amount_rupees"]:
        asks.append("Kitna paisa? Amount phir se boliye.")
    return asks
