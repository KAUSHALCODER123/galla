"""Writes Galla's fixed sentences and screen words in one more language, with Sarvam 105B.

  .venv/Scripts/python scripts/write-language.py ta bn                     only the missing lines
  .venv/Scripts/python scripts/write-language.py ta --again bill_not_read  write these lines again

The lines about who owes whom are written by hand below, and also show the model the tone. Names and
amounts are blanks, so they are never translated. Read the result before you commit it.
Translate (Mayura) is not used here: it turned "{name} owes you" into "you owe {name}".
"""
import json
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from galla.config import load  # noqa: E402
from galla.say import MESSAGES  # noqa: E402

BY_HAND = ("yes", "no", "owes", "owed", "did_credit_sale", "did_payment_received", "side_they_owe", "side_shop_owes",
           "plan_ask", "plan_short", "ask_goods_or_cash", "read_entry")
LANGUAGES: dict[str, tuple[str, str, str]] = {  # name, its letters, the lines written by hand
    "bn": ("Bengali", "\u0980-\u09ff", """হ্যাঁ
না
এখন {name}-এর কাছে আপনার {amount} পাওনা।
এখন {name}-কে {amount} দিতে হবে।
{name}-কে বাকিতে মাল
{name} টাকা দিয়েছেন
আমি ওঁর কাছে পাব
আমাকে ওঁকে দিতে হবে
{name}-এর কাছে {amount} চেয়ে নিন।
কাল {need} দিতে হবে। {gap} কম পড়ছে।
মাল না নগদ?
{what}: {amount}। লিখব?"""),
    "gu": ("Gujarati", "\u0a80-\u0aff", """હા
ના
હવે {name} પાસેથી {amount} લેવાના બાકી છે.
હવે {name}-ને {amount} આપવાના છે.
{name}-ને ઉધાર માલ
{name} તરફથી પૈસા મળ્યા
મારે એમની પાસેથી લેવાના છે
મારે એમને આપવાના છે
{name} પાસેથી {amount} માંગી લો.
કાલે {need} આપવાના છે. {gap} ઓછા પડે છે.
માલ કે રોકડ?
{what}: {amount}. લખી દઉં?"""),
    "kn": ("Kannada", "\u0c80-\u0cff", """ಹೌದು
ಇಲ್ಲ
ಈಗ {name} ನಿಮಗೆ {amount} ಕೊಡಬೇಕು.
ಈಗ ನೀವು {name}-ಗೆ {amount} ಕೊಡಬೇಕು.
{name}-ಗೆ ಸಾಲದಲ್ಲಿ ಸಾಮಾನು
{name} ಹಣ ಕೊಟ್ಟರು
ಅವರು ನನಗೆ ಕೊಡಬೇಕು
ನಾನು ಅವರಿಗೆ ಕೊಡಬೇಕು
{name} ಹತ್ತಿರ {amount} ಕೇಳಿ.
ನಾಳೆ {need} ಕೊಡಬೇಕು. {gap} ಕಡಿಮೆ ಇದೆ.
ಸಾಮಾನಾ, ನಗದಾ?
{what}: {amount}. ಬರೆಯಲಾ?"""),
    "ml": ("Malayalam", "\u0d00-\u0d7f", """അതെ
അല്ല
ഇപ്പോൾ {name} നിങ്ങൾക്ക് {amount} തരാനുണ്ട്.
ഇപ്പോൾ നിങ്ങൾ {name}-ന് {amount} കൊടുക്കാനുണ്ട്.
{name}-ന് കടത്തിന് സാധനം
{name} പണം തന്നു
അവർ എനിക്ക് തരാനുണ്ട്
ഞാൻ അവർക്ക് കൊടുക്കാനുണ്ട്
{name}-നോട് {amount} ചോദിക്കൂ.
നാളെ {need} കൊടുക്കണം. {gap} കുറവുണ്ട്.
സാധനമോ പണമോ?
{what}: {amount}. എഴുതട്ടെ?"""),
    "mr": ("Marathi", "\u0900-\u097f", """हो
नाही
आता {name}-कडून {amount} येणे बाकी आहे.
आता {name}-ला {amount} द्यायचे आहेत.
{name}-ला उधार माल
{name}-कडून पैसे मिळाले
मला त्यांच्याकडून घ्यायचे आहेत
मला त्यांना द्यायचे आहेत
{name}-कडे {amount} मागून घ्या.
उद्या {need} द्यायचे आहेत. {gap} कमी पडत आहेत.
माल की रोख?
{what}: {amount}. लिहू का?"""),
    "od": ("Odia", "\u0b00-\u0b7f", """ହଁ
ନା
ଏବେ {name}-ଙ୍କ ପାଖରୁ {amount} ପାଇବାକୁ ବାକି ଅଛି।
ଏବେ {name}-ଙ୍କୁ {amount} ଦେବାକୁ ଅଛି।
{name}-ଙ୍କୁ ବାକିରେ ମାଲ
{name} ଟଙ୍କା ଦେଲେ
ମୁଁ ତାଙ୍କଠାରୁ ପାଇବି
ମୋତେ ତାଙ୍କୁ ଦେବାକୁ ଅଛି
{name}-ଙ୍କୁ {amount} ମାଗନ୍ତୁ।
କାଲି {need} ଦେବାକୁ ଅଛି। {gap} କମ୍ ପଡ଼ୁଛି।
ମାଲ ନା ନଗଦ?
{what}: {amount}। ଲେଖିବି?"""),
    "pa": ("Punjabi", "\u0a00-\u0a7f", """ਹਾਂ
ਨਹੀਂ
ਹੁਣ {name} ਤੋਂ {amount} ਲੈਣੇ ਬਾਕੀ ਹਨ।
ਹੁਣ {name} ਨੂੰ {amount} ਦੇਣੇ ਹਨ।
{name} ਨੂੰ ਉਧਾਰ ਸਮਾਨ
{name} ਨੇ ਪੈਸੇ ਦਿੱਤੇ
ਮੈਂ ਉਨ੍ਹਾਂ ਤੋਂ ਲੈਣੇ ਹਨ
ਮੈਂ ਉਨ੍ਹਾਂ ਨੂੰ ਦੇਣੇ ਹਨ
{name} ਤੋਂ {amount} ਮੰਗ ਲਓ।
ਕੱਲ੍ਹ {need} ਦੇਣੇ ਹਨ। {gap} ਘੱਟ ਪੈ ਰਹੇ ਹਨ।
ਸਮਾਨ ਜਾਂ ਨਕਦ?
{what}: {amount}। ਲਿਖ ਦਿਆਂ?"""),
    "ta": ("Tamil", "\u0b80-\u0bff", """ஆமா
இல்லை
இப்போ {name} உங்களுக்கு {amount} தரணும்.
இப்போ நீங்க {name}-க்கு {amount} கொடுக்கணும்.
{name}-க்கு கடனில் பொருள்
{name} பணம் கொடுத்தார்
அவங்க எனக்கு தரணும்
நான் அவங்களுக்கு கொடுக்கணும்
{name} கிட்ட {amount} கேளுங்க.
நாளைக்கு {need} கொடுக்கணும். {gap} குறையுது.
பொருளா, பணமா?
{what}: {amount}. எழுதட்டுமா?"""),
    "te": ("Telugu", "\u0c00-\u0c7f", """అవును
కాదు
ఇప్పుడు {name} మీకు {amount} ఇవ్వాలి.
ఇప్పుడు మీరు {name}-కి {amount} ఇవ్వాలి.
{name}-కి అప్పుగా సరుకు
{name} డబ్బు ఇచ్చారు
వాళ్ళు నాకు ఇవ్వాలి
నేను వాళ్ళకి ఇవ్వాలి
{name}-ని {amount} అడగండి.
రేపు {need} ఇవ్వాలి. {gap} తక్కువ పడుతోంది.
సరుకా, నగదా?
{what}: {amount}. రాయమంటారా?"""),
}
PROMPT = """You write the text of Galla, a phone app for owners of very small Indian shops. Galla keeps the khata:
who owes the shop, whom the shop must pay, cash in the cash box, goods that run out.
Each line comes in Hindi and English with the same meaning. Write it in everyday spoken {language}, in {language}
script, the way a friendly local shopkeeper talks. Use common trade words, not bookish ones. Be polite.
Rules:
- Keep every blank such as {{name}}, {{amount}}, {{day}}, {{item}} exactly as it is, once each.
- Join an ending to a blank with a hyphen, as in the examples.
- Same meaning, same length, same punctuation as the Hindi. Add nothing: no greeting, no extra word.
- Keep the direction: who owes, who pays, whose money.
- Digits stay 0 to 9. Only Galla, Sarvam, AI, UPI, PIN, PDF, EMI, WhatsApp and Tele-MANAS may stay in English letters.
Reply with one JSON object that has the same numbers as keys and the {language} text as values."""
KEPT = {"Galla", "Sarvam", "AI", "UPI", "PIN", "PDF", "EMI", "WhatsApp", "Cowork", "Tele", "MANAS", "MB", "PM", "AM"}
Rows = dict[str, tuple[str, str, str]]


