# Galla: instructions for coding agents

Galla is a voice helper for small Indian shopkeepers. It answers one question:
**"Kal kitna paisa chahiye, kitna hai, aur kya karna hai?"**

The full plan is `docs/PRD.md` (kept out of the public repo; ask Kaushal for it if it is missing).
Which skill to use for which job is in [SKILLS.md](SKILLS.md).

## Rules that must never break

Changing any of these needs Kaushal's yes. The last column is what stops you.

| # | Rule | Enforced by |
|---|---|---|
| 1 | Nothing is saved without a clear yes. Silence, "hmm" and unclear replies are not a yes | `core/reply.py`, `tests/test_desk.py` |
| 2 | Code does all the maths. The model never supplies a number that is spoken or shown | `understand/settle.py` re-reads every amount |
| 3 | Unclear name, amount, direction or date: ask one short question | `understand/settle.py` |
| 4 | Saved entries are never edited or deleted. Mistakes are reversed by a new entry | Postgres trigger in `store/migrations/` |
| 5 | Money is whole paise in integers | `BIGINT` columns, `mypy --strict` |
| 6 | Galla contacts only the shopkeeper, never a customer | no such code path exists; don't add one |
| 7 | One shop never sees another shop's data | `ShopStore` is bound to one `shop_id`; `tests/test_tenancy.py` |
| 8 | Not enough data: say "abhi pata nahi". Never invent a trend, balance or tip | `core/plan.py` returns `None`, not 0 |
| 9 | No loans, ads, selling data, or tax, legal or investment advice | review |
| 10 | Never claim end-to-end encryption | review |
| 11 | Never accuse anyone when cash does not match | wording in `galla/say.py` |
| 12 | Keys stay on the server | `.env` is ignored; only `galla/config.py` reads the environment |

## Where things live

```
galla/core/        Pure rules: amounts, dates, names, entry effects, plan. Standard library only
galla/understand/  Words to draft lines, and the one question to ask next. No database, no network
galla/providers/   Sarvam client and its mock, behind one Protocol
galla/store/       All SQL. ShopStore holds the shop_id so callers can't forget it
galla/say.py       Every sentence Galla says, in Hinglish, Hindi and English
galla/desk.py      propose, answer, confirm, reject, reverse. Every channel goes through here
galla/evening.py   The evening call script, on top of desk
galla/month.py     The monthly page: sends the file, checks the PDF against our own totals
galla/api/         FastAPI routes. Thin: validate, call desk, return
web/               React app (Vite, TypeScript). Talks to the API only through src/api.ts
```

`tests/test_boundaries.py` fails when an import or a SQL call crosses these lines.

## Commands

| Command | What it does |
|---|---|
| `npm run dev` | Postgres, API on :8000 and web on :5173. No keys needed (`MOCK_SARVAM=true`) |
| `npm run check` | Everything CI runs. Must pass before every commit |
| `.venv/Scripts/python -m galla say "Ramesh ko dhai hazaar ka saman diya"` | See how a sentence is understood |

Two checkouts at once: give the second its own ports, or their tests delete each other's databases. Set `GALLA_PG_PORT=54331`,
`GALLA_WALK_PORT=8014` and `DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:54331/galla`, and keep `npm run db` running.

After a change to `cowork/agent.md` or `galla/providers/month_agent.py`, `python -m galla month-agent` updates the agent at Sarvam.
That is the one the live app uses.

On macOS and Linux the Python path is `.venv/bin/python`.

## How to work

1. Build thin slices that run end to end. Keep the app runnable after each one.
2. Changing behaviour in `core/` or `understand/`: write the failing test row first.
3. A new sentence that Galla gets wrong becomes a row in `tests/test_sentences.py`.
4. Changed a decision from the plan? Add one line to `DECISIONS.md`: what, why, what you gave up.
   Big new idea? Put it in `IDEAS.md` and carry on with the plan.
5. The live Sarvam docs win over this repo: https://docs.sarvam.ai/llms.txt.
   Do not use `saaras:v3`, `sarvam-30b`, `sarvam-m` or `/speech-to-text-translate`.
6. Say what you did not test. The mock proves our code, not Sarvam's behaviour.
7. Do not spend the live app's daily limit. Tests use the mock. Voice tests, filming and repeated checks
   run on a local server with its own database. On the live link, do one short check after a deploy.

Judge every idea with one question: *does this take pressure off a busy shopkeeper, or give them one more thing to do?*
