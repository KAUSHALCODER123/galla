// Words on the screen: Hinglish, Hindi and English here, nine more languages in lang/<code>.json.
// Sentences about money come from the server (galla/say.py), never from here.
import type { Lang } from "./api";
import bn from "./lang/bn.json";
import gu from "./lang/gu.json";
import kn from "./lang/kn.json";
import ml from "./lang/ml.json";
import mr from "./lang/mr.json";
import od from "./lang/od.json";
import pa from "./lang/pa.json";
import ta from "./lang/ta.json";
import te from "./lang/te.json";

const WORDS = {
  khata: ["Khata", "खाता", "Khata"],
  stock: ["Maal", "माल", "Stock"],
  settings: ["Settings", "सेटिंग", "Settings"],
  language: ["Bhasha", "भाषा", "Language"],

  pitch: ["Kal kitna paisa chahiye, aaj raat pata karein.", "कल कितना पैसा चाहिए, आज रात पता करें।", "Know tonight how much money you need tomorrow."],
  try_demo: ["Chalti dukaan dekhein", "चलती दुकान देखें", "See a running shop"],
  demo_note: ["Banaye hue naam aur paisa. Aapki awaaz aur bill Sarvam AI padhta hai.", "बनाए हुए नाम और पैसा। आपकी आवाज़ और बिल Sarvam AI पढ़ता है।", "Made-up names and money. Sarvam AI reads your voice and bills."],
  start_empty: ["Apni dukaan shuru karein", "अपनी दुकान शुरू करें", "Start my own shop"],
  empty_note: ["Khaali khata, bina phone number ke. Sirf isi phone par khulega.", "ख़ाली खाता, बिना फ़ोन नंबर के। सिर्फ़ इसी फ़ोन पर खुलेगा।", "An empty khata, no phone number. It opens only on this phone."],
  own_shop: ["Phone number aur PIN se banayein", "फ़ोन नंबर और पिन से बनाएँ", "Set up with a phone number and PIN"],
  have_shop: ["Pehle se dukaan hai", "पहले से दुकान है", "I already have a shop"],
  report: ["Galla kitna sahi sunta hai?", "गल्ला कितना सही सुनता है?", "How often is Galla right?"],
  back: ["Wapas", "वापस", "Back"],
  shop_name: ["Dukaan ka naam", "दुकान का नाम", "Shop name"],
  your_name: ["Aapka naam", "आपका नाम", "Your name"],
  phone: ["Phone number", "फ़ोन नंबर", "Phone number"],
  phone_help: ["10 number, bina +91", "10 अंक, बिना +91", "10 digits, without +91"],
  pin: ["PIN", "पिन", "PIN"],
  pin_help: ["4 se 6 number. Isse aap wapas aayenge.", "4 से 6 अंक। इससे आप वापस आएँगे।", "4 to 6 digits. You sign in with this."],
  data_ok: ["Galla mera khata sambhal kar rakhe. Main ise kabhi bhi mita sakta hoon.", "गल्ला मेरा खाता सँभाल कर रखे। मैं इसे कभी भी मिटा सकता हूँ।", "Galla may keep my khata. I can delete it at any time."],
  voice_ok: ["Meri awaaz Sarvam AI ko bheji ja sakti hai, shabd likhne ke liye. Recording tabhi rakhi jaati hai jab aap Settings mein kahen.", "मेरी आवाज़ शब्द लिखने के लिए Sarvam AI को भेजी जा सकती है। रिकॉर्डिंग तभी रखी जाती है जब आप सेटिंग में कहें।", "My voice may be sent to Sarvam AI to turn it into words. Recordings are kept only if you turn that on in Settings."],
  optional: ["Zaroori nahi", "ज़रूरी नहीं", "Optional"],
  setup_names: ["Kisse paisa lena hai?", "किससे पैसा लेना है?", "Who owes you money?"],
  setup_names_help: ["Sab naam ek saath boliye: Ramesh 2500, Sunita 2000.", "सब नाम एक साथ बोलिए: रमेश 2500, सुनीता 2000।", "Say all the names in one go: Ramesh 2500, Sunita 2000."],
  setup_all: ["Haan, sab likho", "हाँ, सब लिखो", "Yes, write them all"],
  setup_calls: ["Shaam ko Galla aapko bulaye?", "शाम को गल्ला आपको बुलाए?", "Should Galla call you in the evening?"],
  setup_calls_help: ["Do minute mein din ka hisaab aur kal ka plan. Chhutti ke din hata dein.", "दो मिनट में दिन का हिसाब और कल का प्लान। छुट्टी के दिन हटा दें।", "Two minutes for the day's accounts and tomorrow's plan. Turn off your days off."],
  setup_skip: ["Abhi nahi", "अभी नहीं", "Not now"],
  setup_next: ["Aage", "आगे", "Next"],
  howto: ["Galla kaise chalta hai", "गल्ला कैसे चलता है", "How Galla works"],
  start: ["Shuru karein", "शुरू करें", "Start"],
  sign_in: ["Andar jaayein", "अंदर जाएँ", "Sign in"],

  day: ["Aaj ka poora hisaab", "आज का पूरा हिसाब", "The whole day at once"],
  day_help: ["Dukaan band karte waqt sab ek saath bol dein. 5 minute tak.", "दुकान बंद करते वक़्त सब एक साथ बोल दें। 5 मिनट तक।", "Say everything in one go when you close the shop. Up to 5 minutes."],
  day_working: ["Poora hisaab likh raha hoon", "पूरा हिसाब लिख रहा हूँ", "Writing down the day"],
  parchi: ["Parchi", "पर्ची", "Receipt"],
  slip_before: ["Pehle ka baaki", "पहले का बाकी", "Earlier balance"],
  slip_credit: ["Udhaar", "उधार", "On credit"],
  slip_paid: ["Jama", "जमा", "Paid"],
  slip_left: ["Kul baaki", "कुल बाकी", "Balance to pay"],

  money: ["Paisa kahan gaya", "पैसा कहाँ गया", "Where the money went"],
  money_help: ["Pichle 7 din ka paisa. Yeh munafa nahi hai.", "पिछले 7 दिन का पैसा। यह मुनाफ़ा नहीं है।", "Money over the last 7 days. This is not profit."],
  money_in: ["Aaya", "आया", "Came in"],
  money_out: ["Gaya", "गया", "Went out"],
  money_more: ["Dukaan mein badha", "दुकान में बढ़ा", "More in the shop"],
  money_less: ["Dukaan mein kam hua", "दुकान में कम हुआ", "Less in the shop"],
  money_udhaar: ["Naya udhaar diya", "नया उधार दिया", "New credit given"],
  tip: ["Aaj ki salaah", "आज की सलाह", "Today's tip"],
  tip_away: ["Kaam ki nahi", "काम की नहीं", "Not useful"],

  need: ["Kal dena hai", "कल देना है", "To pay tomorrow"],
  set_aside: ["Alag rakhna hai", "अलग रखना है", "To set aside"],
  have: ["Abhi haath mein", "अभी हाथ में", "In hand now"],
  will_get: ["Kal milna hai", "कल मिलना है", "Promised for tomorrow"],
  not_counted: ["Gina nahi", "गिना नहीं", "Not counted"],
  short: ["Kal kam padega", "कल कम पड़ेगा", "Short tomorrow"],
  enough: ["Kal ke liye paisa hai", "कल के लिए पैसा है", "Enough for tomorrow"],
  count_title: ["Galle mein kitna cash hai?", "गल्ले में कितना कैश है?", "How much cash is in the box?"],
  count_go: ["Dekhein", "देखें", "Check"],
  no_bank: ["Bank ka paisa isme nahi hai.", "बैंक का पैसा इसमें नहीं है।", "Bank money is not included."],
  do_now: ["Kal ka kaam", "कल का काम", "Tomorrow's work"],
  no_tasks: ["Kal ke liye koi kaam nahi.", "कल के लिए कोई काम नहीं।", "Nothing to do for tomorrow."],
  ask_from: ["se maangein", "से माँगें", "ask for"],
  pay_to: ["ko dena hai", "को देना है", "pay"],
  asked: ["Pooch liya", "पूछ लिया", "Asked"],
  order_it: ["mangwana hai", "मँगवाना है", "to order"],
  hide: ["Paisa chhupayein", "पैसा छुपाएँ", "Hide amounts"],
  unhide: ["Paisa dikhayein", "पैसा दिखाएँ", "Show amounts"],
  talk_to_galla: ["Galla se baat", "गल्ला से बात", "Talk to Galla"],
  plan_open: ["Poora plan dekhein", "पूरा प्लान देखें", "See the full plan"],
  plan_close: ["Band karein", "बंद करें", "Close"],
  cards_left: ["Dekhne ke liye card", "देखने के लिए कार्ड", "Cards to check"],

  bill: ["Bill ki photo", "बिल की फ़ोटो", "Bill photo"],
  message: ["Message ya email chipkayein", "मैसेज या ईमेल चिपकाएँ", "Paste a message or email"],
  message_go: ["Galla ko bhejo", "गल्ला को भेजो", "Send to Galla"],
  message_privacy: ["Message padhne ke liye Sarvam AI ko jaata hai, bina link aur poore account number ke. OTP wala message kahin nahi jaata.", "मैसेज पढ़ने के लिए Sarvam AI को जाता है, बिना लिंक और पूरे खाता नंबर के। OTP वाला मैसेज कहीं नहीं जाता।", "The message goes to Sarvam AI to be read, without links or full account numbers. A message with an OTP is sent nowhere."],
  inbox: ["Sample inbox se dekhein", "सैंपल इनबॉक्स से देखें", "Try the example inbox"],
  bill_help: ["Bill, loan ka kaagaz ya EMI. Galla padh kar card banayega.", "बिल, लोन का काग़ज़ या EMI। गल्ला पढ़कर कार्ड बनाएगा।", "A bill, loan paper or EMI. Galla reads it and makes a card."],
  bill_camera: ["Photo kheenchein", "फ़ोटो खींचें", "Take a photo"],
  bill_file: ["Phone se chunein", "फ़ोन से चुनें", "Choose from phone"],
  bill_reading: ["Bill padh raha hoon. 10 second lag sakte hain.", "बिल पढ़ रहा हूँ। 10 सेकंड लग सकते हैं।", "Reading the bill. This can take 10 seconds."],
  bill_pdf: ["PDF mil gaya", "PDF मिल गया", "Got the PDF"],
  bill_goods: ["Bill ka maal", "बिल का माल", "Goods on the bill"],
  bill_privacy: ["Bill padhne ke liye Sarvam AI ko jaata hai, jo use 45 din tak rakh sakta hai. Galla file nahi rakhta.", "बिल पढ़ने के लिए Sarvam AI को जाता है, जो उसे 45 दिन तक रख सकता है। गल्ला फ़ाइल नहीं रखता।", "The bill goes to Sarvam AI to be read, which may keep it for 45 days. Galla doesn't keep the file."],

  talk: ["Bolein", "बोलें", "Talk"],
  stop: ["Ho gaya", "हो गया", "Done"],
  listening: ["Sun raha hoon", "सुन रहा हूँ", "Listening"],
  thinking: ["Samajh raha hoon", "समझ रहा हूँ", "Working it out"],
  type_here: ["Ya yahan likhein", "या यहाँ लिखें", "Or type here"],
  reply_here: ["Haan ya nahi", "हाँ या नहीं", "Yes or no"],
  send: ["Bhejein", "भेजें", "Send"],
  example: ["Jaise: Ramesh ko 500 ka saman udhaar diya", "जैसे: रमेश को 500 का सामान उधार दिया", "For example: Ramesh ko 500 ka saman udhaar diya"],
  mock_voice: ["Test mode: mic asli awaaz nahi samajhta, ek namoona vaakya bhejta hai.", "टेस्ट मोड: माइक असली आवाज़ नहीं समझता, एक नमूना वाक्य भेजता है।", "Test mode: the mic sends a sample sentence, not your words."],
  you_said: ["Aapne kaha", "आपने कहा", "You said"],
  yes: ["Haan, likho", "हाँ, लिखो", "Yes, write it"],
  no: ["Nahi, rehne do", "नहीं, रहने दो", "No, leave it"],
  cash: ["Nakad", "नकद", "Cash"],
  bank: ["Bank ya UPI", "बैंक या UPI", "Bank or UPI"],
  hear: ["Suniye", "सुनिए", "Listen"],
  not_got: ["Samajh nahi aaya. Phir se boliye.", "समझ नहीं आया। फिर से बोलिए।", "I didn't get that. Please say it again."],
  waiting: ["Network aane par bhejenge", "नेटवर्क आने पर भेजेंगे", "Will send when the network is back"],
  waiting_voice: ["Awaaz ka note", "आवाज़ का नोट", "Voice note"],

  they_owe: ["Lena hai", "लेना है", "They owe you"],
  you_owe: ["Dena hai", "देना है", "You owe"],
  level: ["Hisaab barabar", "हिसाब बराबर", "Settled"],
  find: ["Naam dhoondein", "नाम ढूँढें", "Find a name"],
  no_people: ["Khate mein abhi koi nahi. Bol kar pehla udhaar likhein.", "खाते में अभी कोई नहीं। बोलकर पहला उधार लिखें।", "Nobody here yet. Say your first udhaar to begin."],
  no_match: ["Is naam se koi nahi mila.", "इस नाम से कोई नहीं मिला।", "Nobody by that name."],
  dues: ["Tay taareekh", "तय तारीख़", "Agreed dates"],
  no_day: ["Taareekh tay nahi", "तारीख़ तय नहीं", "No date set"],
  due_done: ["Ho gaya", "हो गया", "Done"],
  history: ["Ab tak ka hisaab", "अब तक का हिसाब", "Everything so far"],
  no_history: ["Abhi kuch likha nahi hai.", "अभी कुछ लिखा नहीं है।", "Nothing written yet."],
  undo: ["Ulta karein", "उलटा करें", "Undo"],
  undo_sure: ["Pakka? Ek ulti entry judegi.", "पक्का? एक उलटी एंट्री जुड़ेगी।", "Sure? This adds a reversing entry."],
  undo_yes: ["Haan, ulta karein", "हाँ, उलटा करें", "Yes, undo it"],
  fix: ["Theek karein", "ठीक करें", "Fix"],
  fix_amount: ["Sahi rakam", "सही रकम", "Right amount"],
  fix_name: ["Sahi naam", "सही नाम", "Right name"],
  fix_see: ["Card dekhein", "कार्ड देखें", "See the card"],
  undone: ["Ulta kiya gaya", "उलटा किया गया", "Undone"],
  is_undo: ["Galti sudhaari", "ग़लती सुधारी", "Correction"],
  detail: ["Pehchaan, jaise Gali 4", "पहचान, जैसे गली 4", "How to tell them apart, such as Gali 4"],
  dont_remind: ["Inse maangne ki yaad na dilayein", "इनसे माँगने की याद न दिलाएँ", "Don't suggest asking them"],
  save: ["Save karein", "सेव करें", "Save"],
  saved: ["Save ho gaya", "सेव हो गया", "Saved"],

  to_order: ["Mangwana hai", "मँगवाना है", "To order"],
  no_orders: ["List khaali hai. Boliye: cheeni khatam ho rahi hai.", "लिस्ट ख़ाली है। बोलिए: चीनी ख़त्म हो रही है।", "Nothing to order. Say: cheeni khatam ho rahi hai."],
  ordered: ["Mangwa liya", "मँगवा लिया", "Ordered"],
  remove: ["Hatayein", "हटाएँ", "Remove"],
  order_share: ["WhatsApp par bhejein", "WhatsApp पर भेजें", "Send on WhatsApp"],
  fast: ["Jaldi khatam hota hai", "जल्दी ख़त्म होता है", "Runs out fast"],
  stuck: ["Pada hua hai", "पड़ा हुआ है", "Not selling"],
  wanted: ["Log maang rahe hain", "लोग माँग रहे हैं", "People ask for"],
  no_insight: ["Abhi pata nahi. Do hafte ka hisaab chahiye.", "अभी पता नहीं। दो हफ़्ते का हिसाब चाहिए।", "Not known yet. It needs two weeks of notes."],

  call_title: ["Shaam ka hisaab", "शाम का हिसाब", "Evening check"],
  live_opening: ["Call jud rahi hai...", "कॉल जुड़ रही है...", "Connecting the call..."],
  live_on: ["Main sun raha hoon. Boliye.", "मैं सुन रहा हूँ। बोलिए।", "I'm listening. Just speak."],
  live_off: ["Khud likh kar jawab doon", "खुद लिखकर जवाब दूँ", "Answer by typing"],
  close: ["Band karein", "बंद करें", "Close"],
  haan: ["Haan", "हाँ", "Yes"],
  nahi: ["Nahi", "नहीं", "No"],
  see_plan: ["Kal ka plan dekhein", "कल का प्लान देखें", "See tomorrow's plan"],

  call_time: ["Shaam ka hisaab kis time", "शाम का हिसाब किस समय", "Evening check time"],
  daily: ["Roz call karo", "रोज़ कॉल करो", "Call me daily"],
  daily_help: ["Yeh phone call nahi hai. Galla app ke andar bajega, jab app khula ho.", "यह फ़ोन कॉल नहीं है। गल्ला ऐप के अंदर बजेगा, जब ऐप खुला हो।", "This is not a phone call. Galla rings inside the app, while the app is open."],
  daily_next: ["Agli call", "अगली कॉल", "Next call"],
  daily_days: ["Kin dinon", "किन दिनों", "On which days"],
  daily_start: ["Roz call shuru karein", "रोज़ कॉल शुरू करें", "Start the daily call"],
  daily_pause: ["Abhi rok dein", "अभी रोक दें", "Pause"],
  daily_paused: ["Call abhi ruki hui hai.", "कॉल अभी रुकी हुई है।", "The daily call is paused."],
  daily_stop: ["Band karein", "बंद करें", "Stop"],
  daily_past: ["Pichli calls", "पिछली कॉल", "Past calls"],
  daily_none: ["Abhi koi call nahi hui.", "अभी कोई कॉल नहीं हुई।", "No calls yet."],
  daily_missed: ["Uthayi nahi gayi.", "उठाई नहीं गई।", "Not picked up."],
  daily_nothing: ["Is call mein kuch nahi likha gaya.", "इस कॉल में कुछ नहीं लिखा गया।", "Nothing was written in this call."],
  ring_title: ["Shaam ke hisaab ki call", "शाम के हिसाब की कॉल", "Your evening check is calling"],
  ring_help: ["App ke andar ki call hai, phone call nahi.", "ऐप के अंदर की कॉल है, फ़ोन कॉल नहीं।", "This call is inside the app, not a phone call."],
  ring_yes: ["Baat karein", "बात करें", "Pick up"],
  ring_no: ["Abhi nahi", "अभी नहीं", "Not now"],
  keep_voice: ["Meri awaaz sambhal kar rakho", "मेरी आवाज़ सँभालकर रखो", "Keep my recordings"],
  keep_voice_help: ["Khata mein apni baat phir se sun sakte hain. Sirf aapki dukaan sun sakti hai. 30 din mein apne aap mit jaati hai. Band karte hi sab mit jaati hai.", "खाते में अपनी बात फिर से सुन सकते हैं। सिर्फ़ आपकी दुकान सुन सकती है। 30 दिन में अपने आप मिट जाती है। बंद करते ही सब मिट जाती है।", "Hear what you said again, in the khata. Only your shop can play them. Each one is deleted after 30 days. Turning this off deletes them all."],
  own_voice: ["Meri awaaz suno", "मेरी आवाज़ सुनो", "Play my voice"],
  own_voice_delete: ["Awaaz mitao", "आवाज़ मिटाओ", "Delete recording"],
  keep_aside: ["Har din alag rakhna hai", "हर दिन अलग रखना है", "Keep aside each day"],
  keep_help: ["Ghar kharch ya bachat. Kal ke plan mein juda rahega.", "घर ख़र्च या बचत। कल के प्लान में जुड़ा रहेगा।", "For home or savings. Added to tomorrow's plan."],
  export: ["Khata download karein", "खाता डाउनलोड करें", "Download my khata"],
  sign_out: ["Bahar jaayein", "बाहर जाएँ", "Sign out"],
  erase: ["Dukaan aur khata mitayein", "दुकान और खाता मिटाएँ", "Delete my shop and khata"],
  erase_sure: ["Sab kuch hamesha ke liye mit jaayega. Pehle khata download kar lein.", "सब कुछ हमेशा के लिए मिट जाएगा। पहले खाता डाउनलोड कर लें।", "Everything is deleted for good. Download your khata first."],
  erase_yes: ["Haan, sab mitayein", "हाँ, सब मिटाएँ", "Yes, delete everything"],
  cancel: ["Rehne dein", "रहने दें", "Cancel"],

  retry: ["Phir se", "फिर से", "Try again"],
  err_offline: ["Network nahi hai. Aapka khata surakshit hai.", "नेटवर्क नहीं है। आपका खाता सुरक्षित है।", "No network. Your khata is safe."],
  err_error: ["Kuch gadbad hui. Phir se koshish karein.", "कुछ गड़बड़ हुई। फिर से कोशिश करें।", "Something went wrong. Please try again."],
  err_wrong_pin: ["Number ya PIN galat hai.", "नंबर या पिन ग़लत है।", "Wrong number or PIN."],
  err_locked: ["Bahut baar galat PIN. 15 minute baad koshish karein.", "बहुत बार ग़लत पिन। 15 मिनट बाद कोशिश करें।", "Too many wrong PINs. Try again in 15 minutes."],
  err_too_many: ["Thoda ruk kar phir koshish karein.", "थोड़ा रुककर फिर कोशिश करें।", "Please wait a moment and try again."],
  err_phone_taken: ["Is number se dukaan pehle se hai.", "इस नंबर से दुकान पहले से है।", "This number already has a shop."],
  err_changed_elsewhere: ["Yeh card kahin aur badla gaya. Phir se dekh lein.", "यह कार्ड कहीं और बदला गया। फिर से देख लें।", "This card was changed elsewhere. Please check it again."],
  err_already_closed: ["Yeh pehle hi ho chuka hai.", "यह पहले ही हो चुका है।", "This is already done."],
  err_only_undo: ["Ise badla nahi ja sakta, sirf ulta kiya ja sakta hai.", "इसे बदला नहीं जा सकता, सिर्फ़ उलटा किया जा सकता है।", "This one can only be undone, not changed."],
  err_nothing_changed: ["Kuch badla nahi.", "कुछ बदला नहीं।", "Nothing changed."],
  err_voice_down: ["Awaaz abhi nahi chal rahi. Likh kar bhejein.", "आवाज़ अभी नहीं चल रही। लिखकर भेजें।", "Voice isn't working right now. Please type instead."],
  err_bill_down: ["Bill abhi nahi padha ja raha. Thodi der mein phir koshish karein, ya bol kar likhein.", "बिल अभी नहीं पढ़ा जा रहा। थोड़ी देर में फिर कोशिश करें, या बोलकर लिखें।", "Bills can't be read right now. Try again soon, or say it instead."],
  err_bad_bill: ["Yeh file nahi khuli. Photo ya PDF bhejein.", "यह फ़ाइल नहीं खुली। फ़ोटो या PDF भेजें।", "This file didn't open. Send a photo or PDF."],
  err_bill_too_long: ["File bahut badi hai. 5 page tak ka bill bhejein.", "फ़ाइल बहुत बड़ी है। 5 पेज तक का बिल भेजें।", "The file is too big. Send a bill of up to 5 pages."],
  err_bill_locked: ["PDF par password laga hai. Bina password wali file ya photo bhejein.", "PDF पर पासवर्ड लगा है। बिना पासवर्ड वाली फ़ाइल या फ़ोटो भेजें।", "The PDF has a password. Send one without a password, or a photo."],
  err_no_voice_consent: ["Awaaz ki ijaazat nahi di hai. Likh kar bhejein.", "आवाज़ की इजाज़त नहीं दी है। लिखकर भेजें।", "You haven't allowed voice. Please type instead."],
  err_no_mic: ["Mic nahi mila. Phone settings mein ijaazat dein, ya likh kar bhejein.", "माइक नहीं मिला। फ़ोन सेटिंग में इजाज़त दें, या लिखकर भेजें।", "No mic. Allow it in your phone settings, or type instead."],
  err_not_found: ["Yeh nahi mila.", "यह नहीं मिला।", "Not found."],
} satisfies Record<string, [string, string, string]>;

