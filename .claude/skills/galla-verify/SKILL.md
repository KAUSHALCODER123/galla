---
name: galla-verify
description: Prove that a Galla feature works by driving the running app. Use after changing any screen, route or flow, and before saying it is done.
---

# Proving a Galla feature works

1. `npm run check` passes.
2. `npm run dev`, then open http://localhost:5173 at 360 px wide.
3. Do the "How a user reaches it" step for every feature your change touches and check the proof.
4. Report what you saw, including anything you could not check.

## Feature map

| Feature | How a user reaches it | Proof |
|---|---|---|
| Try the demo | First screen, "Demo dukaan dekho" | Home shows a plan with amounts and at most 3 tasks |
| Set up a shop | First screen, "Apni dukaan banao" | Lands on an empty home that says what to say |
| Say an entry | Type `Ramesh ko dhai hazaar ka saman diya, kal dega` | Card says ₹2,500, Ramesh, and the new balance. The khata has not changed yet |
| Unclear amount | `Ramesh ko do teen sau ka saman diya` | One question, and no save button |
| Same words, two meanings | `Kavita ne 500 diya` when Kavita owes nothing | Asks which one it was |
| Confirm | Tap "Haan, likho" | The balance on the person screen changes once, even after a double tap |
| Undo | Person, an entry, "Hatao" | Both entries stay in history, linked, and the balance is back |
| Shortfall | Home | needed - in hand = gap, and the people named cover it or it says they don't |
| Evening call | Home, "Abhi baat karo" | The section 1 conversation: gap 4,000, then 3,000 after Ramesh pays 1,000 |
| Order list | `cheeni khatam ho rahi hai`, confirm | Cheeni is on the Stock screen |
| Hide amounts | Eye button | No rupee figure is readable on any screen |
| Another shop | Second browser session | None of the first shop's names appear |

## What this does not prove

With `MOCK_SARVAM=true`, voice notes return sample sentences and `understand/rules.py` stands in for
the model. To test real hearing, put a key in `.env`, set `MOCK_SARVAM=false`, and say so in the report.
