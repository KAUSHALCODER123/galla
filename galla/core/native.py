"""Shop words of nine languages, each with the Hindi word our rules already know.

With these, "Ramesh-க்கு ₹500 பொருள் கடனுக்கு கொடுத்தேன்" reads as "Ramesh ko 500 saman udhaar diya", so the
rules for names, directions, dates and yes or no stay in one place. A word that is not here is left as
it is, and what stays unclear is asked. "unhone diya" is a verb that says someone else gave.
"""
import re
import unicodedata

# Endings that follow a name or number written in English letters: Ramesh-কে.
_ENDINGS = """
bn | ko: কে | ka: র এর | mein: এ তে
gu | ko: ને | ne: એ | ka: નો ની નું ના
kn | ko: ಗೆ ಕ್ಕೆ | se: ಇಂದ | ka: ರ
ml | ko: ന് ക്ക് യ്ക്ക് | se: നോട് | ka: യുടെ ന്റെ
mr | ko: ला ना | ne: ने नी | se: कडून | ka: चा ची चे चं च्या
od | ko: କୁ ଙ୍କୁ | se: ଠାରୁ ଙ୍କଠାରୁ | ka: ର ଙ୍କ ଙ୍କର
pa | ko: ਨੂੰ | ne: ਨੇ | se: ਤੋਂ | ka: ਦਾ ਦੀ ਦੇ
ta | ko: க்கு வுக்கு | se: கிட்ட
te | ko: కి కు | se: నుండి | ka: ల
"""