export type Word = keyof typeof WORDS;
export type Say = (word: Word) => string;
const COLUMN = { "hi-Latn": 0, hi: 1, en: 2 } as const;
const FILES: Record<Exclude<Lang, keyof typeof COLUMN>, Record<Word, string>> = { bn, gu, kn, ml, mr, od, pa, ta, te };
export const LANGUAGES: [Lang, string][] = [
  ["hi-Latn", "Hinglish"], ["hi", "हिन्दी"], ["en", "English"], ["bn", "বাংলা"], ["gu", "ગુજરાતી"], ["kn", "ಕನ್ನಡ"],
  ["ml", "മലയാളം"], ["mr", "मराठी"], ["od", "ଓଡ଼ିଆ"], ["pa", "ਪੰਜਾਬੀ"], ["ta", "தமிழ்"], ["te", "తెలుగు"],
];
/** The code phones and browsers know. Sarvam says "od" for Odia, the web says "or". */
export const webCode = (lang: Lang): string => (lang === "od" ? "or" : lang);

export const speak = (lang: Lang): Say => (word) => (lang in COLUMN ? WORDS[word][COLUMN[lang as keyof typeof COLUMN]] : FILES[lang as keyof typeof FILES][word]);
export const problem = (say: Say, code: string): string =>
  say((`err_${code}` in WORDS ? `err_${code}` : "err_error") as Word);

const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
const clockFace = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit", hour12: true });
/** "9:00 pm" in India, wherever the phone thinks it is. */
export const clock = (at: string): string => clockFace.format(new Date(at));

/** Paise to "₹4,000". Amounts arrive as whole paise and are only formatted here. */
export const rupees = (paise: number): string => `₹${inr.format(paise / 100)}`;
