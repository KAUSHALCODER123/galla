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
| Test report page | Partly | Works at `/report`, without login: 162 spoken sentences and 10 calls. Last published run: 146 right, 13 needless questions, 1 missed, 2 wrong cards, nothing saved without a yes, and a card about 0.6 seconds after the speech ends. Of the 24 sentences written last, 14 were right before we fixed anything for them. A later run on 26 Dec got 157 right, 4 needless questions, 0 missed and 1 wrong. We have since fixed that one, and we do not publish the run because by then we had worked on all of its sentences. The voices are computer-made. The plan asks for 60 real recordings, and we have none yet. The 75 sentences to read are in `tests/real_voice_set.txt`, `scripts/real_voices.py` scores them, and a section for them on `/report` stays hidden until then |
| README, live link, video | Done | The [demo video](https://galla-oht34plyjq-el.a.run.app/howto/demo.mp4) is 89 seconds, filmed on the live app. Its closing-time check is the one with the mic button, because the live call had used up its share of the day's spending limit |

## P1

| Feature | State | What is missing |
|---|---|---|
| Photo of a bill or loan paper | Done | Read live by Document AI. Not tried on a crumpled, handwritten or real bill |
| Bill aur message (example inbox, "Galla ko bhejo") | Done | A bank statement works as pasted text or as a PDF. The PDF was tried live on one made-up statement, not on a real bank's. Sharing from another app was tested in Chrome on a laptop, not on an Android phone |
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
| Hindi and nine more Indian languages: speaking, card, voice reply, parchi | Done. Tested live with computer-made speech, not by native speakers. Sarvam Translate was tried and left out because it changed who owed whom |
| Long end-of-day recording (Dictate) | Done. Tested live in Hindi and Tamil with computer-made speech of up to 34 seconds, not a full 5 minutes |
| Token Factory backup model (Gemma 4) | Done. Read the same 30 live test sentences right as Sarvam 105B. A real 105B outage was not seen, only simulated |
| Voice Agents: the evening check as a live call | Done. Tested live in Hindi with computer-made speech: "haan" saves, "nahi", "hmm" and silence do not. Not tested with a real person, on a phone, on a loudspeaker, in a noisy shop or in the other languages |
| Content Studio: how-to video dubbed from Hindi into ten languages | Done, through the Dubbing API. Each dub was turned back into text and says ₹500, the right name and the right word for yes. Not heard by native speakers, not tried on an iPhone |

## Sarvam products and where they are used

All of these ran live with the real key.

| Product | File | Test |
|---|---|---|
| Saaras v4 | `transcribe` in `galla/providers/sarvam.py` | `tests/test_languages.py`, voice test |
| Sarvam 105B | `understand`, `read_message` in `galla/providers/sarvam.py` | `tests/test_sarvam.py`, voice test |
| Token Factory (Gemma 4) | `understand` in `galla/providers/sarvam.py`, only as a backup | `tests/test_sarvam.py` |
| Sarvam Prism | `movements` in `galla/providers/sarvam.py`, weighed in `galla/understand/second_opinion.py` | `tests/test_sarvam.py`, `tests/test_desk.py` |
| Bulbul v4 Flash | `speak` in `galla/providers/sarvam.py` | `tests/test_sarvam.py` |
| Dictate | `split_day` in `galla/providers/sarvam.py` | `tests/test_day.py` |
| Document AI Extract | `read_bill` in `galla/providers/sarvam.py` | `tests/test_bill.py` |
| Voice Agents | `galla/providers/agent.py`, `web/src/live.ts` | `tests/test_live_call.py` |
| Content Studio (Dubbing API) | `scripts/dub_howto.py`, `web/public/howto/` | Each dub was turned back into text and checked by hand |
