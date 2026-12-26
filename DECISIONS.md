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
| 26 Dec 2026 | The test report shows the score on sentences kept away from the building next to the full score | We fixed bugs using the other sentences, so their score is too kind | The page shows 67% beside 88%, and says the first two new sets scored 54% |
| 26 Dec 2026 | Fixing a saved entry is read by plain code first, and only for sentences with no word left over | A wrong guess would offer to change the khata. "Sunita nahi aayi" must not look like a wrong name | An unusual way of asking for a fix gets "say it like this" instead of a card |
| 26 Dec 2026 | When several entries match a fix, each gets its own card, newest first, at most three | A no moves on to the next, so there is no list to read | An older fourth match needs the Fix button on the person's page |
| 26 Dec 2026 | A big amount (₹10,000 or more, and 5 times the shop's usual entry) is said again on its card, without a second yes | Every card already gets its own yes, and one more tap for each large bill would tire a wholesaler. The plan said "or"; for a shop with ₹50 entries that would warn at ₹250 | A shopkeeper who doesn't look can still say yes to a wrong large amount, and undo it later |
