"""Every sentence Galla says. One place, so tone and safety rules are easy to check.

Each row is (Hinglish, Hindi, English). Hinglish is shown in Roman letters and spoken from the Hindi row.
The other nine languages are in lang/<code>.json, one file each, with the same keys and blanks.
Never accuse anyone, never say "defaulter", never call money movement profit.
"""
import json
from datetime import date
from enum import StrEnum
from functools import cache
from pathlib import Path

from pydantic import BaseModel

from .core.amounts import in_digits, in_words
from .core.phrase import Phrase, Rupees, Value


class Lang(StrEnum):
    HINGLISH = "hi-Latn"
    HINDI = "hi"
    ENGLISH = "en"
    BENGALI = "bn"
    GUJARATI = "gu"
    KANNADA = "kn"
    MALAYALAM = "ml"
    MARATHI = "mr"
    ODIA = "od"
    PUNJABI = "pa"
    TAMIL = "ta"
    TELUGU = "te"

    @property
    def spoken_code(self) -> str:
        """What Sarvam calls the language, such as ta-IN."""
        return f"{self.value.split('-')[0]}-IN"

    @property
    def spoken_name(self) -> str:
        """What Sarvam's voice agent calls the language."""
        return "Hindi" if self is Lang.HINGLISH else self.name.capitalize()


class Spoken(BaseModel):
    """What to show, and what to send to the voice."""

    text: str
    speech: str


_COLUMN = {Lang.HINGLISH: 0, Lang.HINDI: 1, Lang.ENGLISH: 2}