_WORDS = """
bn | hazaar: হাজার | sau: শো শ | lakh: লাখ
 | se: থেকে | unhone diya: দিয়েছে দিয়েছেন দিলেন দিল দিলো | diya: দিলাম দিয়েছি | wapas: ফেরত শোধ | saman: মাল জিনিস
 | udhaar: বাকিতে বাকি ধার ধারে পাওনা | nakad: নগদ ক্যাশ | galle mein: ক্যাশবাক্সে গাল্লায় | hai: আছে হবে | mein: কাছে
 | khatam: শেষ ফুরিয়ে | ho: হয়ে | ho raha: যাচ্ছে আসছে | dena: দিতে | dega: দেবে দেবেন | kitna: কত | aaj: আজ | kal: কাল
 | tomorrow: আগামীকাল | yesterday: গতকাল | parso: পরশু | haan: হ্যাঁ হ্যা হাঁ | theek: ঠিক | nahi: না নয় | rehne: থাক
 | likho: লিখে লেখো লিখুন লিখো | do: দাও দিন | rupaye: টাকা টাকার | abhi: এখন | aaya: এসেছে | liya: নিলাম নিয়েছি
 | suicide: আত্মহত্যা মরতে | pata: জানি
 | somvar: সোমবার | mangalvar: মঙ্গলবার | budhvar: বুধবার | guruvar: বৃহস্পতিবার | shukravar: শুক্রবার | shanivar: শনিবার
 | ravivar: রবিবার
gu | hazaar: હજાર | sau: સો | lakh: લાખ
 | se: પાસેથી | diya: આપ્યો આપ્યા આપી આપ્યું | wapas: પાછા પાછો પરત | saman: માલ સામાન | udhaar: ઉધાર બાકી
 | nakad: રોકડ રોકડા કેશ | galle mein: ગલ્લામાં | hai: છે | khatam: ખલાસ ખતમ | ho: થવા | raha: આવી | dena: આપવાના આપવાનો
 | dega: આપશે | lena: લેવાના | kitna: કેટલા કેટલું કેટલો કેટલી | aaj: આજે | kal: કાલે કાલ | tomorrow: આવતીકાલે
 | yesterday: ગઈકાલે | parso: પરમદિવસે | haan: હા | theek: ઠીક બરાબર | nahi: ના નહીં નહિ | rehne: રહેવા | likho: લખી લખો
 | do: દો દઉં | rupaye: રૂપિયા રૂપિયાનો | abhi: હમણાં અત્યારે | aaya: આવ્યો આવ્યું | suicide: આત્મહત્યા મરવું | pata: ખબર
 | somvar: સોમવારે સોમવાર | mangalvar: મંગળવારે મંગળવાર | budhvar: બુધવારે બુધવાર | guruvar: ગુરુવારે ગુરુવાર
 | shukravar: શુક્રવારે શુક્રવાર | shanivar: શનિવારે શનિવાર | ravivar: રવિવારે રવિવાર
kn | hazaar: ಸಾವಿರ | sau: ನೂರು | lakh: ಲಕ್ಷ
 | se: ಹತ್ತಿರ | unhone diya: ಕೊಟ್ಟರು ಕೊಟ್ರು ಕೊಟ್ಟ ಕೊಟ್ಟಳು | diya: ಕೊಟ್ಟೆ | wapas: ವಾಪಸ್ ವಾಪಾಸ್ | saman: ಸಾಮಾನು ಮಾಲು
 | udhaar: ಸಾಲ ಸಾಲದಲ್ಲಿ ಬಾಕಿ ಉದ್ರಿ | nakad: ನಗದು ಕ್ಯಾಶ್ | galle mein: ಗಲ್ಲಾದಲ್ಲಿ ಗಲ್ಲೆಯಲ್ಲಿ ಪೆಟ್ಟಿಗೆಯಲ್ಲಿ | hai: ಇದೆ
 | khatam: ಖಾಲಿ | ho raha: ಆಗ್ತಾ ಆಗುತ್ತಾ | dena: ಕೊಡಬೇಕು | dega: ಕೊಡ್ತಾರೆ ಕೊಡುತ್ತಾರೆ | kitna: ಎಷ್ಟು | aaj: ಇವತ್ತು ಇಂದು
 | tomorrow: ನಾಳೆ | yesterday: ನಿನ್ನೆ | parso: ನಾಡಿದ್ದು | haan: ಹೌದು | theek: ಸರಿ | nahi: ಇಲ್ಲ ಬೇಡ | rehne: ಬಿಡಿ ಬಿಡು
 | likho: ಬರೆಯಿರಿ ಬರೆ ಬರೀರಿ | rupaye: ರೂಪಾಯಿ ರೂಪಾಯಿಯ | abhi: ಈಗ | aaya: ಬಂತು | liya: ತಗೊಂಡೆ
 | suicide: ಆತ್ಮಹತ್ಯೆ ಸಾಯಬೇಕು ಸಾಯ್ತೀನಿ | pata: ಗೊತ್ತಿಲ್ಲ
 | somvar: ಸೋಮವಾರ | mangalvar: ಮಂಗಳವಾರ | budhvar: ಬುಧವಾರ | guruvar: ಗುರುವಾರ | shukravar: ಶುಕ್ರವಾರ | shanivar: ಶನಿವಾರ
 | ravivar: ಭಾನುವಾರ
ml | hazaar: ആയിരം | sau: നൂറ് | lakh: ലക്ഷം
 | se: നിന്ന് | unhone diya: തന്നു | wapas unhone diya: തിരിച്ചുതന്നു | diya: കൊടുത്തു | wapas: തിരിച്ചു തിരികെ
 | saman: സാധനം സാധനങ്ങൾ | udhaar: കടത്തിന് കടം കുടിശ്ശിക | nakad: കാശ് ക്യാഷ് | galle mein: പെട്ടിയിൽ കള്ളിയിൽ ഗല്ലയിൽ
 | hai: ഉണ്ട് | khatam: തീർന്നു | khatam ho raha: തീരാറായി തീരാതായി | dena: കൊടുക്കണം കൊടുക്കാനുണ്ട് തരാനുണ്ട് | dega: തരും
 | kitna: എത്ര | aaj: ഇന്ന് | tomorrow: നാളെ | yesterday: ഇന്നലെ | parso: മറ്റന്നാൾ | haan: അതെ ഉവ്വ് | theek: ശരി
 | nahi: അല്ല ഇല്ല വേണ്ട | rehne: വിടൂ | likho: എഴുതിക്കോളൂ എഴുതൂ എഴുതിക്കോ | rupaye: രൂപ രൂപയുടെ | rupaye hai: രൂപയുണ്ട്
 | abhi: ഇപ്പോൾ | aaya: വന്നു | suicide: ആത്മഹത്യ മരിക്കണം ചാകണം | pata: അറിയില്ല
 | somvar: തിങ്കളാഴ്ച | mangalvar: ചൊവ്വാഴ്ച | budhvar: ബുധനാഴ്ച | guruvar: വ്യാഴാഴ്ച | shukravar: വെള്ളിയാഴ്ച
 | shanivar: ശനിയാഴ്ച | ravivar: ഞായറാഴ്ച
mr | wapas: परत | galle mein: गल्ल्यात | hai: आहे आहेत | dena: द्यायचे द्यायचं द्यायचा | udhaar: येणे | dega: देतील देईल
 | likho: लिहा लिहून लिही | rehne: राहू राहूदे | rupaye: रुपयांचा रुपयाचा रुपयांची | nakad: रोख | abhi: आत्ता
 | suicide: मरायचं मरायचे | somvar: सोमवारी | mangalvar: मंगळवारी मंगळवार | budhvar: बुधवारी | guruvar: गुरुवारी
 | shukravar: शुक्रवारी | shanivar: शनिवारी | ravivar: रविवारी
od | hazaar: ହଜାର | sau: ଶହ | lakh: ଲକ୍ଷ
 | se: ପାଖରୁ | unhone diya: ଦେଲେ ଦେଲା | wapas unhone diya: ଫେରାଇଲେ ଫେରାଇଲା | diya: ଦେଲି | wapas: ଫେରସ୍ତ
 | saman: ମାଲ ମାଲ୍ ଜିନିଷ | udhaar: ବାକିରେ ବାକି ଧାର ଉଧାର | nakad: ନଗଦ କ୍ୟାସ୍ କ୍ୟାଶ୍ | galle mein: ଗଲ୍ଲାରେ ଗଲାରେ | hai: ଅଛି
 | khatam: ସରିଗଲା ସରି | ho raha: ଆସୁଛି ଯାଉଛି | khatam ho raha: ସରିଆସୁଛି ସରିଯାଉଛି | dena: ଦେବାକୁ | dega: ଦେବେ ଦେବ
 | lena: ପାଇବାକୁ | kitna: କେତେ | aaj: ଆଜି | kal: କାଲି | tomorrow: ଆସନ୍ତାକାଲି | yesterday: ଗତକାଲି | parso: ପଅରଦିନ
 | haan: ହଁ | theek: ଠିକ୍ ହଉ | nahi: ନା ନାହିଁ ନୁହେଁ | rehne: ଛାଡ଼ ଛାଡ଼ି ଛାଡ଼ିଦିଅ | likho: ଲେଖିଦିଅ ଲେଖ ଲେଖନ୍ତୁ | do: ଦିଅ
 | rupaye: ଟଙ୍କା ଟଙ୍କାର | abhi: ଏବେ | aaya: ଆସିଲା | suicide: ଆତ୍ମହତ୍ୟା ମରିଯିବି | pata: ଜଣା
 | somvar: ସୋମବାର | mangalvar: ମଙ୍ଗଳବାର | budhvar: ବୁଧବାର | guruvar: ଗୁରୁବାର | shukravar: ଶୁକ୍ରବାର | shanivar: ଶନିବାର
 | ravivar: ରବିବାର
pa | hazaar: ਹਜ਼ਾਰ | sau: ਸੌ | lakh: ਲੱਖ
 | ko: ਨੂੰ | ne: ਨੇ | se: ਤੋਂ ਕੋਲੋਂ | ka: ਦਾ ਦੀ ਦੇ | diya: ਦਿੱਤਾ ਦਿੱਤੇ ਦਿੱਤੀ | wapas: ਵਾਪਸ ਮੋੜੇ | saman: ਸਮਾਨ ਮਾਲ
 | udhaar: ਉਧਾਰ ਬਾਕੀ | lena: ਲੈਣੇ ਲੈਣਾ | dena: ਦੇਣੇ ਦੇਣਾ ਦੇਣੀ | dega: ਦੇਵੇਗਾ ਦੇਵੇਗੀ | nakad: ਨਕਦ ਕੈਸ਼ | galle: ਗੱਲੇ ਗੱਲਾ
 | mein: ਵਿੱਚ | hai: ਹਨ ਹੈ | khatam: ਖਤਮ ਮੁੱਕ | khatam ho: ਮੁੱਕਣ | raha: ਵਾਲੀ ਵਾਲਾ ਰਹੀ ਰਿਹਾ | kitna: ਕਿੰਨੇ ਕਿੰਨਾ ਕਿੰਨੀ
 | aaj: ਅੱਜ | kal: ਕੱਲ੍ਹ ਕੱਲ | parso: ਪਰਸੋਂ | haan: ਹਾਂ ਆਹੋ | theek: ਠੀਕ | nahi: ਨਹੀਂ ਨਾ | rehne: ਰਹਿਣ | likho: ਲਿਖ ਲਿਖੋ
 | do: ਦਿਓ | rupaye: ਰੁਪਏ ਰੁਪਏ | abhi: ਹੁਣ ਹੁਣੇ | aaya: ਆਇਆ | suicide: ਖੁਦਕੁਸ਼ੀ ਮਰਨਾ | pata: ਪਤਾ
 | somvar: ਸੋਮਵਾਰ | mangalvar: ਮੰਗਲਵਾਰ | budhvar: ਬੁੱਧਵਾਰ | guruvar: ਵੀਰਵਾਰ | shukravar: ਸ਼ੁੱਕਰਵਾਰ | shanivar: ਸ਼ਨੀਵਾਰ
 | ravivar: ਐਤਵਾਰ
ta | hazaar: ஆயிரம் | sau: நூறு | lakh: லட்சம்
 | se: கிட்ட | unhone diya: கொடுத்தாங்க கொடுத்தார் கொடுத்தான் கொடுத்தாள் தந்தார் தந்தாங்க | diya: கொடுத்தேன்
 | wapas: திருப்பி | saman: பொருள் சாமான் | udhaar: கடனுக்கு கடன் கடனில் கடனா பாக்கி | nakad: காசு ரொக்கம் கேஷ்
 | galle mein: கல்லாவுல கல்லாவில் கல்லால | hai: இருக்கு | khatam: தீர்ந்துடுச்சு தீர்ந்துருச்சு
 | khatam ho: தீர்ந்துட்டு | raha: வருது இருக்குது | dena: கொடுக்கணும் தரணும் | dega: தருவார் தருவாங்க கொடுப்பார்
 | kitna: எவ்வளவு | aaj: இன்னைக்கு இன்று | tomorrow: நாளைக்கு நாளை | yesterday: நேத்து நேற்று | parso: நாளன்னைக்கு
 | haan: ஆமா ஆமாம் | theek: சரி | nahi: இல்ல இல்லை வேண்டாம் வேணாம் | rehne: விடுங்க விடு | likho: எழுதுங்க எழுது
 | rupaye: ரூபாய் ரூபாய்க்கு | abhi: இப்போ | aaya: வந்துச்சு | suicide: தற்கொலை சாகணும் செத்துடுவேன் | pata: தெரியல
 | somvar: திங்கட்கிழமை திங்கள் | mangalvar: செவ்வாய்க்கிழமை செவ்வாய் | budhvar: புதன்கிழமை புதன்
 | guruvar: வியாழக்கிழமை வியாழன் | shukravar: வெள்ளிக்கிழமை வெள்ளி | shanivar: சனிக்கிழமை சனி
 | ravivar: ஞாயிற்றுக்கிழமை ஞாயிறு
te | hazaar: వేలు వేల | sau: వందలు వందల వంద | lakh: లక్షలు లక్షల లక్ష
 | se: దగ్గర | unhone diya: ఇచ్చారు ఇచ్చింది ఇచ్చాడు | diya: ఇచ్చాను | wapas: తిరిగి వెనక్కి | saman: సరుకు సామాను
 | udhaar: అప్పుగా అప్పు బాకీ | nakad: నగదు క్యాష్ | galle mein: గల్లాలో | hai: ఉన్నాయి ఉంది | khatam: అయిపోయింది
 | khatam ho raha: అయిపోతోంది అయిపోతుంది | dena: ఇవ్వాలి | dega: ఇస్తారు ఇస్తాడు ఇస్తుంది | kitna: ఎంత | aaj: ఈరోజు
 | tomorrow: రేపు | yesterday: నిన్న | parso: ఎల్లుండి | haan: అవును | theek: సరే | nahi: కాదు వద్దు లేదు
 | rehne: వదిలేయండి | likho: రాయండి రాయి | rupaye: రూపాయలు రూపాయల | abhi: ఇప్పుడు | aaya: వచ్చింది
 | suicide: ఆత్మహత్య చావాలి చచ్చిపోతాను | pata: తెలియదు
 | somvar: సోమవారం | mangalvar: మంగళవారం | budhvar: బుధవారం | guruvar: గురువారం | shukravar: శుక్రవారం
 | shanivar: శనివారం | ravivar: ఆదివారం
"""
# Marathi and Hindi share letters, and Sampat is also a name, so only the full phrase counts.
_PHRASES = {"संपत आली": "khatam ho raha", "संपत आला": "khatam ho raha", "संपत आलं": "khatam ho raha"}