def screen_words() -> Rows:
    text = (ROOT / "web/src/words.ts").read_text(encoding="utf-8")
    one = r'"((?:[^"\\]|\\.)*)"'
    return {
        m[1]: (json.loads(f'"{m[2]}"'), json.loads(f'"{m[3]}"'), json.loads(f'"{m[4]}"'))
        for m in re.finditer(rf"^  (\w+): \[{one}, {one}, {one}\]", text, re.MULTILINE)
    }


def blanks(text: str) -> list[str]:
    return sorted(re.findall(r"{(\w+)}", text))


def problem(code: str, text: str, row: tuple[str, str, str]) -> str | None:
    """Why this line can't be used, or None."""
    hindi = row[1]
    if blanks(text) != blanks(hindi):
        return "blanks"
    bare = re.sub(r"{\w+}", "", text)
    if re.search(r"[\u0900-\u097f]", re.sub(r"{\w+}", "", hindi)):
        if not re.search(f"[{LANGUAGES[code][1]}]", bare):
            return "script"
        allowed = f"[{LANGUAGES[code][1]}\u0964\u200b-\u200d]"  # the danda is shared
        if re.search(r"[\u0900-\u0d7f]", re.sub(allowed, "", bare)):
            return "other script"
    if set(re.findall(r"[A-Za-z]+", bare)) - KEPT:
        return "English letters"
    if ("Galla" in bare) and "Galla" not in row[2]:
        return "added Galla"
    if len(bare) > 2.2 * len(re.sub(r"{\w+}", "", hindi)) + 10:
        return "too long"
    return None