MESSAGES: dict[str, tuple[str, str, str]] = {
    # Plain values
    "just_amount": ("{amount}", "{amount}", "{amount}"),
    "just_date": ("{day}", "{day}", "{day}"),
    "yes": ("Haan", "हाँ", "Yes"),
    "no": ("Nahi", "नहीं", "No"),
    "name_detail": ("{name}, {detail}", "{name}, {detail}", "{name}, {detail}"),
    "name_balance": ("{name}, {amount} ka hisaab", "{name}, {amount} का हिसाब", "{name}, {amount} in khata"),
    # Questions
    "ask_amount": ("Kitna paisa? Amount phir se boliye.", "कितना पैसा? रकम फिर से बोलिए।", "How much? Please say the amount again."),
    "ask_cash": ("Galle mein kitna cash hai?", "गल्ले में कितना कैश है?", "How much cash is in the box?"),
    "ask_name": ("Kiska naam likhoon?", "किसका नाम लिखूँ?", "Whose name should I write?"),
    "ask_which": ("Kaun se {name}?", "कौन से {name}?", "Which {name}?"),
    "ask_new": ("Naya naam hai: {name}. Jodoon?", "नया नाम है: {name}। जोड़ूँ?", "{name} is a new name. Add them?"),
    "ask_new_or_close": ("{name} naya naam hai, ya inmein se koi?", "{name} नया नाम है, या इनमें से कोई?", "Is {name} new, or one of these?"),
    "add_new": ("Naya: {name}", "नया: {name}", "New: {name}"),
    "ask_what_happened": ("Yeh kya tha?", "यह क्या था?", "What was this for?"),
    "ask_goods_or_cash": ("Saman ya nakad?", "सामान या नकद?", "Goods or cash?"),
    "ask_side": ("Kisko kisse lena hai?", "किसको किससे लेना है?", "Who owes whom?"),
    "side_they_owe": ("Mujhe unse lena hai", "मुझे उनसे लेना है", "They owe me"),
    "side_shop_owes": ("Mujhe unko dena hai", "मुझे उनको देना है", "I owe them"),
    "ask_transfer": ("Paisa kahan gaya?", "पैसा कहाँ गया?", "Where did the money go?"),
    "side_to_bank": ("Galle se bank", "गल्ले से बैंक", "Cash box to bank"),
    "side_to_cash": ("Bank se galla", "बैंक से गल्ला", "Bank to cash box"),
    "ask_when_happened": ("Yeh kab hua?", "यह कब हुआ?", "When did this happen?"),
    "ask_which_day": ("Kaun sa din?", "कौन सा दिन?", "Which day?"),
    "ask_reminder_day": ("\"{words}\" likh liya. Kis din yaad dilaoon?", "\"{words}\" लिख लिया। किस दिन याद दिलाऊँ?", "Noted \"{words}\". Which day should I remind you?"),
    "ask_due_day": ("Kis din?", "किस दिन?", "Which day?"),
    "no_day": ("Abhi pata nahi", "अभी पता नहीं", "Not sure yet"),
    "ask_first_part": ("Pehli kist kis din hai?", "पहली किस्त किस दिन है?", "Which day is the first instalment?"),
    "ask_times": ("Kitni kist baaki hain?", "कितनी किस्त बाकी हैं?", "How many instalments are left?"),
    "only_next_part": ("Pata nahi, sirf agli likho", "पता नहीं, सिर्फ़ अगली लिखो", "Not sure, write only the next one"),
    "ask_in_count": ("Yeh galle ke {amount} mein shaamil hai?", "यह गल्ले के {amount} में शामिल है?", "Is this already in the {amount} you counted?"),
    "in_count_yes": ("Haan, shaamil hai", "हाँ, शामिल है", "Yes, already in it"),
    "in_count_no": ("Nahi, alag hai", "नहीं, अलग है", "No, it is extra"),
    "ask_write_off": ("{name} ka poora {amount} chhod doon? Yeh paisa phir nahi maangenge.", "{name} का पूरा {amount} छोड़ दूँ? यह पैसा फिर नहीं माँगेंगे।", "Let go of all {amount} from {name}? We won't ask for it again."),
    "nothing_owed": ("{name} ka kuch baaki nahi hai.", "{name} का कुछ बाकी नहीं है।", "{name} owes nothing."),
    "ask_add_to_khata": ("Khate mein {name} ka {known} hi hai. Baaki {missing} purana hisaab maan kar jodoon?", "खाते में {name} का {known} ही है। बाकी {missing} पुराना हिसाब मान कर जोड़ूँ?", "The khata shows only {known} for {name}. Add the other {missing} as an old balance?"),
    "add_to_khata_yes": ("Haan, jodo", "हाँ, जोड़ो", "Yes, add it"),
    "add_to_khata_no": ("Sirf yaad dilana", "सिर्फ याद दिलाना", "Only remind me"),
    "ask_bill_amount": ("Bill par do amount dikh rahe hain. Sahi kaun sa hai?", "बिल पर दो रकम दिख रही हैं। सही कौन सी है?", "The bill shows two amounts. Which is right?"),
    "ask_amount_right": ("Amount saaf nahi dikha. Yeh sahi hai?", "रकम साफ़ नहीं दिखी। यह सही है?", "The amount wasn't clear. Is this right?"),
    "ask_bill_paid": ("Is bill ka paisa de diya?", "इस बिल का पैसा दे दिया?", "Is this bill already paid?"),
    "ask_pay_by": ("Bill par last date nahi mili. Kab tak dena hai?", "बिल पर आख़िरी तारीख़ नहीं मिली। कब तक देना है?", "I found no last date on the bill. When must it be paid?"),
    "ask_pay_by_maybe": ("Last date saaf nahi dikhi. Yeh sahi hai?", "आख़िरी तारीख़ साफ़ नहीं दिखी। यह सही है?", "The last date wasn't clear. Is this right?"),
    # Choices of what happened
    "choose_purchase_credit": ("Nahi, dena baaki hai", "नहीं, देना बाकी है", "No, still to pay"),
    "choose_purchase_cash": ("Haan, paisa de diya", "हाँ, पैसा दे दिया", "Yes, it is paid"),
    "choose_payment_received": ("Unhone paisa chukaya ya advance diya", "उन्होंने पैसा चुकाया या एडवांस दिया", "They paid me back, or paid in advance"),
    "choose_loan_taken": ("Maine unse udhaar liya", "मैंने उनसे उधार लिया", "I borrowed from them"),
    "choose_credit_sale": ("Udhaar par saman", "उधार पर सामान", "Goods on credit"),
    "choose_cash_lent": ("Nakad udhaar diya", "नकद उधार दिया", "Lent them cash"),
    "choose_supplier_paid": ("Maal ka paisa diya", "माल का पैसा दिया", "Paid for stock"),
    "choose_loan_repaid": ("Apna udhaar chukaya", "अपना उधार चुकाया", "Paid back my loan"),
    "choose_expense": ("Dukaan ka kharcha", "दुकान का खर्चा", "Shop expense"),
    # What a card says happened
    "did_credit_sale": ("{name} ko udhaar saman", "{name} को उधार सामान", "Goods on credit to {name}"),
    "did_cash_lent": ("{name} ko nakad udhaar", "{name} को नकद उधार", "Cash lent to {name}"),
    "did_payment_received": ("{name} se paisa mila", "{name} से पैसा मिला", "Money from {name}"),
    "did_daily_sales": ("Aaj ki cash aur UPI bikri", "आज की कैश और UPI बिक्री", "Today's cash and UPI sales"),
    "did_loan_taken": ("{name} se udhaar liya", "{name} से उधार लिया", "Borrowed from {name}"),
    "did_loan_repaid": ("{name} ka udhaar chukaya", "{name} का उधार चुकाया", "Paid back {name}"),
    "did_interest_paid": ("Byaaj diya", "ब्याज दिया", "Interest paid"),
    "did_purchase_credit": ("{name} se udhaar maal", "{name} से उधार माल", "Stock on credit from {name}"),
    "did_purchase_cash": ("Nakad maal kharida", "नकद माल खरीदा", "Stock bought and paid for"),
    "did_supplier_paid": ("{name} ko maal ka paisa diya", "{name} को माल का पैसा दिया", "Paid {name} for stock"),
    "did_expense": ("Dukaan ka kharcha", "दुकान का खर्चा", "Shop expense"),
    "did_owner_took": ("Ghar ke liye liya", "घर के लिए लिया", "Taken for home"),
    "did_owner_added": ("Apne paas se daala", "अपने पास से डाला", "Your own money added"),
    "did_customer_return": ("{name} ne saman lautaya", "{name} ने सामान लौटाया", "{name} returned goods"),
    "did_supplier_return": ("{name} ko maal wapas", "{name} को माल वापस", "Stock returned to {name}"),
    "did_discount_given": ("{name} ko chhoot di", "{name} को छूट दी", "Amount let go for {name}"),
    "did_discount_received": ("{name} ne chhoot di", "{name} ने छूट दी", "{name} let an amount go"),
    "did_write_off": ("{name} ka paisa chhoda", "{name} का पैसा छोड़ा", "Balance let go for {name}"),
    "did_opening_balance": ("{name} ka purana hisaab", "{name} का पुराना हिसाब", "Old balance for {name}"),
    "did_transfer": ("Galle aur bank ke beech", "गल्ले और बैंक के बीच", "Between cash box and bank"),
    "did_count_adjustment": ("Galle ka farak", "गल्ले का फ़र्क", "Cash count difference"),
    "did_count_more": ("Galle mein khate se zyada", "गल्ले में खाते से ज़्यादा", "More in the box than in the khata"),
    "did_count_less": ("Galle mein khate se kam", "गल्ले में खाते से कम", "Less in the box than in the khata"),
    "did_unknown": ("Abhi saaf nahi", "अभी साफ़ नहीं", "Not clear yet"),
    "did_due_pay": ("{name} ko dena hai", "{name} को देना है", "To pay {name}"),
    "did_due_receive": ("{name} dega", "{name} देगा", "{name} will pay"),
    "did_count": ("Galle mein cash", "गल्ले में कैश", "Cash in the box"),
    "did_arrived": ("{item} aaya", "{item} आया", "{item} came in"),
    "did_ran_out": ("{item} khatam", "{item} खत्म", "{item} ran out"),
    "did_running_low": ("{item} khatam ho raha hai", "{item} खत्म हो रहा है", "{item} is running low"),
    "did_asked_for": ("Customer ne {item} maanga", "ग्राहक ने {item} माँगा", "A customer asked for {item}"),
    "did_expired": ("{item} expire ho gaya", "{item} एक्सपायर हो गया", "{item} expired"),
    "did_still_there": ("{item} abhi bhi pada hai", "{item} अभी भी पड़ा है", "{item} is still on the shelf"),
    # Reading a card aloud
    "read_entry": ("{what}: {amount}. Likh doon?", "{what}: {amount}। लिख दूँ?", "{what}: {amount}. Shall I write it?"),
    "read_dated": ("{what}: {amount}, {day}. Likh doon?", "{what}: {amount}, {day}। लिख दूँ?", "{what}: {amount}, {day}. Shall I write it?"),
    "read_due": ("{what}: {amount}, {day} tak. Yaad rakhoon?", "{what}: {amount}, {day} तक। याद रखूँ?", "{what}: {amount}, by {day}. Shall I remember it?"),
    "read_count": ("Galle mein {amount}. Sahi hai?", "गल्ले में {amount}। सही है?", "{amount} in the cash box. Is that right?"),
    "read_stock": ("{what}. Likh doon?", "{what}। लिख दूँ?", "{what}. Shall I write it?"),
    "read_order": ("{what}. Order list mein daal doon?", "{what}। ऑर्डर लिस्ट में डाल दूँ?", "{what}. Put it on the order list?"),
    "card_due": ("{day} ko dega", "{day} को देगा", "Will pay on {day}"),
    "card_pay_on": ("{day} ko dena hai", "{day} को देना है", "Pay on {day}"),
    "card_parts_month": ("Har mahine {amount}, {count} kist: {day} se {last} tak", "हर महीने {amount}, {count} किस्त: {day} से {last} तक", "{amount} every month, {count} instalments: {day} to {last}"),
    "card_parts_week": ("Har hafte {amount}, {count} kist: {day} se {last} tak", "हर हफ़्ते {amount}, {count} किस्त: {day} से {last} तक", "{amount} every week, {count} instalments: {day} to {last}"),
    "read_how": ("{how}.", "{how}।", "{how}."),
    "read_part": ("{what}. {how}. Yaad rakhoon?", "{what}। {how}। याद रखूँ?", "{what}. {how}. Shall I remember it?"),
    "card_due_words": ("Kab: {words}", "कब: {words}", "When: {words}"),
    "card_on_day": ("{day} ki baat", "{day} की बात", "Happened on {day}"),
    "card_price": ("Rate: {amount}, {unit}", "रेट: {amount}, {unit}", "Price: {amount}, {unit}"),
    "card_to_order": ("Order list mein jayega", "ऑर्डर लिस्ट में जाएगा", "Goes on the order list"),
    "card_quantity": ("Kitna: {quantity}", "कितना: {quantity}", "Quantity: {quantity}"),
    "card_new_name": ("Khate mein naya naam", "खाते में नया नाम", "New name in the khata"),
    "warn_same_bill": ("Yeh bill pehle hi likha ja chuka hai.", "यह बिल पहले ही लिखा जा चुका है।", "This bill is already written."),
    "warn_bill_said": ("{name} ka itna hi maal pehle se likha hai. Kya yeh wahi bill hai?", "{name} का इतना ही माल पहले से लिखा है। क्या यह वही बिल है?", "The same amount from {name} is already written. Is this the same bill?"),
    "warn_old_due": ("Is bill ki last date nikal chuki hai.", "इस बिल की आख़िरी तारीख़ निकल चुकी है।", "The last date on this bill has passed."),
    "warn_twice": ("Yahi entry abhi likhi thi. Phir se likhni hai?", "यही एंट्री अभी लिखी थी। फिर से लिखनी है?", "You wrote this same entry just now. Write it again?"),
    "warn_big": ("Badi rakam hai: {amount}. Dhyan se dekh lijiye.", "बड़ी रकम है: {amount}। ध्यान से देख लीजिए।", "That's a large amount: {amount}. Please check it."),
    "warn_cheque": ("Cheque hai. Paisa bank mein aane par hi pakka maniye.", "चेक है। पैसा बैंक में आने पर ही पक्का मानिए।", "It's a cheque. Count on it only once the bank has the money."),
    "warn_sales": ("Sirf cash aur UPI bikri. Udhaar isme mat jodiye.", "सिर्फ कैश और UPI बिक्री। उधार इसमें मत जोड़िए।", "Cash and UPI sales only. Leave credit sales out."),
    # Balances
    "owes": ("Ab {name} ka {amount} baaki hai.", "अब {name} का {amount} बाकी है।", "{name} now owes you {amount}."),
    "owed": ("Ab {name} ko {amount} dena hai.", "अब {name} को {amount} देना है।", "You now owe {name} {amount}."),
    "level": ("{name} ka hisaab barabar.", "{name} का हिसाब बराबर।", "You and {name} are even."),
    # After saving
    "saved": ("Likh diya.", "लिख दिया।", "Written."),
    "saved_with": ("Likh diya. {then}", "लिख दिया। {then}", "Written. {then}"),
    "count_matches": ("Hisaab mil gaya.", "हिसाब मिल गया।", "It matches the khata."),
    "count_off": ("{amount} ka hisaab nahi mil raha. Kuch likhna reh gaya?", "{amount} का हिसाब नहीं मिल रहा। कुछ लिखना रह गया?", "{amount} doesn't match the khata. Did something go unwritten?"),
    "rejected": ("Theek hai, nahi likha.", "ठीक है, नहीं लिखा।", "Okay, not written."),
    "undone": ("Hata diya. Purani entry history mein rahegi.", "हटा दिया। पुरानी एंट्री हिस्ट्री में रहेगी।", "Undone. The old entry stays in the history."),
    "read_remove": ("{what}: {amount}. Hata doon?", "{what}: {amount}। हटा दूँ?", "{what}: {amount}. Shall I remove it?"),
    "card_remove": ("Yeh entry hategi", "यह एंट्री हटेगी", "This entry will be removed"),
    "card_was": ("Pehle likha tha: {what}, {amount}", "पहले लिखा था: {what}, {amount}", "It said: {what}, {amount}"),
    "fix_none": ("Pichle saat din mein aisi entry nahi mili.", "पिछले सात दिन में ऐसी एंट्री नहीं मिली।", "I found no entry like that in the last seven days."),
    "names_how": ("Naam aur paisa boliye. Jaise: Ramesh 2500, Sunita 2000.", "नाम और पैसा बोलिए। जैसे: रमेश 2500, सुनीता 2000।", "Say a name and an amount, like: Ramesh 2500, Sunita 2000."),
    "fix_how": ("Kya theek karna hai? Jaise boliye: 150 nahi 180, ya last wala hata do.", "क्या ठीक करना है? जैसे बोलिए: 150 नहीं 180, या last वाला हटा दो।", "What should I fix? Try: 150 nahi 180, or last wala hata do."),
    "not_heard": ("Awaaz nahi aayi, phir se boliye.", "आवाज़ नहीं आई, फिर से बोलिए।", "I didn't hear anything. Please say it again."),
    "day_cards": ("{count} card bane. Ek ek karke dekh lijiye.", "{count} कार्ड बने। एक-एक करके देख लीजिए।", "{count} cards to check, one by one."),
    "day_missed": ("Yeh samajh nahi aaya, phir se boliye: {words}", "यह समझ नहीं आया, फिर से बोलिए: {words}", "I didn't get this, please say it again: {words}"),
    "not_understood": ("Samajh nahi aaya. Jaise boliye: Ramesh ko 200 ka saman udhaar diya.", "समझ नहीं आया। जैसे बोलिए: रमेश को 200 का सामान उधार दिया।", "I didn't get that. Try: gave Ramesh goods worth 200 on credit."),
    "msg_otp": ("Yeh OTP ya password wala message hai. Maine ise nahi padha. OTP kisi ko na batayein, mujhe bhi nahi.", "यह OTP या पासवर्ड वाला मैसेज है। मैंने इसे नहीं पढ़ा। OTP किसी को न बताएँ, मुझे भी नहीं।", "This message has an OTP or password. I didn't read it. Never share an OTP with anyone, not even me."),
    "msg_nothing": ("Is message mein likhne layak paisa nahi mila.", "इस मैसेज में लिखने लायक पैसा नहीं मिला।", "I found no money to write down in this message."),
    "msg_not_in_khata": ("{name}, {amount}: yeh naam khate mein nahi hai, isliye nahi likha.", "{name}, {amount}: यह नाम खाते में नहीं है, इसलिए नहीं लिखा।", "{name}, {amount}: this name isn't in your khata, so I didn't write it."),
    "stmt_others": ("{count} lain-dain ke naam khate mein nahi hain, isliye nahi likhe.", "{count} लेन-देन के नाम खाते में नहीं हैं, इसलिए नहीं लिखे।", "{count} payments have names that aren't in your khata, so I didn't write them."),
    "warn_link": ("Is message mein link hai. Yeh nakli ho sakta hai. Link na kholein, paisa sirf company ke apne app ya counter par dein.", "इस मैसेज में लिंक है। यह नक़ली हो सकता है। लिंक न खोलें, पैसा सिर्फ़ कंपनी के अपने ऐप या काउंटर पर दें।", "This message has a link. It may be fake. Don't open it. Pay only in the company's own app or office."),
    "warn_money_said": ("{name} ka {amount} khate mein pehle se likha hai. Kya yeh wahi paisa hai?", "{name} का {amount} खाते में पहले से लिखा है। क्या यह वही पैसा है?", "{amount} for {name} is already in the khata. Is this the same money?"),
    "warn_bill_differs": ("Pichli baar {amount} tha. Is baar kaafi alag hai, ek baar jaanch lein.", "पिछली बार {amount} था। इस बार काफ़ी अलग है, एक बार जाँच लें।", "Last time it was {amount}. This one is very different, so please check it."),
    "bill_not_read": ("Yeh bill jaisa nahi laga. Poora bill seedha rakh kar, roshni mein photo lein.", "यह बिल जैसा नहीं लगा। पूरा बिल सीधा रखकर, रोशनी में फ़ोटो लें।", "This doesn't look like a bill. Lay the whole bill flat in good light and try again."),
    "bill_already_paid": ("Is bill par paisa mil chuka likha hai, isliye kuch likhna nahi hai.", "इस बिल पर पैसा मिल चुका लिखा है, इसलिए कुछ लिखना नहीं है।", "This bill says it was already paid to you, so there is nothing to write."),
    "say_yes_or_no": ("Likh doon? Haan ya nahi boliye.", "लिख दूँ? हाँ या नहीं बोलिए।", "Shall I write it? Say yes or no."),
    # Answers
    "ans_owes": ("{name} ka {amount} baaki hai.", "{name} का {amount} बाकी है।", "{name} owes you {amount}."),
    "ans_owed": ("{name} ko {amount} dena hai.", "{name} को {amount} देना है।", "You owe {name} {amount}."),
    "ans_level": ("{name} ka kuch baaki nahi hai.", "{name} का कुछ बाकी नहीं है।", "Nothing is owed either way with {name}."),
    "ans_unknown_person": ("{name} naam khate mein nahi mila.", "{name} नाम खाते में नहीं मिला।", "I couldn't find {name} in the khata."),
    "ans_pay": ("{day} tak {name} ko {amount} dena hai.", "{day} तक {name} को {amount} देना है।", "Pay {name} {amount} by {day}."),
    "ans_pay_none": ("Kal tak kisi ko dena likha nahi hai.", "कल तक किसी को देना लिखा नहीं है।", "Nothing is written to pay by tomorrow."),
    "ans_ask": ("Pehle {name} se {amount} maang lijiye. {why}", "पहले {name} से {amount} माँग लीजिए। {why}", "Ask {name} for {amount} first. {why}"),
    "ans_ask_none": ("Abhi kisi se maangne ki zaroorat nahi.", "अभी किसी से माँगने की ज़रूरत नहीं।", "Nobody needs asking right now."),
    "ans_top": ("Sabse zyada {name} ka baaki hai: {amount}.", "सबसे ज़्यादा {name} का बाकी है: {amount}।", "{name} owes the most: {amount}."),
    "ans_total": ("Kul {amount} udhaar baaki hai.", "कुल {amount} उधार बाकी है।", "{amount} is owed to you in total."),
    "ans_spent": ("{day} se ab tak {amount} kharcha likha hai.", "{day} से अब तक {amount} खर्चा लिखा है।", "{amount} spent since {day}, going by the khata."),
    "ans_cash": ("Galle mein {amount} hona chahiye.", "गल्ले में {amount} होना चाहिए।", "There should be {amount} in the cash box."),
    "ans_cash_unknown": ("Abhi galla gina nahi hai, isliye pata nahi.", "अभी गल्ला गिना नहीं है, इसलिए पता नहीं।", "The cash hasn't been counted, so I don't know."),
    "ans_arrival": ("{item} pichli baar {day} ko aaya tha.", "{item} पिछली बार {day} को आया था।", "{item} last came in on {day}."),
    "ans_price": ("{day} ko aaya tha. Rate {amount}, {unit}.", "{day} को आया था। रेट {amount}, {unit}।", "It came in on {day}. The rate was {amount}, {unit}."),
    "ans_price_none": ("Rate abhi pata nahi.", "रेट अभी पता नहीं।", "I don't know its price yet."),
    "ans_arrival_none": ("{item} kab aaya, abhi pata nahi.", "{item} कब आया, अभी पता नहीं।", "I don't know yet when {item} last came in."),
    "ans_unsupported": ("Yeh abhi main nahi bata sakta. Kisi ka baaki, kal ka dena ya kharcha pooch sakte hain.", "यह अभी मैं नहीं बता सकता। किसी का बाकी, कल का देना या खर्चा पूछ सकते हैं।", "I can't answer that yet. Ask about a balance, tomorrow's payments or spending."),
    # Why this person
    "why_promised": ("{day} ka vaada tha.", "{day} का वादा था।", "Promised for {day}."),
    "why_overdue": ("{day} ko dena tha.", "{day} को देना था।", "It was due on {day}."),
    "why_broken": ("{day} ko dena tha, pehle bhi din badla tha.", "{day} को देना था, पहले भी दिन बदला था।", "It was due on {day}, and the day has moved before."),
    "why_old": ("{day} se baaki hai.", "{day} से बाकी है।", "Owed since {day}."),
    "why_biggest": ("Inka baaki zyada hai.", "इनका बाकी ज़्यादा है।", "They owe a larger amount."),
    "why_pay": ("{day} ko dena hai.", "{day} को देना है।", "Due on {day}."),
    "why_order": ("Khatam ho raha hai.", "खत्म हो रहा है।", "Running out."),
    # The plan
    "plan_unknown": ("Kal {need} chahiye. Galle ka cash bataiye, phir plan banega.", "कल {need} चाहिए। गल्ले का कैश बताइए, फिर प्लान बनेगा।", "You need {need} tomorrow. Tell me the cash in the box and I'll make the plan."),
    "plan_count_first": ("Galle ka cash bataiye, phir plan banega.", "गल्ले का कैश बताइए, फिर प्लान बनेगा।", "Tell me the cash in the box and I'll make the plan."),
    "plan_enough": ("Kal ke liye paisa kaafi hai.", "कल के लिए पैसा काफी है।", "You have enough for tomorrow."),
    "plan_short": ("Kal {need} dena hai. {gap} kam pad raha hai.", "कल {need} देना है। {gap} कम पड़ रहा है।", "You need {need} tomorrow. You are {gap} short."),
    "plan_ask": ("{name} se {amount} maang lijiye.", "{name} से {amount} माँग लीजिए।", "Ask {name} for {amount}."),
    "plan_covers": ("Toh kaam ho jayega.", "तो काम हो जाएगा।", "That will cover it."),
    "plan_not_covered": ("Phir bhi poora nahi hoga. Supplier se thoda samay maang lijiye.", "फिर भी पूरा नहीं होगा। सप्लायर से थोड़ा समय माँग लीजिए।", "That still won't cover it. Ask the supplier for a little more time."),
    "plan_old_count": ("Galle ki ginti purani hai. Phir se gin lijiye.", "गल्ले की गिनती पुरानी है। फिर से गिन लीजिए।", "The cash count is old. Please count again."),
    "plan_no_bank": ("Bank ka paisa isme nahi hai.", "बैंक का पैसा इसमें नहीं है।", "Money in the bank is not included."),
    # Where the money went, and tips. Never the word profit
    "week_unknown": ("Abhi pata nahi. Kuch din ka hisaab likhiye, phir bataunga.", "अभी पता नहीं। कुछ दिन का हिसाब लिखिए, फिर बताऊँगा।", "I don't know yet. Write a few days of notes and I'll tell you."),
    "week_total": ("Pichle 7 din mein {came} aaya, {went} gaya.", "पिछले 7 दिन में {came} आया, {went} गया।", "In the last 7 days {came} came in and {went} went out."),
    "week_part": ("{what}: {amount}.", "{what}: {amount}।", "{what}: {amount}."),
    "week_more": ("Dukaan mein {amount} badha.", "दुकान में {amount} बढ़ा।", "The shop has {amount} more than before."),
    "week_less": ("Dukaan mein {amount} kam hua.", "दुकान में {amount} कम हुआ।", "The shop has {amount} less than before."),
    "week_udhaar": ("{amount} ka naya udhaar diya.", "{amount} का नया उधार दिया।", "You gave {amount} of new credit."),
    "week_missing": ("{count} din ki bikri likhi nahi hai, isliye yeh poora hisaab nahi hai.", "{count} दिन की बिक्री लिखी नहीं है, इसलिए यह पूरा हिसाब नहीं है।", "Days with no sales written: {count}. So this isn't the full picture."),
    "week_sales": ("Bikri", "बिक्री", "Sales"),
    "week_collected": ("Udhaar wapas mila", "उधार वापस मिला", "Credit paid back to you"),
    "week_borrowed": ("Aapne udhaar liya", "आपने उधार लिया", "You borrowed"),
    "week_own": ("Apne paas se daala", "अपने पास से डाला", "Your own money added"),
    "week_goods": ("Maal ke liye diya", "माल के लिए दिया", "Paid for stock"),
    "week_repaid": ("Apna udhaar chukaya", "अपना उधार चुकाया", "Paid back what you borrowed"),
    "week_expense": ("Dukaan ka kharcha", "दुकान का खर्चा", "Shop expense"),
    "week_home": ("Ghar ke liye liya", "घर के लिए लिया", "Taken for home"),
    "week_lent": ("Nakad udhaar diya", "नकद उधार दिया", "Lent as cash"),
    "week_refund": ("Saman lautane par paisa diya", "सामान लौटाने पर पैसा दिया", "Money given back for returned goods"),
    "week_count": ("Galle ka farak", "गल्ले का फ़र्क", "Cash count difference"),
    "tip_price": ("{item} mehenga hua: pichli baar {before} tha, ab {now}, {unit}. Doosre supplier se bhi rate poochh lijiye.", "{item} महँगा हुआ: पिछली बार {before} था, अब {now}, {unit}। दूसरे सप्लायर से भी रेट पूछ लीजिए।", "{item} costs more now: {before} last time, {now} this time, {unit}. Ask another supplier for a rate too."),
    "tip_same_item": ("{item} is hafte {count} baar aaya. Ek saath lene par rate poochh lijiye.", "{item} इस हफ़्ते {count} बार आया। एक साथ लेने पर रेट पूछ लीजिए।", "{item} came in {count} times this week. Ask for a rate if you buy it all at once."),
    "tip_growing": ("Do hafte se udhaar badh raha hai, kul {amount}. Naya udhaar dene se pehle purana maang lijiye.", "दो हफ़्ते से उधार बढ़ रहा है, कुल {amount}। नया उधार देने से पहले पुराना माँग लीजिए।", "Credit has grown for two weeks, by {amount}. Ask for the old money before giving more."),
    "tip_one_person": ("{name} se {amount} lena hai, yeh kul udhaar ka chauthai se zyada hai. Thoda thoda maang lijiye.", "{name} से {amount} लेना है, यह कुल उधार का चौथाई से ज़्यादा है। थोड़ा-थोड़ा माँग लीजिए।", "{name} owes you {amount}, more than a quarter of all your credit. Ask for a little at a time."),
    "tip_same_day": ("{day} ko {count} logon ko paisa dena hai. Ek se din aage karne ko pooch lijiye.", "{day} को {count} लोगों को पैसा देना है। एक से दिन आगे करने को पूछ लीजिए।", "You have {count} payments due on {day}. Ask one of them for a later day."),
    # The evening call
    "call_hello": ("Namaste {name} ji. Main Galla, aapka AI helper. Do minute baat kar sakte hain?", "नमस्ते {name} जी। मैं गल्ला, आपका AI हेल्पर। दो मिनट बात कर सकते हैं?", "Namaste {name} ji. I'm Galla, your AI helper. Do you have two minutes?"),
    "call_repeat_hello": ("Abhi baat kar sakte hain? Haan ya nahi boliye.", "अभी बात कर सकते हैं? हाँ या नहीं बोलिए।", "Can you talk now? Say yes or no."),
    "call_later": ("Theek hai, baad mein baat karte hain. Plan app mein dekh lijiye.", "ठीक है, बाद में बात करते हैं। प्लान ऐप में देख लीजिए।", "Okay, we'll talk later. The plan is in the app."),
    "call_draft": ("Ek baat adhoori thi. {then}", "एक बात अधूरी थी। {then}", "One thing was left unfinished. {then}"),
    "call_cash": ("Aaj galle mein kitna cash hai?", "आज गल्ले में कितना कैश है?", "How much cash is in the box today?"),
    "call_cash_again": ("Kitna cash hai? Sirf amount boliye, ya bolo pata nahi.", "कितना कैश है? सिर्फ रकम बोलिए, या बोलिए पता नहीं।", "How much cash? Say just the amount, or say you don't know."),
    "call_more": ("Aur kuch likhna hai?", "और कुछ लिखना है?", "Anything else to write?"),
    "call_stock": ("Koi saman khatam ho raha hai?", "कोई सामान खत्म हो रहा है?", "Is anything running out?"),
    "call_left_draft": ("Theek hai, yeh app mein rakh diya. Baad mein dekh lijiye.", "ठीक है, यह ऐप में रख दिया। बाद में देख लीजिए।", "Okay, I've kept it in the app for later."),
    "call_bye": ("Theek hai. Dukaan aap sambhaliye, hisaab hum. Shubh raatri.", "ठीक है। दुकान आप सँभालिए, हिसाब हम। शुभ रात्रि।", "All right. You run the shop, I'll keep the khata. Good night."),
    "call_distress": ("Main dukaan ki baat rok raha hoon. Aap theek hain? Abhi kisi apne ko phone kijiye. Tele-MANAS 14416 par din raat, muft baat kar sakte hain.", "मैं दुकान की बात रोक रहा हूँ। आप ठीक हैं? अभी किसी अपने को फ़ोन कीजिए। टेली मानस एक चार चार एक छह पर दिन रात, मुफ़्त बात कर सकते हैं।", "I'm stopping the shop talk. Are you safe? Please call someone you trust now. You can also call Tele-MANAS on 14416, free, day or night."),
    # Stock
    "stock_fast": ("Yeh jaldi bikta hai.", "यह जल्दी बिकता है।", "This sells fast."),
    "stock_same": ("Pichli baar {last} aaya tha. Itna hi mangwa lijiye: {quantity}.", "पिछली बार {last} आया था। इतना ही मँगवा लीजिए: {quantity}।", "Last time {last} came in. Order the same: {quantity}."),
    "stock_more": ("Pichli baar {last} jaldi khatam hua. Itna mangwa lijiye: {quantity}.", "पिछली बार {last} जल्दी ख़त्म हुआ। इतना मँगवा लीजिए: {quantity}।", "Last time {last} ran out early. Order this much: {quantity}."),
    "stock_festival": ("Tab tyohar tha, shayad isliye zyada bika.", "तब त्योहार था, शायद इसलिए ज़्यादा बिका।", "It was festival time then, which may be why it sold more."),
    "stock_stuck": ("Yeh shayad atka hua hai.", "यह शायद अटका हुआ है।", "This may be stuck."),
    "stock_wanted": ("{count} baar maanga gaya. Rakh ke dekho.", "{count} बार माँगा गया। रख के देखो।", "Asked for {count} times. Try stocking it."),
}

