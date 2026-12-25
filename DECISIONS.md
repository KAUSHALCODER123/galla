# Decisions that differ from the plan

| Date | What | Why | What we gave up |
|---|---|---|---|
| 26 Dec 2026 | The app's text in nine languages is written in advance, not translated by Sarvam Translate while the app runs | In live tests Translate reversed debts, such as "Ramesh owes you" becoming "Ramesh borrowed" | Adding a language needs a file and a check, not a setting |
| 26 Dec 2026 | In those nine languages an amount is read only from digits | Saaras always writes digits, and a half-known number word could give a wrong amount | Amounts typed as words are asked again |
| 26 Dec 2026 | A name in a bank message that is not in the khata makes no card | It is most likely a sale or an expense, and guessing would write a wrong entry | The shopkeeper says it aloud if it matters |
| 26 Dec 2026 | Kannada "ಹೂಂ" and a hummed "हं" no longer count as a yes | "Hmm" is not a yes, and the first Kannada dub taught people to say it | Someone who says ಹೂಂ is asked once more |
| 26 Dec 2026 | The demo shop opens with ₹6,000 counted and skips the how-to video | The first screen should answer the main question at once. Real shops still count their own cash | Demo visitors find the video in Settings |
| 26 Dec 2026 | On a live call the app, not the voice agent, passes the shopkeeper's words to the server | Sarvam's dashboard does not offer the transcript to a tool during a call, and a model could change the words | A phone call will need another way to get the words |
| 26 Dec 2026 | The app waits 0.9 seconds after each answer on a live call | Sarvam sometimes sends one answer twice, and the second "haan" would have answered the next question | Each reply comes a little later |
| 26 Dec 2026 | Voice notes are kept in Postgres, and only for a sentence spoken with the mic on the home screen | They are small, private to a shop, and deleted together with it. No second store to secure | Whole-day recordings and spoken answers can't be played back |
| 26 Dec 2026 | The test report shows the score on sentences kept away from the building next to the full score | We fixed bugs using the other sentences, so their score is too kind | The page shows 54% beside 86% |
