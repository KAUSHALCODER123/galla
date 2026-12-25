# What is built

Updated with every feature commit. "Done" means it works in the running app and has a test.
"Partly" says what is missing. Unfinished features stay hidden in the app.

## P0

| Feature | State | What is missing |
|---|---|---|
| Set up a shop, demo shop, two ways to start without login | Partly | Call permission, days off, opening cash and first names in setup |
| Speak or type an entry | Partly | Hold to talk, "continue" after 25 seconds |
| Every kind of money entry | Partly | `count_adjustment` at day close |
| Confirm, fix and undo | Partly | Own confirmation for big amounts, fix after saving in one step, "last wala hata do" |
| Ask a question | Partly | Last buying price |
| Payment dates and promises | Partly | Loan instalments, end date for "mat yaad dilao" |
| Tomorrow's plan and shortfall | Partly | Names behind "Aane wala" and "Dene wala", usual daily takings after 7 day closes |
| Evening call | Partly | Works in the app as a live call with Voice Agents, and with buttons when the line is busy. No phone call: that needs a phone number |
| Order list by voice | Done | |
| Fast, stuck and asked-for list | Partly | "Itna mangwa lo", festival note |
| Test report page | Partly | Works at `/report`, without login: 90 spoken sentences and 10 calls. The voices are computer-made. The plan asks for 60 real recordings, and we have none |
| README, live link, video | Partly | Live link, video |

## P1

| Feature | State | What is missing |
|---|---|---|
| Photo of a bill or loan paper | Done | Read live by Document AI. Not tried on a crumpled, handwritten or real bill |
| Bill aur message (example inbox, "Galla ko bhejo") | Partly | A bank statement works as pasted text, not as a PDF. Sharing from another app was tested in Chrome on a laptop, not on an Android phone. The shopkeeper can't choose to keep the original |
| "Paisa kahan gaya?" | Done | |
| One daily tip | Partly | Four of the five rules. "Buying price rose" needs item prices, which we don't save yet |
| Export | Done | CSV |
| Weak connection | Done | |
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
