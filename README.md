# Galla

A voice helper for small Indian shopkeepers. (A galla is a shop's cash box.) They tell it what happened, and it tells them how much money they need tomorrow, how much they have, and who to ask first.

**Try it: https://galla-oht34plyjq-el.a.run.app** No login. Tap "Chalti dukaan dekhein" for a shop with made-up data. It opens on tomorrow's shortfall: ₹4,000 short, and who to ask.

Being built for the Sarvam Year-End Hackathon 2026, "Save More Money" track.

![Say it, check the card, and see how short tomorrow is](docs/screens/speak-check-plan.png)
![Where the last 7 days' money went, and a tip, in Hinglish, Tamil and Kannada](docs/screens/money.png)
![The khata, one person's history, and undo](docs/screens/khata.png)
![A card in Bengali, a khata in Tamil, a saved entry in Marathi and a parchi in Punjabi](docs/screens/languages.png)
![The example inbox, an EMI message as a card, and an OTP that was not read](docs/screens/message.png)
![The daily call: choosing time and days, and the call ringing inside the app](docs/screens/daily.png)
![The how-to video in Hindi, Tamil, Malayalam and Kannada, and where to open it again](docs/screens/howto.png)

These are screenshots of the running app with made-up names and money.

## What works today

- Speak or type in Hindi, Hinglish, English, Bengali, Gujarati, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil or Telugu, and get a card to check. Buttons, answers and the voice use the same language
- A parchi: a receipt picture the shopkeeper sends to a customer from the phone's own share menu
- Say the whole day in one go, up to 5 minutes, and get a separate card for each thing
- Nothing is written without a clear "haan", spoken or tapped
- If a name, amount, direction or date is unclear, it asks one short question
- Paste or share an SMS, bank alert, statement or email, and get a card for each bill or payment in it. A message with an OTP is never read. Links are cut out and the card warns about them
- Photo or PDF of a bill, EMI or loan paper becomes a card with the name, amount and last date
- Tomorrow's plan: money needed, money in hand, the shortfall, and up to 3 people to ask
- Saved entries are never changed. A mistake is undone by a new entry
- "Paisa kahan gaya?" shows what came in and went out over the last 7 days. It says so when a day's sales are missing, and it never calls the result profit
- One tip a day from the shop's own khata, on that screen and at the end of the evening check. If nothing in the khata supports a tip, there is none
- Questions such as "Ramesh ka kitna baaki hai?"
- Order list the shopkeeper can send on WhatsApp, and what sells fast, is stuck, or customers ask for
- The evening check, inside the app with our own voice loop
- "Roz call karo": pick the time and days, pause or stop. Galla rings inside the open app and tries once more after 20 minutes. Past calls show what each one wrote. It does not ring a phone yet, and the screen says so
- Notes taken without network are kept on the phone and sent later
- Download or delete everything

[docs/STATUS.md](docs/STATUS.md) lists every planned feature as done, partly done or not started.

## Which Sarvam product does what

| Product | Its job in Galla |
|---|---|
| Saaras v4 | Turns speech into words, in 11 languages |
| Sarvam 105B | Turns the words into a draft entry, and reads pasted messages. It also wrote the first draft of the app's text in nine languages |
| Token Factory (Gemma 4) | Reads the words only when Sarvam 105B fails or takes over 8 seconds |
| Content Studio (Dubbing API) | The voice in the 20-second how-to video, dubbed from Hindi into ten languages. [Files below](#what-content-studio-made) |
| Sarvam Prism | Second opinion on whether money came in or went out |
| Bulbul v4 Flash | Reads cards and answers aloud, with a voice for each language |
| Dictate | Splits a recording of the whole day into one line for each thing that happened |
| Document AI Extract | Reads a photo or PDF of a bill or loan paper into a draft entry |

### What Content Studio made

The how-to video in [web/public/howto/](web/public/howto) has one file per language. Content Studio dubbed the voice in ten of them:

`bn.mp4`, `en.mp4`, `gu.mp4`, `kn.mp4`, `ml.mp4`, `mr.mp4`, `od.mp4`, `pa.mp4`, `ta.mp4`, `te.mp4`

- `hi.mp4` is the original they were dubbed from. Bulbul v4 Flash speaks in it, so it is not a dub
- We used the [Dubbing API](https://docs.sarvam.ai/creative/api/dubbing/overview), which Sarvam's docs describe as the API behind the Dubbing workspace in Content Studio. We did not use the Content Studio website
- [scripts/dub_howto.py](scripts/dub_howto.py) makes the dub. The pictures are screenshots of Galla, and we put the two together ourselves
- In the app: [web/src/screens/howto.tsx](web/src/screens/howto.tsx) plays the file for the shopkeeper's language. It opens once when someone starts their own shop, and any time from Settings, "Galla kaise chalta hai"

We tried Sarvam Translate for the app's text and answers and left it out. It changed who owed whom in several money sentences, so those are written in advance and only the names and amounts are filled in.

The model never decides an amount. Our own code reads every amount again from the shopkeeper's words, and asks if the two differ.

## Run it

You need Python 3.14 and Node 24. Postgres comes with `npm install`.

```bash
git clone https://github.com/KAUSHALCODER123/galla
cd galla
npm install
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
npm run dev
```

Open http://localhost:5173. On macOS and Linux the Python path is `.venv/bin/python`.

It starts in test mode, where no key is needed and the mic sends a sample sentence. For real voice, copy `.env.example` to `.env`, set `MOCK_SARVAM=false` and `SARVAM_API_KEY`, and start it again.

See how a sentence is understood, without a key:

```bash
.venv/Scripts/python -m galla say "Ramesh ko dhai hazaar ka saman udhaar diya, Friday ko dega"
```

Try every Sarvam call once with your key. It costs about ₹2:

```bash
.venv/Scripts/python -m galla live
```

## Test

`npm run check` runs everything: lint, types, tests and the web build. It starts Postgres by itself.

To run only the Python tests, start the database first and leave it running:

```bash
npm run db
```

Then, in a second terminal:

```bash
.venv/Scripts/python -m pytest -q
```

## Not tested yet

- Real shopkeepers' voices and noisy shops. Every language was tested live, but with computer-made speech
- The text in the nine newer languages has not been read by a native speaker
- Amounts typed as words in those nine languages. Spoken amounts arrive as digits; typed words are asked again
- A real Android phone
- A real 5 minute recording. The whole-day feature was tested live with 34 seconds of computer-made speech
- Handwritten, crumpled or badly lit bills. Document AI was tested live on one clean, computer-made bill