_WEEKDAYS = (
    ("Somvar", "सोमवार", "Monday"), ("Mangalvar", "मंगलवार", "Tuesday"), ("Budhvar", "बुधवार", "Wednesday"),
    ("Guruvar", "गुरुवार", "Thursday"), ("Shukravar", "शुक्रवार", "Friday"), ("Shanivar", "शनिवार", "Saturday"),
    ("Ravivar", "रविवार", "Sunday"),
)
_MONTHS = (
    ("Jan", "जनवरी"), ("Feb", "फ़रवरी"), ("Mar", "मार्च"), ("Apr", "अप्रैल"), ("May", "मई"), ("Jun", "जून"),
    ("Jul", "जुलाई"), ("Aug", "अगस्त"), ("Sep", "सितंबर"), ("Oct", "अक्टूबर"), ("Nov", "नवंबर"), ("Dec", "दिसंबर"),
)


# Monday to Sunday, then January to December.
_CALENDAR = {
    Lang.BENGALI: ("সোমবার মঙ্গলবার বুধবার বৃহস্পতিবার শুক্রবার শনিবার রবিবার",
                   "জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর"),
    Lang.GUJARATI: ("સોમવાર મંગળવાર બુધવાર ગુરુવાર શુક્રવાર શનિવાર રવિવાર",
                    "જાન્યુઆરી ફેબ્રુઆરી માર્ચ એપ્રિલ મે જૂન જુલાઈ ઑગસ્ટ સપ્ટેમ્બર ઑક્ટોબર નવેમ્બર ડિસેમ્બર"),
    Lang.KANNADA: ("ಸೋಮವಾರ ಮಂಗಳವಾರ ಬುಧವಾರ ಗುರುವಾರ ಶುಕ್ರವಾರ ಶನಿವಾರ ಭಾನುವಾರ",
                   "ಜನವರಿ ಫೆಬ್ರವರಿ ಮಾರ್ಚ್ ಏಪ್ರಿಲ್ ಮೇ ಜೂನ್ ಜುಲೈ ಆಗಸ್ಟ್ ಸೆಪ್ಟೆಂಬರ್ ಅಕ್ಟೋಬರ್ ನವೆಂಬರ್ ಡಿಸೆಂಬರ್"),
    Lang.MALAYALAM: ("തിങ്കളാഴ്ച ചൊവ്വാഴ്ച ബുധനാഴ്ച വ്യാഴാഴ്ച വെള്ളിയാഴ്ച ശനിയാഴ്ച ഞായറാഴ്ച",
                     "ജനുവരി ഫെബ്രുവരി മാർച്ച് ഏപ്രിൽ മേയ് ജൂൺ ജൂലൈ ഓഗസ്റ്റ് സെപ്റ്റംബർ ഒക്ടോബർ നവംബർ ഡിസംബർ"),
    Lang.MARATHI: ("सोमवार मंगळवार बुधवार गुरुवार शुक्रवार शनिवार रविवार",
                   "जानेवारी फेब्रुवारी मार्च एप्रिल मे जून जुलै ऑगस्ट सप्टेंबर ऑक्टोबर नोव्हेंबर डिसेंबर"),
    Lang.ODIA: ("ସୋମବାର ମଙ୍ଗଳବାର ବୁଧବାର ଗୁରୁବାର ଶୁକ୍ରବାର ଶନିବାର ରବିବାର",
                "ଜାନୁଆରୀ ଫେବୃଆରୀ ମାର୍ଚ୍ଚ ଅପ୍ରେଲ ମଇ ଜୁନ ଜୁଲାଇ ଅଗଷ୍ଟ ସେପ୍ଟେମ୍ବର ଅକ୍ଟୋବର ନଭେମ୍ବର ଡିସେମ୍ବର"),
    Lang.PUNJABI: ("ਸੋਮਵਾਰ ਮੰਗਲਵਾਰ ਬੁੱਧਵਾਰ ਵੀਰਵਾਰ ਸ਼ੁੱਕਰਵਾਰ ਸ਼ਨੀਵਾਰ ਐਤਵਾਰ",
                   "ਜਨਵਰੀ ਫ਼ਰਵਰੀ ਮਾਰਚ ਅਪ੍ਰੈਲ ਮਈ ਜੂਨ ਜੁਲਾਈ ਅਗਸਤ ਸਤੰਬਰ ਅਕਤੂਬਰ ਨਵੰਬਰ ਦਸੰਬਰ"),
    Lang.TAMIL: ("திங்கள் செவ்வாய் புதன் வியாழன் வெள்ளி சனி ஞாயிறு",
                 "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்"),
    Lang.TELUGU: ("సోమవారం మంగళవారం బుధవారం గురువారం శుక్రవారం శనివారం ఆదివారం",
                  "జనవరి ఫిబ్రవరి మార్చి ఏప్రిల్ మే జూన్ జులై ఆగస్టు సెప్టెంబర్ అక్టోబర్ నవంబర్ డిసెంబర్"),
}


