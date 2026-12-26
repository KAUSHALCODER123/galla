"""A message shown in the shopkeeper's language, only to be read. Nothing here makes a card or an entry.

A translation can change a number or a date without anyone noticing. So every number, month, weekday and "lakh"
is compared with the message, and when one differs or can't be compared, the translation is not shown.
"""
import re
import unicodedata
from collections import Counter

LONGEST = 1500  # a translation is asked for in one go

_SCRIPTS = {
    "bn": "\u0980-\u09ff", "pa": "\u0a00-\u0a7f", "gu": "\u0a80-\u0aff", "od": "\u0b00-\u0b7f", "ta": "\u0b80-\u0bff",
    "te": "\u0c00-\u0c7f", "kn": "\u0c80-\u0cff", "ml": "\u0d00-\u0d7f",
}
_MARATHI = re.compile(r"(?<!\w)(?:आहे|आहेत|आणि|तुमचे|तुमचा|तुमची|तुमच्या|करा|झाले|झाली|भरा)(?!\w)")
_HINDI_IN_ENGLISH = re.compile(
    r"\b(?:hai|hain|aapka|aapke|aapki|aapko|ka|ki|ke|ko|mein|karein|kare|nahi|nahin|bhai|bhejo|gaya|gaye|rupaye)\b",
    re.IGNORECASE)

# Months, weekdays, then lakh, crore, thousand and hundred. "/" separates spellings.
_NAMES = {
    "en": """jan/january feb/february mar/march apr/april may jun/june jul/july aug/august sep/sept/september oct/october
        nov/november dec/december | mon/monday tue/tues/tuesday wed/wednesday thu/thur/thurs/thursday fri/friday
        sat/saturday sun/sunday | lakh/lakhs/lac/lacs crore/crores/cr thousand/hazaar/hazar/k hundred/sau""",
    "hi": """जनवरी फरवरी/फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर/सितम्बर अक्टूबर/अक्तूबर नवंबर/नवम्बर दिसंबर/दिसम्बर |
        सोमवार मंगलवार/मंगल बुधवार गुरुवार/गुरूवार/बृहस्पतिवार शुक्रवार शनिवार रविवार | लाख करोड़/करोड हज़ार/हजार सौ""",
    "mr": """जानेवारी फेब्रुवारी मार्च एप्रिल मे जून जुलै ऑगस्ट सप्टेंबर ऑक्टोबर नोव्हेंबर डिसेंबर |
        सोमवार मंगळवार बुधवार गुरुवार/गुरूवार शुक्रवार शनिवार रविवार | लाख कोटी हजार शंभर/शे""",
    "bn": """জানুয়ারি/জানুয়ারী ফেব্রুয়ারি/ফেব্রুয়ারী মার্চ এপ্রিল মে জুন জুলাই আগস্ট/অগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর |
        সোমবার মঙ্গলবার বুধবার বৃহস্পতিবার শুক্রবার শনিবার রবিবার | লাখ/লক্ষ কোটি হাজার শো/শত""",
    "gu": """જાન્યુઆરી ફેબ્રુઆરી માર્ચ એપ્રિલ મે જૂન જુલાઈ ઓગસ્ટ/ઑગસ્ટ સપ્ટેમ્બર ઓક્ટોબર/ઑક્ટોબર નવેમ્બર ડિસેમ્બર |
        સોમવાર મંગળવાર બુધવાર ગુરુવાર શુક્રવાર શનિવાર રવિવાર | લાખ કરોડ હજાર સો""",
    "kn": """ಜನವರಿ ಫೆಬ್ರವರಿ/ಫೆಬ್ರುವರಿ ಮಾರ್ಚ್ ಏಪ್ರಿಲ್ ಮೇ ಜೂನ್ ಜುಲೈ ಆಗಸ್ಟ್ ಸೆಪ್ಟೆಂಬರ್ ಅಕ್ಟೋಬರ್ ನವೆಂಬರ್ ಡಿಸೆಂಬರ್ |
        ಸೋಮವಾರ ಮಂಗಳವಾರ ಬುಧವಾರ ಗುರುವಾರ ಶುಕ್ರವಾರ ಶನಿವಾರ ಭಾನುವಾರ/ರವಿವಾರ | ಲಕ್ಷ ಕೋಟಿ ಸಾವಿರ ನೂರು""",
    "ml": """ജനുവരി ഫെബ്രുവരി മാർച്ച് ഏപ്രിൽ മേയ്/മെയ് ജൂൺ ജൂലൈ/ജൂലായ് ഓഗസ്റ്റ്/ആഗസ്റ്റ് സെപ്റ്റംബർ/സെപ്തംബർ ഒക്ടോബർ
        നവംബർ ഡിസംബർ | തിങ്കളാഴ്ച ചൊവ്വാഴ്ച ബുധനാഴ്ച വ്യാഴാഴ്ച വെള്ളിയാഴ്ച ശനിയാഴ്ച ഞായറാഴ്ച | ലക്ഷം കോടി ആയിരം നൂറ്""",
    "od": """ଜାନୁଆରୀ/ଜାନୁଆରି ଫେବୃଆରୀ/ଫେବ୍ରୁଆରୀ/ଫେବୃୟାରୀ ମାର୍ଚ୍ଚ/ମାର୍ଚ୍ଚ୍ ଏପ୍ରିଲ ମଇ/ମେ ଜୁନ/ଜୁନ୍ ଜୁଲାଇ ଅଗଷ୍ଟ ସେପ୍ଟେମ୍ବର ଅକ୍ଟୋବର
        ନଭେମ୍ବର ଡିସେମ୍ବର | ସୋମବାର ମଙ୍ଗଳବାର ବୁଧବାର ଗୁରୁବାର ଶୁକ୍ରବାର ଶନିବାର ରବିବାର | ଲକ୍ଷ କୋଟି ହଜାର ଶହ""",
    "pa": """ਜਨਵਰੀ ਫਰਵਰੀ/ਫ਼ਰਵਰੀ ਮਾਰਚ ਅਪ੍ਰੈਲ ਮਈ ਜੂਨ ਜੁਲਾਈ ਅਗਸਤ ਸਤੰਬਰ ਅਕਤੂਬਰ ਨਵੰਬਰ ਦਸੰਬਰ |
        ਸੋਮਵਾਰ ਮੰਗਲਵਾਰ ਬੁੱਧਵਾਰ ਵੀਰਵਾਰ ਸ਼ੁੱਕਰਵਾਰ ਸ਼ਨੀਵਾਰ/ਸ਼ਨਿੱਚਰਵਾਰ ਐਤਵਾਰ | ਲੱਖ ਕਰੋੜ ਹਜ਼ਾਰ ਸੌ""",
    "ta": """ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட்/ஆகஸ்டு செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர் |
        திங்கட்கிழமை/திங்கள் செவ்வாய் புதன் வியாழன்/வியாழக்கிழமை வெள்ளி சனிக்கிழமை ஞாயிறு/ஞாயிற்றுக்கிழமை |
        லட்சம்/இலட்சம் கோடி ஆயிரம் நூறு""",
    "te": """జనవరి ఫిబ్రవరి మార్చి ఏప్రిల్ మే జూన్ జూలై/జులై ఆగస్టు/ఆగస్ట్ సెప్టెంబర్/సెప్టెంబరు అక్టోబర్/అక్టోబరు నవంబర్/నవంబరు
        డిసెంబర్/డిసెంబరు | సోమవారం మంగళవారం బుధవారం గురువారం శుక్రవారం శనివారం ఆదివారం | లక్షలు/లక్షల/లక్ష కోట్ల/కోటి వేల/వెయ్యి వంద""",
}
_SCALES = 19  # names from here on are lakh, crore, thousand and hundred


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", re.sub("[\u200b-\u200d]", "", text)).lower()


