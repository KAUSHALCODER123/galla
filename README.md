# Galla

**Khata apps tell you what happened. Galla tells you how much you will be short tomorrow, and who to ask first.**

It is a voice helper for small Indian shopkeepers. (A galla is a shop's cash box.) They say what happened, check a card and say "haan".

**[Watch the demo, 89 seconds](https://galla-oht34plyjq-el.a.run.app/howto/demo.mp4)**. Filmed on the live app at phone size. The shop's data is made up and all voices are computer-made. The first 7 seconds were filmed separately. Four waits are cut, and each cut says so on the screen.

**[How often is Galla right?](https://galla-oht34plyjq-el.a.run.app/report)** Our test report, with every failure. In the last run it got 173 of 186 spoken sentences right, asked a question it did not need to ask 11 times, and showed 2 wrong cards. Nothing was saved without a yes. We had already fixed Galla on 162 of those sentences, so look at the 24 new, harder ones: 14 right, 8 needless questions, 2 wrong. The voices are computer-made.

**Try it: https://galla-oht34plyjq-el.a.run.app** No login. Tap "Chalti dukaan dekhein" for a shop with made-up data. It opens on tomorrow's shortfall: ₹4,000 short, and who to ask.

Being built for the Sarvam Year-End Hackathon 2026, "Save More Money" track.

![Say it, check the card, and see how short tomorrow is](docs/screens/speak-check-plan.png)
![Tomorrow's plan: the shortfall, what is due, and who to ask](docs/screens/tomorrow-plan.png)
![Fixing a saved entry by saying "150 nahi 180"](docs/screens/fix-by-voice.png)
![A new shop adding who owes money](docs/screens/new-shop.png)
![Where the last 7 days' money went, and a tip, in Hinglish, Tamil and Kannada](docs/screens/money.png)
![The khata, one person's history, and undo](docs/screens/khata.png)
![A card in Bengali, a khata in Tamil, a saved entry in Marathi and a parchi in Punjabi](docs/screens/languages.png)
![The example inbox, an EMI message as a card, and an OTP that was not read](docs/screens/message.png)
![The daily call: choosing time and days, and the call ringing inside the app](docs/screens/daily.png)
![The how-to video in Hindi, Tamil, Malayalam and Kannada, and where to open it again](docs/screens/howto.png)

These are screenshots of the running app with made-up names and money.

[A 15-second recording of one entry](https://galla-oht34plyjq-el.a.run.app/howto/one-entry.mp4), filmed on the live link: speak, check the card, tap haan. The shopkeeper's voice in it is computer-made.

## How knowing one day early saves money

A shop can sell well all week and still not have the cash when the supplier comes. If the shopkeeper finds out at the counter, few choices are left. One evening earlier, there are more:

- **Ask for their own money first.** Customers owe the shop udhaar. Asking tonight can bring some of it in by tomorrow. That money costs nothing, while a rushed loan usually costs interest.
- **Talk to the supplier before the date.** It is easier to ask for two more days, or offer part of the payment, before the money is due. That can avoid a late charge or a stopped delivery.
- **Hold back a new order.** Money put into stock tonight can't pay tomorrow's bill. When the shop is short, slow items can wait.
- **Lose less udhaar.** An old due that nobody asks about is easy to forget. Galla brings up the ones that matter for tomorrow.

In the demo shop, ₹10,000 is due tomorrow and the box has ₹6,000. Galla says ₹4,000 is short and names the two customers to ask. The shopkeeper does the asking. Galla never contacts a customer.

We have not measured how much a real shop saves. That needs real shopkeepers using it, and we have none yet.

## What works today

- A new shop starts by saying or typing the cash in the box and who owes what. Each one is a card to check
- Speak or type in Hindi, Hinglish, English, Bengali, Gujarati, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil or Telugu, and get a card to check. Buttons, answers and the voice use the same language
- A parchi: a receipt picture the shopkeeper sends to a customer from the phone's own share menu
- Say the whole day in one go, up to 5 minutes, and get a separate card for each thing
- Nothing is written without a clear "haan", spoken or tapped
- If a name, amount, direction or date is unclear, it asks one short question
- Paste or share an SMS, bank alert, statement or email, and get a card for each bill or payment in it. It can be in English or an Indian language ([tried in ten, Punjabi and Odia are weak](docs/STATUS.md#which-messages-become-a-card)). A message with an OTP is never read. Links are cut out and the card warns about them
- Photo or PDF of a bill, EMI or loan paper becomes a card with the name, amount and last date. A bank statement PDF gives one card for each payment by someone in the khata. The file is deleted after reading unless you tap "keep"
- "Suresh ko har mahine 2000 dena hai, 10 kist" writes all ten dates. Galla asks for the first day if you don't say it
- Remembers what goods cost last time, and says how much to order from how fast the last lot sold
- Hear your own words again beside a saved entry. This is off until the shopkeeper turns it on, only their shop can play it, and each recording is deleted after 30 days
- A payment by cheque is noted as bank money, and the card says to wait until the cheque clears
- Tomorrow's plan: money needed, money in hand, the shortfall, and up to 3 people to ask
- Saved entries are never changed. Say "150 nahi 180", "Ramesh nahi Rakesh" or "last wala hata do", and after a yes Galla writes a reversing entry and the right one. The history shows both
- "Paisa kahan gaya?" shows what came in and went out over the last 7 days. It says so when a day's sales are missing, and it never calls the result profit
- One tip a day from the shop's own khata, on that screen and at the end of the evening check. If nothing in the khata supports a tip, there is none
- Questions such as "Ramesh ka kitna baaki hai?"
- Order list the shopkeeper can send on WhatsApp, and what sells fast, is stuck, or customers ask for
- The evening check as a live call in the browser. Sarvam's voice agent listens and speaks, and Galla's server writes every sentence it says. When the line is busy or drops, the same check goes on in the app with buttons and typing
- "Roz call karo": pick the time and days, pause or stop. Galla rings inside the open app and tries once more after 20 minutes. Past calls show what each one wrote. It does not ring a phone yet, and the screen says so
- Notes taken without network are kept on the phone and sent when the network is back. To take a note, the app must already be open when the network goes
- Download or delete everything

[docs/STATUS.md](docs/STATUS.md) lists every planned feature as done, partly done or not started.

## Which Sarvam product does what

| Product | Its job in Galla | Where it is used |
|---|---|---|
| Saaras v4 | Turns speech into words, in 11 languages | `transcribe` in [galla/providers/sarvam.py](galla/providers/sarvam.py) |
| Sarvam 105B | Turns the words into a draft entry, and reads pasted messages. It also wrote the first draft of the app's text in nine languages | `understand` and `read_message` in [galla/providers/sarvam.py](galla/providers/sarvam.py), [scripts/write-language.py](scripts/write-language.py) |
| Token Factory (Gemma 4) | Reads the words only when Sarvam 105B fails or takes over 8 seconds | `understand` in [galla/providers/sarvam.py](galla/providers/sarvam.py) |
| **Content Studio Dubbing API** | The voice in two how-to videos, dubbed from Hindi into ten languages: how Galla works, and how to fix a wrong amount by saying "150 nahi 180". [Files below](#what-content-studio-made) | [content_studio/dubbing_api.py](content_studio/dubbing_api.py), [web/public/howto/](web/public/howto) |
| Voice Agents | Holds the evening check as a live call: hears the shopkeeper and says Galla's reply about a second later. [How it is kept honest](#the-live-call) | [galla/providers/agent.py](galla/providers/agent.py), [web/src/live.ts](web/src/live.ts) |
| Sarvam Translate | "Apni bhasha mein padhein" shows a pasted bank or bill message in the shopkeeper's language. It is only for reading, and it is not shown if an amount or date in it differs. [Ten messages tried live](docs/STATUS.md#reading-a-message-in-your-own-language) | `translate` in [galla/providers/sarvam.py](galla/providers/sarvam.py), [galla/understand/reading.py](galla/understand/reading.py) |
| **Sarvam Cowork, with Managed Agents** | The button "Mahine ka hisaab banao" in Settings sends the khata file to our agent "Galla hisaab", which runs code on it and makes a one-page PDF for the accountant or bank. Galla shows the PDF only when every amount matches its own totals. **Ran on the live app on 27 December 2026, with demo data.** [What ran and what failed](#the-monthly-page) | [galla/providers/month_agent.py](galla/providers/month_agent.py), [galla/month.py](galla/month.py) |
| Sarvam Cowork, "Galla hisaab" by hand | The backup for the button. An agent reads the file from **Khata download karein** and makes a one-page summary of the month for the accountant or bank. **Run in Cowork on 27 December 2026, with demo data.** The first run missed the daily sales. We fixed its instructions, and then the totals were right. [The page it made](cowork/sample/galla-summary-december-2026.pdf). [Its instructions and the file it read](docs/cowork.md#galla-hisaab-one-page-for-the-accountant-or-bank) | [cowork/agent.md](cowork/agent.md), [tests/test_cowork_sample.py](tests/test_cowork_sample.py) |
| Sarvam Cowork, email bills | **Connected, waiting for Sarvam's review. Not run in Cowork yet.** Galla has a small MCP server at `/mcp` with two tools: read tomorrow's plan, and send a bill message that becomes a card. It has no tool that saves. [How to connect it](docs/cowork.md#email-bills) | [galla/api/mcp.py](galla/api/mcp.py), [tests/test_mcp.py](tests/test_mcp.py) |
| Sarvam Prism | Second opinion on whether money came in or went out. When the kind of entry is still unsure, it chooses between seven kinds. [Did it help?](#did-prism-help) | `movements` and `entry_types` in [galla/providers/sarvam.py](galla/providers/sarvam.py), [galla/understand/second_opinion.py](galla/understand/second_opinion.py) |
| Bulbul v4 Flash | Reads cards and answers aloud, with a voice for each language | `speak` in [galla/providers/sarvam.py](galla/providers/sarvam.py) |
| Dictate | Splits a recording of the whole day into one line for each thing that happened | `split_day` in [galla/providers/sarvam.py](galla/providers/sarvam.py) |
| Document AI Extract | Reads a photo or PDF of a bill, loan paper or bank statement into draft entries | `read_bill` in [galla/providers/sarvam.py](galla/providers/sarvam.py) |

### Did Prism help?

When Galla can't tell what kind of entry it heard, it asks Prism to choose between udhaar given, payment received, supplier paid, loan repaid, customer return, supplier return and expense. Galla uses the answer only if Prism is at least 95% sure and our own rules read the same kind. Otherwise it asks the shopkeeper. Prism never sets an amount and never saves anything.

We scored the same 186 recordings with and without this step, on the same answers from the other models:

| | Without | With |
|---|---|---|
| Wrong card | 2 | 2 |
| Card fully right | 173 | 173 |
| Question that was not needed | 11 | 11 |
| Fully right, of the 24 new sentences | 14 | 14 |

So far it has not helped. Prism was asked 9 times. It was at least 95% sure twice, and both times our own rules had not read the same kind, so Galla asked. An earlier run, which asked Prism in fewer cases, was also the same both ways: 168 right and 3 wrong. We keep the step because wrong cards did not go up. Every sentence is in the [test report](https://galla-oht34plyjq-el.a.run.app/report).

### The live call

- The app sends the shopkeeper's words to Galla's server, where the usual rules apply. Only a clear "haan" saves an entry. "Hmm" and silence do not
- The agent has one tool, `galla_turn`. It asks the server what to say next and can't send words or amounts of its own. It gets in with a pass made for that one call, which stops working after 10 minutes
- The app plays the agent's voice only when it repeats the server's sentence. If it says anything else, the app stays silent and Bulbul reads the right sentence
- A call lasts at most 3 minutes, and each minute counts in `DAILY_SPEND_LIMIT_RUPEES`. Live calls stop at three quarters of that limit, and the check goes on in the app with the mic, buttons and typing
- To use your own agent, fill in the `VOICE_AGENTS_` lines in `.env`. [docs/voice-agent.md](docs/voice-agent.md) has the settings to copy

Code: [web/src/live.ts](web/src/live.ts), [galla/providers/agent.py](galla/providers/agent.py), and the evening call part of [galla/api/app.py](galla/api/app.py)

### The monthly page

The agent is made once from [cowork/agent.md](cowork/agent.md), the same instructions we use in Cowork, plus a page layout and an
answer as data. It has a sandbox to run code in. It has no connectors and no web search.

- Galla first says that the file has customers' names and goes to Sarvam. Nothing is sent without a yes.
- Galla's own code works out the same totals. It compares them with the agent's data, name by name, and then reads the amounts off the PDF. If one differs, there is no PDF. The shopkeeper sees Galla's totals and is told that the PDF could not be made.
- It writes nothing in the khata. Each shop gets 3 runs a day, and the cost counts in the daily limit. At Sarvam's listed token prices a run is about ₹0.70. Sarvam reported no cost for our runs, and we found no price for the sandbox.
- When a run ends, Galla deletes the file and the session at Sarvam. If the shopkeeper closes the app before that, they are deleted the next time Settings is opened. Galla keeps the PDF only for that day.

What ran on 27 December 2026:

| Run | Result |
|---|---|
| Live app, one demo shop | [This PDF](cowork/sample/galla-hisaab-managed-agents.pdf) in 20 seconds, all totals right |
| 7 test runs of the final agent, demo file and a harder made-up one | 7 of 7 right, in 18 to 28 seconds |
| 4 test runs of the same agent on Sarvam 105B | 1 of 4 right, so we use the platform's default model, `deepseekv4.1-flash-1017` |

The harder file had Hindi and Tamil names, paise, an undone entry and a transfer. Not tried: a real shop's khata, or one with many names.

<img src="docs/managed-agents-hisaab.png" width="300" alt="Settings in the live app: the PDF is ready, with money in 16,000, money out 1,050, left 14,950, udhaar given 4,840, to get 5,140 and to pay 18,000">

### What our Cowork agent made

"Galla hisaab" in Sarvam Cowork, on 27 December 2026. It read the demo shop's khata file and made
[this one-page PDF](cowork/sample/galla-summary-december-2026.pdf) for December. This is the run after we fixed its instructions.

<img src="docs/cowork-galla-hisaab.png" width="360" alt="Galla hisaab in Sarvam Cowork: December 2026, money in 16,000, money out 1,050, left 14,950, udhaar given 4,840, owed to the shop 5,140, shop owes 18,000">

### What Content Studio made

Two how-to videos, each with one file per language. Content Studio dubbed the voice in ten files of each:

| Video | Length | Original, not a dub | Dubbed files |
|---|---|---|---|
| How Galla works | 20 s | [hi.mp4](web/public/howto/hi.mp4) | [bn](web/public/howto/bn.mp4), [en](web/public/howto/en.mp4), [gu](web/public/howto/gu.mp4), [kn](web/public/howto/kn.mp4), [ml](web/public/howto/ml.mp4), [mr](web/public/howto/mr.mp4), [od](web/public/howto/od.mp4), [pa](web/public/howto/pa.mp4), [ta](web/public/howto/ta.mp4), [te](web/public/howto/te.mp4) |
| Fix a wrong amount: "150 nahi 180" | 15 s | [fix-hi.mp4](web/public/howto/fix-hi.mp4) | [bn](web/public/howto/fix-bn.mp4), [en](web/public/howto/fix-en.mp4), [gu](web/public/howto/fix-gu.mp4), [kn](web/public/howto/fix-kn.mp4), [ml](web/public/howto/fix-ml.mp4), [mr](web/public/howto/fix-mr.mp4), [od](web/public/howto/fix-od.mp4), [pa](web/public/howto/fix-pa.mp4), [ta](web/public/howto/fix-ta.mp4), [te](web/public/howto/fix-te.mp4) |

- Bulbul speaks in the two Hindi originals
- We made these with the [Dubbing API](https://docs.sarvam.ai/creative/api/dubbing/overview). The jobs show up in our Content Studio workspace, under Dubbing.
- [content_studio/dubbing_api.py](content_studio/dubbing_api.py) makes the dub. The pictures are screenshots of Galla, and we put the two together ourselves
- In the app: [web/src/screens/howto.tsx](web/src/screens/howto.tsx) plays both in the shopkeeper's language. It opens once when someone starts their own shop, and any time from Settings, "Galla kaise chalta hai"

![Our dubbing jobs in the Content Studio workspace, under Dubbing](docs/content-studio-dubs.png)

We never use Sarvam Translate for who owes whom. It changed that in several money sentences, so Galla's own sentences are written in advance and only the names and amounts are filled in. Translate is used only to help read a pasted message, and cards still come from the original.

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

`npm run check` runs everything: lint, types, tests, the web build, and every screen opened in Chrome. The Chrome part also writes entries, reads a sample bill and loses the network, as a shopkeeper might. You need Google Chrome installed for the last one. It starts Postgres by itself.

To run only the Python tests, start the database first and leave it running:

```bash
npm run db
```

Then, in a second terminal:

```bash
.venv/Scripts/python -m pytest -q
```

The voice test speaks the 186 sentences in [tests/voice_set.txt](tests/voice_set.txt) to the real Sarvam APIs and holds 10 evening calls. It needs your key and the database running, costs about ₹50 and takes about 7 minutes, or longer on a slow connection. The results go to the [test report](https://galla-oht34plyjq-el.a.run.app/report):

```bash
.venv/Scripts/python -X utf8 scripts/voice_test.py
```

## First-time trials

Send [the three tasks](https://galla-oht34plyjq-el.a.run.app/try) to first-time visitors. For our own checks use [test mode](https://galla-oht34plyjq-el.a.run.app/try?test=1). Mock servers and automated browser checks always mark runs as tests. Each consent opens a fresh demo. Reloading starts over.

Run `.venv/Scripts/python -m galla try-results` against the intended database using the server's `DATABASE_URL`. The command prints Markdown and excludes tests. Review any comments for personal details before publishing. No answers are preselected. Runs are not unique people.

Time runs from the start of a task until the participant submits a verified result or skips it. “Main atak gaya” records the screen even if they continue. Leaving early keeps the current task unfinished.

The page records no video. If filming separately, ask before recording and wait for a clear yes. “Kya main ye video record kar sakta hoon? Ye video main Sarvam hackathon mein bhejunga. Theek hai na?” Consent on the page only covers the demo and its results.

## Not tested yet

- Real shopkeepers' voices and noisy shops. Every language was tested live, but with computer-made speech
- The text in the nine newer languages has not been read by a native speaker
- Amounts typed as words in those nine languages. Spoken amounts arrive as digits; typed words are asked again
- A real phone, Android or iPhone. We tested in Chrome at phone size
- A live call in any language but Hindi, or on a loudspeaker, where Galla may hear itself
- Sarvam 105B really going down. We only pretended it did
- A real 5 minute recording. The whole-day feature was tested live with 34 seconds of computer-made speech
- Handwritten, crumpled or badly lit bills. Document AI was tested live on one clean, computer-made bill
