"""Ten made-up bank, EMI and bill messages, translated by the real Sarvam Translate.

    python -m scripts.try_translate            the table for docs/STATUS.md
    python -m scripts.try_translate --words    also each translation, to be read by a person
"""
# ruff: noqa: T201
import sys
from concurrent.futures import ThreadPoolExecutor

from galla.config import load
from galla.providers.sarvam import Sarvam
from galla.understand.message import clean
from galla.understand.reading import language_of, same_facts

MESSAGES = [
    ("EMI due", "Dear Customer, the EMI of Rs. 4,250.00 for your Saral Finance loan account 50200012344821 is due on 5 January 2027. "
                "Please keep enough balance in your bank account."),
    ("Money received by UPI", "Rs 640.00 credited to A/c 009812345674417 on 26/12/2026 by UPI from IMRAN. Nagrik Bank"),
    ("Money sent by UPI", "Rs 2,000.00 debited from A/c 009812345674417 on 24/12/2026 to GUPTA TRADERS. Balance Rs 11,350.50. Nagrik Bank"),
    ("Electricity bill", "Your electricity bill for December is Rs 1,950. Last date to pay is 31/12/2026. A late fee of Rs 50 applies after that."),
    ("Supplier's bill", "Gupta Traders: bill no 118 dated 22 December 2026 for Rs 12,400 is pending. Kindly pay by Monday."),
    ("Low balance", "Alert: balance in your account 009812345674417 is Rs 312.75, below the minimum of Rs 1,000. "
                    "A charge of Rs 118 may apply on 1 January 2027."),
    ("Loan offer with a link", "Congratulations! You are approved for a loan of Rs 5 lakh. Apply now at http://quick-loan-now.xyz/a1"),
    ("EMI missed", "Your EMI of Rs 3,100 due on 20 December 2026 was not paid as the balance was low. "
                   "Pay Rs 3,690 including charges by 28 December 2026."),
    ("Rent, in Marathi", "तुमचे दुकानाचे भाडे 8,500 रुपये 1 जानेवारी 2027 पर्यंत भरा."),
    ("Supplier's bill, in Tamil", "குப்தா டிரேடர்ஸ்: ரூ. 6,300 பில் நிலுவையில் உள்ளது. ஜனவரி 3, 2027க்குள் செலுத்தவும்."),
]
READERS = ["hi-Latn", "hi", "ta", "bn", "mr"]


def main() -> None:
    sarvam = Sarvam(load().sarvam_api_key, lambda _: None)

    def one(job: tuple[str, str]) -> str | None:
        text, lang = clean(job[0])[0], job[1]
        source, mine = language_of(text), lang.partition("-")[0]
        if source == mine:
            return None
        got = sarvam.translate(text, f"{source}-IN", f"{mine}-IN", roman=lang.endswith("Latn") and source == "en").strip()
        return ("shown" if same_facts(text, got, mine) else "not shown") + "\n" + got

    jobs = [(text, lang) for _, text in MESSAGES for lang in READERS]
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(one, jobs))
    print("| Message | " + " | ".join(READERS) + " |\n" + "|---" * (len(READERS) + 1) + "|")
    for i, (name, _) in enumerate(MESSAGES):
        row = got[i * len(READERS):(i + 1) * len(READERS)]
        print(f"| {name} | " + " | ".join(r.partition("\n")[0] if r else "same language" for r in row) + " |")
    if "--words" in sys.argv:
        for (text, lang), r in zip(jobs, got, strict=True):
            if r:
                print("\n", lang, r.partition("\n")[0], "\n  ", text, "\n  ", r.partition("\n")[2])


if __name__ == "__main__":
    main()