def write(http: httpx.Client, code: str, rows: Rows) -> dict[str, str]:
    name, _, by_hand = LANGUAGES[code]

    def ask(lines: list[tuple[str, str, str]]) -> str:
        return json.dumps({i: {"hindi": r[1], "english": r[2]} for i, r in enumerate(lines, 1)}, ensure_ascii=False)

    keys = list(rows)
    examples = {str(i): line for i, line in enumerate(by_hand.splitlines(), 1)}
    reply = http.post("/v2/chat/completions", json={
        "model": "sarvam-105b", "temperature": 0.2, "max_tokens": 4000, "reasoning_effort": None,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": PROMPT.format(language=name)},
            {"role": "user", "content": ask([MESSAGES[k] for k in BY_HAND])},
            {"role": "assistant", "content": json.dumps(examples, ensure_ascii=False)},
            {"role": "user", "content": ask(list(rows.values()))},
        ],
    })
    if not reply.is_success:
        time.sleep(random.uniform(3, 9))  # too many at once; the caller asks again
        return {}
    try:
        found = json.loads(reply.json()["choices"][0]["message"]["content"])
        texts = {keys[int(n) - 1]: str(text).strip() for n, text in found.items()}
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return {}
    return {k: text for k, text in texts.items() if not problem(code, text, rows[k])}


def main() -> None:
    codes = [a for a in sys.argv[1:] if a in LANGUAGES]
    again = {a for a in sys.argv[1:] if a not in LANGUAGES and not a.startswith("--")}
    http = httpx.Client(
        base_url="https://api.sarvam.ai", headers={"api-subscription-key": load().sarvam_api_key}, timeout=60
    )
    for code in codes:
        by_hand = dict(zip(BY_HAND, LANGUAGES[code][2].splitlines(), strict=True))
        for folder, source in ((ROOT / "galla/lang", MESSAGES), (ROOT / "web/src/lang", screen_words())):
            file = folder / f"{code}.json"
            have: dict[str, str] = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
            have = {k: v for k, v in have.items() if k not in again}
            if source is MESSAGES:
                have |= by_hand
            have |= {k: r[1] for k, r in source.items() if not re.search(r"[^\W\d_]", re.sub(r"{\w+}", "", r[1]))}
            if "pin" in source:
                have["pin"] = "PIN"
            for _ in range(12):
                missing = [k for k in source if k not in have]
                parts = [missing[i:i + 10] for i in range(0, len(missing), 10)]
                with ThreadPoolExecutor(3) as pool:
                    for found in pool.map(lambda keys: write(http, code, {k: source[k] for k in keys}), parts):  # noqa: B023
                        have |= found
            file.write_text(
                json.dumps({k: have[k] for k in source if k in have}, ensure_ascii=False, indent=1) + "\n",
                encoding="utf-8", newline="\n",
            )
            print(code, folder, "missing:", [k for k in source if k not in have], flush=True)  # noqa: T201


if __name__ == "__main__":
    main()
