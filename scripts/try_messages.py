"""Made-up bill, EMI and UPI messages in ten Indian languages, read by the real Sarvam. Which ones become a card?

    python -m scripts.try_messages            the table for docs/STATUS.md
    python -m scripts.try_messages --words    also what Sarvam read in each message that went wrong

Uses the key in .env, no database, and not the live app's daily limit.
"""
# ruff: noqa: T201
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime

from galla.config import load
from galla.providers.sarvam import Sarvam
from galla.understand.message import Message, clean, to_card

READ_AT = datetime(2026, 12, 26, 12, tzinfo=UTC)
DUE = date(2027, 1, 5)
# A power bill of 1,840 due on 5 January, an EMI of 4,250 due on 5 January, and 640 received by UPI from Imran.
MESSAGES = {
    "Hindi": (
        "प्रिय ग्राहक, आपका बिजली बिल रु. 1,840 है। अंतिम तिथि 05/01/2027। देरी पर रु. 50 जुर्माना। - सूरज बिजली",
        "सरल फाइनेंस: आपके लोन की किस्त ₹4,250 दिनांक 05/01/2027 को देय है।",
        "आपके खाते XX4417 में इमरान से UPI द्वारा ₹640 जमा हुए। नागरिक बैंक"),
    "Marathi": (
        "प्रिय ग्राहक, तुमचे वीज बिल रु. 1,840 आहे. शेवटची तारीख 05/01/2027. उशीर झाल्यास रु. 50 दंड. - सूरज वीज",
        "सरल फायनान्स: तुमच्या कर्जाचा हप्ता ₹4,250 दिनांक 05/01/2027 रोजी देय आहे.",
        "तुमच्या खात्यात XX4417 इमरान यांच्याकडून UPI द्वारे ₹640 जमा झाले. नागरिक बँक"),
    "Tamil": (
        "அன்பான வாடிக்கையாளரே, உங்கள் மின் கட்டணம் ரூ. 1,840. கடைசி தேதி 05/01/2027. தாமதமானால் ரூ. 50 அபராதம். - சூரஜ் மின்சாரம்",
        "சரள் ஃபைனான்ஸ்: உங்கள் கடன் தவணை ரூ. 4,250 05/01/2027 அன்று செலுத்த வேண்டும்.",
        "உங்கள் கணக்கு XX4417 இல் இம்ரான் இடமிருந்து UPI மூலம் ரூ. 640 வரவு வைக்கப்பட்டது. நாகரிக் வங்கி"),
    "Telugu": (
        "ప్రియమైన వినియోగదారు, మీ కరెంటు బిల్లు రూ. 1,840. చివరి తేదీ 05/01/2027. ఆలస్యమైతే రూ. 50 జరిమానా. - సూరజ్ విద్యుత్",
        "సరళ్ ఫైనాన్స్: మీ లోన్ వాయిదా రూ. 4,250 05/01/2027 న చెల్లించాలి.",
        "మీ ఖాతా XX4417 లో ఇమ్రాన్ నుండి UPI ద్వారా రూ. 640 జమ అయ్యాయి. నాగరిక్ బ్యాంక్"),
    "Kannada": (
        "ಪ್ರಿಯ ಗ್ರಾಹಕರೇ, ನಿಮ್ಮ ವಿದ್ಯುತ್ ಬಿಲ್ ರೂ. 1,840. ಕೊನೆಯ ದಿನಾಂಕ 05/01/2027. ತಡವಾದರೆ ರೂ. 50 ದಂಡ. - ಸೂರಜ್ ವಿದ್ಯುತ್",
        "ಸರಳ್ ಫೈನಾನ್ಸ್: ನಿಮ್ಮ ಸಾಲದ ಕಂತು ರೂ. 4,250 05/01/2027 ರಂದು ಪಾವತಿಸಬೇಕು.",
        "ನಿಮ್ಮ ಖಾತೆ XX4417 ಗೆ ಇಮ್ರಾನ್ ಅವರಿಂದ UPI ಮೂಲಕ ರೂ. 640 ಜಮಾ ಆಗಿದೆ. ನಾಗರಿಕ್ ಬ್ಯಾಂಕ್"),
    "Malayalam": (
        "പ്രിയ ഉപഭോക്താവേ, നിങ്ങളുടെ വൈദ്യുതി ബിൽ രൂ. 1,840. അവസാന തീയതി 05/01/2027. വൈകിയാൽ രൂ. 50 പിഴ. - സൂരജ് വൈദ്യുതി",
        "സരൾ ഫിനാൻസ്: നിങ്ങളുടെ വായ്പാ തവണ രൂ. 4,250 05/01/2027 ന് അടയ്ക്കണം.",
        "നിങ്ങളുടെ അക്കൗണ്ട് XX4417 ൽ ഇമ്രാൻ UPI വഴി അയച്ച രൂ. 640 ലഭിച്ചു. നാഗരിക് ബാങ്ക്"),
    "Bengali": (
        "প্রিয় গ্রাহক, আপনার বিদ্যুৎ বিল ১,৮৪০ টাকা। শেষ তারিখ ০৫/০১/২০২৭। দেরি হলে ৫০ টাকা জরিমানা। - সূরজ বিদ্যুৎ",
        "সরল ফাইন্যান্স: আপনার ঋণের কিস্তি ₹4,250 05/01/2027 তারিখে দিতে হবে।",
        "আপনার অ্যাকাউন্ট XX4417-এ ইমরান থেকে UPI-তে ₹640 জমা হয়েছে। নাগরিক ব্যাংক"),
    "Gujarati": (
        "પ્રિય ગ્રાહક, તમારું વીજળી બિલ રૂ. 1,840 છે. છેલ્લી તારીખ 05/01/2027. મોડું થાય તો રૂ. 50 દંડ. - સૂરજ વીજળી",
        "સરલ ફાઇનાન્સ: તમારી લોનનો હપ્તો રૂ. 4,250 તારીખ 05/01/2027 ના રોજ ભરવાનો છે.",
        "તમારા ખાતા XX4417 માં ઇમરાન તરફથી UPI દ્વારા રૂ. 640 જમા થયા. નાગરિક બેંક"),
    "Punjabi": (
        "ਪਿਆਰੇ ਗਾਹਕ, ਤੁਹਾਡਾ ਬਿਜਲੀ ਦਾ ਬਿੱਲ ਰੁ. 1,840 ਹੈ। ਆਖਰੀ ਮਿਤੀ 05/01/2027। ਦੇਰੀ ਹੋਣ ਤੇ ਰੁ. 50 ਜੁਰਮਾਨਾ। - ਸੂਰਜ ਬਿਜਲੀ",
        "ਸਰਲ ਫਾਇਨਾਂਸ: ਤੁਹਾਡੇ ਲੋਨ ਦੀ ਕਿਸ਼ਤ ₹4,250 ਮਿਤੀ 05/01/2027 ਨੂੰ ਦੇਣੀ ਹੈ।",
        "ਤੁਹਾਡੇ ਖਾਤੇ XX4417 ਵਿੱਚ ਇਮਰਾਨ ਤੋਂ UPI ਰਾਹੀਂ ₹640 ਜਮ੍ਹਾ ਹੋਏ। ਨਾਗਰਿਕ ਬੈਂਕ"),
    "Odia": (
        "ପ୍ରିୟ ଗ୍ରାହକ, ଆପଣଙ୍କ ବିଦ୍ୟୁତ୍ ବିଲ୍ ଟ. 1,840। ଶେଷ ତାରିଖ 05/01/2027। ଡେରି ହେଲେ ଟ. 50 ଜରିମାନା। - ସୂରଜ ବିଦ୍ୟୁତ୍",
        "ସରଳ ଫାଇନାନ୍ସ: ଆପଣଙ୍କ ଋଣ କିସ୍ତି ₹4,250 05/01/2027 ରେ ଦେବାକୁ ହେବ।",
        "ଆପଣଙ୍କ ଖାତା XX4417 ରେ ଇମ୍ରାନଙ୍କ ଠାରୁ UPI ଦ୍ୱାରା ₹640 ଜମା ହେଲା। ନାଗରିକ ବ୍ୟାଙ୍କ"),
}
WANT = ((184_000, DUE), (425_000, DUE), (64_000, None))


