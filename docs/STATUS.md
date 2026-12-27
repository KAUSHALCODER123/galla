# What is built

Updated with every feature commit. "Done" means it works in the running app and has a test.
"Partly" says what is missing. Unfinished features stay hidden in the app.

## P0

| Feature | State | What is missing |
|---|---|---|
| Set up a shop, demo shop, two ways to start without login | Done | |
| Speak or type an entry | Done | One recording is at most 28 seconds. Then Galla says so and the next press goes on |
| Every kind of money entry | Done | At closing time Galla offers to write the cash difference only when today's sales were also told. Otherwise the difference may just be sales |
| Confirm, fix and undo | Done | |
| Ask a question | Done | The last buying price is known only for goods whose price was spoken or read from a bill |
| Payment dates and promises | Done | Monthly and weekly instalments, at most 60. If the number of instalments is not known, only the next one is written |
| Tomorrow's plan and shortfall | Done | |
| Evening call | Partly | Works in the app as a live call with Voice Agents, and with buttons when the line is busy. No phone call: that needs a phone number |
| Order list by voice | Done | |
| Fast, stuck and asked-for list | Done | "Itna mangwa lijiye" needs a last quantity. The festival dates are typed in up to the end of 2027 |
| Test report page | Partly | Works at `/report`, without login: 186 spoken sentences and 10 calls. Last published run, 26 Dec: 173 right, 11 needless questions, 0 missed, 2 wrong cards, nothing saved without a yes, and a card about 0.6 seconds after the speech ends. We had already worked on 162 of the sentences. Of the 24 new ones, 14 were right. Both wrong cards were in the new set. One is fixed since, the other (goods sent back also noted as expired stock) is not. The voices are computer-made. The plan asks for 60 real recordings, and we have none yet. The 75 sentences to read are in `tests/real_voice_set.txt`, `scripts/real_voices.py` scores them, and a section for them on `/report` stays hidden until then |
| README, live link, video | Done | The [demo video](https://galla-oht34plyjq-el.a.run.app/howto/demo.mp4) is 89 seconds, filmed on the live app. Its closing-time check is the one with the mic button, because the live call had used up its share of the day's spending limit |

## P1

| Feature | State | What is missing |
|---|---|---|
| Photo of a bill or loan paper | Done | Read live by Document AI. Not tried on a crumpled, handwritten or real bill |
| Bill aur message (example inbox, "Galla ko bhejo") | Done | Messages in eight Indian languages made the right card, [Punjabi and Odia often did not](#which-messages-become-a-card). A bank statement works as pasted text or as a PDF. The PDF was tried live on one made-up statement, not on a real bank's. Sharing from another app was tested in Chrome on a laptop, not on an Android phone |
| "Paisa kahan gaya?" | Done | |
| One daily tip | Done | "Buying price rose" needs two priced arrivals of the same item in the same unit |
| Keep the original bill | Done | Off unless asked for. At most 30 files of 5 MB for one shop |
| Export | Done | CSV |
| Weak connection | Done | A note is kept on the phone and sent by itself later. If the app is opened with no network, it only says so and waits |
| Shopkeeper calls Galla | Not started | Needs a phone number |
| Order list on WhatsApp | Done | Opens WhatsApp with the list filled in. Not tried on a real phone |
| "Roz call karo": time, days, pause, stop, past calls | Done | Rings only while the app is open. Tested in Chrome on a laptop, not on a phone |
| Play the original voice note | Done | Off until turned on in Settings. Whole-day recordings and spoken answers to questions are not kept. It plays from a person's page, so an expense or a sale with no name can't be played back |
| Parchi: a receipt picture to share | Done | Not tried on a real phone's share menu |

## Asked for on top of the PRD

| Feature | State |
|---|---|
| Hindi and nine more Indian languages: speaking, card, voice reply, parchi | Done. Tested live with computer-made speech, not by native speakers. Galla's own sentences are written in advance, because Sarvam Translate changed who owed whom |
| "Apni bhasha mein padhein": a pasted message in the shopkeeper's language, only to be read | Done. Ten made-up messages tried live, [results below](#reading-a-message-in-your-own-language). Not read by native speakers |
| A one-page summary of the month for the accountant or bank, through Sarvam Cowork | Yes. Our agent "Galla hisaab" made it in Cowork on 27 December, from the demo shop's khata file. The first run missed the daily sales, then we fixed its instructions. Our own code gets the same totals from that file. It has not been run on a real shop's khata, or on a file with a corrected entry in it. [How it works](cowork.md#galla-hisaab-one-page-for-the-accountant-or-bank) |
| The same page from a button in Settings, with Sarvam Managed Agents | Yes. On 27 December it ran on the live app with a demo shop, in 20 seconds, and all totals were right. Not tried with a real shop's khata, or with many names. "Sarvam is down" and "a number differs" were tested with a stand-in, not on the live app. [What ran](../README.md#the-monthly-page) |
| Bills from email become cards, through Sarvam Cowork | Partly. The MCP server at `/mcp`, its key in Settings and its limits work and are tested. Not run in Cowork yet: on 27 December it connected and read the list of tools. It now waits for Sarvam's security review, and no agent has used it. [Steps and one test](cowork.md) |
| Long end-of-day recording (Dictate) | Done. Tested live in Hindi and Tamil with computer-made speech of up to 34 seconds, not a full 5 minutes |
| Token Factory backup model (Gemma 4) | Done. Read the same 30 live test sentences right as Sarvam 105B. A real 105B outage was not seen, only simulated |
| Voice Agents: the evening check as a live call | Done. Tested live in Hindi with computer-made speech: "haan" saves, "nahi", "hmm" and silence do not. Not tested with a real person, on a phone, on a loudspeaker, in a noisy shop or in the other languages |
| Content Studio: how-to video dubbed from Hindi into ten languages | Done, through the Dubbing API. Each dub was turned back into text and says ₹500, the right name and the right word for yes. Not heard by native speakers, not tried on an iPhone |
| Content Studio: a 15-second video on fixing a wrong amount, "150 nahi 180", dubbed into the same ten languages | Done, through the Dubbing API. Each dub was turned back into text and says "not 150, 180" and the right word for yes. Telugu needed three tries. Not heard by native speakers |

## Sarvam products and where they are used

All of these ran live with the real key.

| Product | File | Test |
|---|---|---|
| Saaras v4 | `transcribe` in `galla/providers/sarvam.py` | `tests/test_languages.py`, voice test |
| Sarvam 105B | `understand`, `read_message` in `galla/providers/sarvam.py` | `tests/test_sarvam.py`, `tests/test_message.py`, `scripts/try_messages.py`, voice test |
| Token Factory (Gemma 4) | `understand` in `galla/providers/sarvam.py`, only as a backup | `tests/test_sarvam.py` |
| Sarvam Prism | `movements` and `entry_types` in `galla/providers/sarvam.py`, weighed in `galla/understand/second_opinion.py` | `tests/test_sarvam.py`, `tests/test_desk.py` |
| Bulbul v4 Flash | `speak` in `galla/providers/sarvam.py` | `tests/test_sarvam.py` |
| Dictate | `split_day` in `galla/providers/sarvam.py` | `tests/test_day.py` |
| Document AI Extract | `read_bill` in `galla/providers/sarvam.py` | `tests/test_bill.py` |
| Voice Agents | `galla/providers/agent.py`, `web/src/live.ts` | `tests/test_live_call.py` |
| Sarvam Translate | `translate` in `galla/providers/sarvam.py`, checked by `galla/understand/reading.py` | `tests/test_reading.py`, `scripts/try_translate.py` |
| Sarvam Managed Agents | `galla/providers/month_agent.py`, checked by `galla/month.py` and `galla/core/month.py` | `tests/test_month.py`, `tests/mobile-flow.mjs`, and one run on the live app |
| Sarvam Cowork, "Galla hisaab" | `cowork/agent.md`, shown in Settings by `MonthGuide` in `web/src/screens/settings.tsx` | `tests/test_cowork_sample.py`, `tests/mobile-flow.mjs`, run in Cowork by hand |
| Sarvam Cowork, email bills | `galla/api/mcp.py`, not run in Cowork yet | `tests/test_mcp.py` |
| Content Studio (Dubbing API) | `content_studio/dubbing_api.py`, `web/public/howto/` | Each dub was turned back into text and checked by hand |

## Which messages become a card

On 26 December 2026 we sent 30 made-up messages to the real Sarvam 105B, twice: an electricity bill, an EMI and money
received by UPI, in ten Indian languages. "Yes" means one card with the right amount and the right last date.

| Language | Electricity bill | EMI | UPI received |
|---|---|---|---|
| Hindi, Marathi, Tamil, Telugu, Kannada, Malayalam, Bengali | yes | yes | yes |
| Gujarati | yes | yes. In one run it asked for the date | yes |
| Punjabi | asks for the date | no card | yes |
| Odia | asks for the date | yes in one run, no card in the other | yes |

- Each run got 26 of 30 right. No card had a wrong amount or a wrong date.
- What we fixed: a Tamil bill for ₹1,840 gave "Is message mein likhne layak paisa nahi mila". Sarvam had read it
  correctly, but our code did not know that `ரூ.` means rupees. It now knows the printed word for rupees in every
  language Galla has. The same code reads photos of bills.
- The Kannada EMI also gave no card. Sarvam wrote "Rs. 4,250" where the message had `ರೂ. 4,250`, and our check wanted
  the same letters. It now compares the figure.
- The check also became stricter. Before, "250" passed when the message said "4,250". Now it must be the whole figure,
  and not a part of a date or an account number.
- Not fixed: in Punjabi and Odia, Sarvam often gave the year as 2024 where the message said 2027, or left out or
  misspelled the company's name. Galla does not use what is not in the message, so it asks for the date or makes no card.
- Not tested: real messages from real companies.

Run it again with `python -m scripts.try_messages --words`. It costs about ₹1 and does not use the live app's daily limit.

## How fast it is

Measured on the live link on 26 December 2026, in Chrome at phone size, with the network slowed to 4 Mbps and 100 ms.
The voice is computer-made. "Before" is the middle of 3 entries. "After" is two runs of 3 entries each.

| Step | Before | After |
|---|---|---|
| First load | 1.6 s | 1.1 s |
| Downloaded on the first load | 722 KB | 199 KB |
| End of speech to the card | 1.9 s | 0.9 s and 1.4 s |
| End of speech to Galla's voice | 2.1 s | 1.3 s |
| Tap on haan to saved | 0.3 s | 0.4 s and 0.9 s |

- "Haan" did not get faster. The server takes about 0.1 s for it in both versions. The rest is the network and the phone.
- With so few entries the numbers jump. The slowest card took 3.9 s before and 1.9 s after.
- Most of the wait for a card is Sarvam: about 0.4 s to hear and 0.6 s to understand.
- What we changed: scripts and styles are compressed and kept by the browser. The card shows without loading the
  screen again. Its voice is made while the card is on its way, and sent as MP3. Connections to Sarvam stay open.
- One recording took 32 seconds to come back in a test. Now, if hearing or understanding takes over 2 seconds, Galla asks
  once more and the first answer wins. The second request counts in the daily limit.
- Not fixed: after a quiet time the server sleeps, and the next visitor waits 5 to 7 seconds. Keeping one server on would
  cost about $10 to 15 a month, by estimate. Kaushal decided against it on 27 December 2026.
- Not measured: a real phone on a real mobile network.

## The full walk through the app

On 26 December 2026 an AI model (GPT-6.3 Astra) used every screen at phone size with a pretend Sarvam, and fixed what got
in the way. We checked its changes. `tests/mobile-flow.mjs` repeats the main ones with every `npm run check`.

- The worst one: a new entry waited behind an older bill, so "haan" could save the bill. Now the new card comes first.
- The mic bar could cover a card's buttons. Now the card moves above it.
- A message that could not be read lost its text. Now the text stays.
- The khata forgot the search after opening a person. Now it remembers the search and the place.
- Also fixed: buttons that worked while a spoken reply was being read, no word that a bill's photo was kept, an offline
  warning that stayed too long, and double taps on the whole-day mic.
- Not fixed: when the daily limit is reached, the bill screen says only that it can't read bills now.

## The live app's daily limit

The live app stops calling Sarvam when the day's estimated cost reaches `DAILY_SPEND_LIMIT_RUPEES`. The day starts at
3 AM. The limit is one number for all visitors together, and each visitor also has limits for each hour.

- On 26 December 2026 it reached ₹100, and bills and messages could not be read until we raised it. The app said
  "Bill abhi nahi padha ja raha". Most of the money went on our own checks and filming on the live link.
- The limit on the live app is now ₹500. Without the setting it is ₹100.
- Voice notes sent while the limit is reached wait on the phone. Typed sentences are read by our own rules.
- To check: the Cloud Run logs say `daily limit` when it is reached. The table `api_spend` holds the total for each day,
  not what it was spent on.
- To change: `gcloud run services update galla --region asia-south1 --update-env-vars DAILY_SPEND_LIMIT_RUPEES=500`
- Tests use a mock and refuse a database that is not local. Voice tests and filming must run on a local server.

## The dubbed videos in Content Studio

We made these with the Dubbing API. The jobs show up in our Content Studio workspace, under Dubbing.

![Our dubbing jobs in the Content Studio workspace, under Dubbing](content-studio-dubs.png)

## Reading a message in your own language

On 26 December 2026 we sent ten made-up messages to the real Sarvam Translate for five kinds of reader.
"Shown" means every amount, date, month and weekday in the translation was the same as in the message.

| Message | Hinglish | Hindi | Tamil | Bengali | Marathi |
|---|---|---|---|---|---|
| EMI due | shown | shown | shown | shown | shown |
| Money received by UPI | shown | shown | shown | shown | shown |
| Money sent by UPI | shown | shown | shown | shown | shown |
| Electricity bill | shown | shown | shown | shown | shown |
| Supplier's bill | shown | shown | shown | shown | shown |
| Low balance | shown | shown | shown | shown | shown |
| Loan offer with a link (the link is cut out) | shown | shown | shown | shown | shown |
| EMI missed | shown | shown | shown | shown | shown |
| Rent, written in Marathi | shown | shown | shown | shown | same language |
| Supplier's bill, written in Tamil | shown | shown | same language | shown | shown |

- The first run hid nine correct translations and one wrong one. The nine were our mistakes: we took "may apply" for the
  month May, and did not know Bengali date endings such as 5ই. Both are fixed, and the table is the last run.
- The wrong one was Tamil to Hinglish. "3 January 2027" came back as "every year by 3 January", and the check hid it.
  Hinglish shops now get such messages in Hindi letters from `sarvam-translate:v1`. English messages still come in
  Hinglish, from `mayura:v1`, because `sarvam-translate:v1` cannot write Hindi in English letters.
- A second reviewer (another AI model) then found wrong translations the check would have shown: "tomorrow" turned into
  "today", "fifty rupees" into "sixty rupees", and an EMI and a fee that changed places. All three are now hidden, and
  each is a test. A message with its amount written in words is never shown translated.
- The check compares amounts and dates in their order, other numbers, weekdays, and words such as "tomorrow". It cannot
  tell if other words changed, such as "paid" and "not paid". That is why the original stays above the translation, and why cards never come from it.
- Not tested: real messages from real banks, the other six languages, and native speakers reading the results.

Run it again with `python -m scripts.try_translate --words`.