def _names(table: str) -> dict[str, int]:
    return {_plain(spelling): i for i, name in enumerate(table.replace("|", " ").split()) for spelling in name.split("/")}


_WORDS = {code: _names(table) for code, table in _NAMES.items()}
_LETTERS = "a-z\u0900-\u0963\u0966-\u0d7f"
_WORD = re.compile(rf"[{_LETTERS}]+")
_DATE = r"\d{1,4}(?:(?P<sep>[/.-])\d{1,2}(?P=sep)\d{1,4}|/\d{1,2})(?!\d)"
_NUMBER = re.compile(rf"(?P<date>{_DATE})|\d[\d,]*(?:\.\d+)?")


def language_of(text: str) -> str:
    """The language it is written in, such as "ta". Hindi in English letters is Hindi."""
    counts = {code: len(re.findall(f"[{letters}]", text)) for code, letters in _SCRIPTS.items()}
    counts["hi"] = len(re.findall("[\u0900-\u097f]", text))
    counts["en"] = len(re.findall("[A-Za-z]", text)) // 3  # names and "EMI" stay in English letters everywhere
    found = max(counts, key=lambda code: counts[code])
    if found == "hi" and _MARATHI.search(text):
        return "mr"
    return "hi" if found == "en" and len(_HINDI_IN_ENGLISH.findall(text)) >= 2 else found


def _name(word: str, names: dict[str, int]) -> int | None:
    """Indian languages add endings to a word: ஜனவரிக்குள் is "before January". Short words must match whole."""
    if word in names:
        return names[word]
    return next((i for name, i in names.items() if len(name) > 4 and name[0] > "z" and word.startswith(name)), None)


def _digits(text: str) -> str:
    return "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)


def _facts(text: str, language: str) -> Counter[str] | None:
    """Every number, and each month, weekday and "lakh" with the number beside it. None: an amount is in words."""
    text = _digits(_plain(text))
    names = _WORDS["en"] | _WORDS[language]
    facts: Counter[str] = Counter()
    for found in _NUMBER.finditer(text):
        if found["date"]:
            facts["/".join(str(int(part)) for part in re.split(r"[/.-]", found[0]))] += 1
        else:
            whole, _, part = found[0].replace(",", "").partition(".")
            facts[f"{int(whole)}.{part.rstrip('0')}"] += 1
    for word in _WORD.finditer(text):
        name = _name(word[0], names)
        if name is None:
            continue
        before = re.search(r"(\d[\d,.]*)(?:st|nd|rd|th|ই|শে|লা|রা|ঠা)?[\s-]*$", text[:word.start()])
        if name >= _SCALES:
            if not before:
                return None
            facts[f"{name}:{before[1]}"] += 1
        elif name >= 12:
            facts[f"{name}"] = 1  # a weekday, however often it is said
        else:
            after = re.match(r"[\s-]*(\d{1,2})(?!\d)", text[word.end():])
            day = before if before and len(before[1]) <= 2 else after
            if day or word[0] != "may":  # "a charge may apply" is not the month
                facts[f"{name}:{int(day[1]) if day else ''}"] += 1
    return facts


def same_facts(text: str, translated: str, language: str) -> bool:
    """True when no amount or date changed. False also when that can't be told."""
    said = _facts(text, language_of(text))
    return said is not None and said == _facts(translated, language)