def right(found: Message, text: str, want: tuple[int, date | None]) -> str:
    cards = [d for p in found.papers if (d := to_card(p, text, shop="Sharma General Store", owner="Mohan", today=READ_AT.date(),
                                                    read_at=READ_AT, linked=False))]
    if not cards:
        return "no card"
    line = cards[0].lines[0]
    if len(cards) > 1 or line.amount_paise != want[0]:
        return "WRONG CARD"
    return "yes" if getattr(line, "due_day", None) == want[1] else "no date"


def main() -> None:
    sarvam = Sarvam(load().sarvam_api_key, lambda _: None)
    jobs = [(name, clean(text)[0], want) for name, texts in MESSAGES.items() for text, want in zip(texts, WANT, strict=True)]
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(lambda job: sarvam.read_message(job[1]), jobs))
    marks = [right(found, text, want) for found, (_, text, want) in zip(got, jobs, strict=True)]
    print("| Language | Electricity bill | EMI | UPI received |\n|---|---|---|---|")
    for i, name in enumerate(MESSAGES):
        print(f"| {name} | " + " | ".join(marks[i * 3:i * 3 + 3]) + " |")
    print(f"\n{marks.count('yes')} of {len(marks)} right")
    if "--words" in sys.argv:
        for (name, text, _), found, mark in zip(jobs, got, marks, strict=True):
            if mark != "yes":
                print("\n", name, mark, "\n  ", text, "\n  ", [p.model_dump(exclude_none=True) for p in found.papers])


if __name__ == "__main__":
    main()
