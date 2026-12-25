# Galla

A voice helper for small Indian shopkeepers. (A galla is a shop's cash box.) They talk to it, and it keeps track of udhaar, loans, supplier bills, expenses and stock. The plan is for it to call them every evening and tell them who to ask for money, who to pay and what to order.

Being built for the Sarvam Year-End Hackathon 2026, "Save More Money" track.

![Rough sketch](docs/sketch.png)

## What works today (day 1)

- Turns a voice note or a typed sentence into a draft entry, using Sarvam Saaras v4 and Sarvam 105B
- Reads amounts such as "dhai hazaar" and "paune do sau" in plain code, and asks again if the model's number is different
- Saves only after a "haan"
- Saved entries can't be edited or deleted

The Sarvam calls have not been tested with a live key yet.

## Next

- Phone-friendly web app
- Tomorrow's plan: money needed, money in hand, who to ask
- Evening call
- Stock and order list by voice

## Run it

```bash
pip install -r requirements.txt
export SARVAM_API_KEY=your_key
python -m galla "Ramesh ko dhai hazaar ka saman udhaar diya, Friday ko dega"
python -m galla --audio note.wav
```

## Test

```bash
python -m pytest -q
```