@cache
def _written_in(lang: Lang) -> dict[str, str]:
    found: dict[str, str] = json.loads((Path(__file__).parent / "lang" / f"{lang.value}.json").read_text(encoding="utf-8"))
    return found


def template(key: str, lang: Lang) -> str:
    return MESSAGES[key][_COLUMN[lang]] if lang in _COLUMN else _written_in(lang)[key]


def show_date(day: date, lang: Lang) -> str:
    if lang in _CALENDAR:
        weekdays, months = (names.split() for names in _CALENDAR[lang])
        return f"{weekdays[day.weekday()]} {day.day} {months[day.month - 1]}"
    month = _MONTHS[day.month - 1][1 if lang is Lang.HINDI else 0]
    return f"{_WEEKDAYS[day.weekday()][_COLUMN[lang]]} {day.day} {month}"


def weekday(number: int, lang: Lang) -> str:
    return _CALENDAR[lang][0].split()[number] if lang in _CALENDAR else _WEEKDAYS[number][_COLUMN[lang]]


def _value(value: Value, lang: Lang, aloud: bool) -> str:
    if isinstance(value, Phrase):
        return _fill(value, lang, aloud)
    if isinstance(value, Rupees):
        # Bulbul reads ₹2,500 out in every other language. Only Hindi gets our own words, for "ढाई हज़ार".
        return in_words(value) if aloud and lang is Lang.HINDI else in_digits(value)
    if isinstance(value, date):
        return show_date(value, lang)
    return str(value)


def _fill(phrase: Phrase, lang: Lang, aloud: bool) -> str:
    return template(phrase.key, lang).format(**{name: _value(value, lang, aloud) for name, value in phrase.args.items()})


def show(phrase: Phrase, lang: Lang) -> str:
    return _fill(phrase, lang, aloud=False)


def say(lang: Lang, *phrases: Phrase) -> Spoken:
    voice = Lang.HINDI if lang is Lang.HINGLISH else lang
    return Spoken(
        text=" ".join(_fill(p, lang, aloud=False) for p in phrases),
        speech=" ".join(_fill(p, voice, aloud=True) for p in phrases),
    )