_JOINERS = re.compile("[\u200b-\u200d]")


def _same(text: str) -> str:
    """One spelling for letters that Unicode can write in two ways."""
    return _JOINERS.sub("", unicodedata.normalize("NFC", text))


def _read(table: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for language in re.split(r"\n(?=\w)", table.strip()):
        for group in language.split("|")[1:]:
            hindi, _, words = group.partition(":")
            found |= {_same(word): hindi.strip() for word in words.split()}
    return found


ENDINGS, WORDS = _read(_ENDINGS), _read(_WORDS)
_LETTERS = "\u0900-\u0963\u0966-\u0d7f"
_ENDING = re.compile(rf"(?<=[A-Za-z0-9])-([{_LETTERS}]+)")
_NUMBER = re.compile(rf"(\W*[0-9][0-9,.]*)-([{_LETTERS}\u200b-\u200d]+)(?:\s[^0-9]*)?")
_OTHER_SCRIPT = re.compile("[\u0980-\u0d7f]")
# Marathi bends a name for respect: गुप्तांचे is "of Gupta", गुप्तांना is "to Gupta". These bent words are not names.
_RESPECT = re.compile(
    rf"(?<![{_LETTERS}])(?!(?:त्य|ज्य|य|लोक|रुपय|पैस|पैश|मुल|सगळ्य|सर्व|ग्राहक)ां)"
    rf"([{_LETTERS}]+ा)ं(चे|चा|ची|च्या|ना|नी|कडून)(?![{_LETTERS}])")
_WORD = re.compile(rf"[{_LETTERS}]+")


def as_hindi(text: str) -> str:
    """Known shop words become Hindi ones in Roman letters. Everything else stays."""
    text = _same(text)
    for words, hindi in _PHRASES.items():
        text = text.replace(words, hindi)
    text = _ENDING.sub(lambda m: f" {ENDINGS.get(m[1], m[1])}", text)
    text = _RESPECT.sub(lambda m: m[0] if m[0] in WORDS else f"{m[1]} {ENDINGS[m[2]]}", text)
    return _WORD.sub(lambda m: WORDS.get(m[0], m[0]), text)


def only_digits(text: str) -> bool:
    """Our number words are Hindi and Marathi. In another script we read an amount only from its digits."""
    return _OTHER_SCRIPT.search(text) is not None


def number_alone(text: str) -> str:
    """"₹500-નો માલ" is "₹500": an ending closes the number. "₹5-હજાર" is left as it is, as is a second number."""
    found = _NUMBER.fullmatch(text.strip())
    return found[1] if found and _same(found[2]) in ENDINGS else text


def without_ending(name: str) -> str:
    """Ramesh-কে is Ramesh. The name itself is never changed."""
    return _RESPECT.sub(r"\1", _ENDING.sub("", name.strip()))
