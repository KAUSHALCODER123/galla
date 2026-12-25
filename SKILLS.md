# Which skill to use

Project skills are in `.claude/skills/`. The third-party ones are not committed;
`skills-lock.json` pins them and `npx skills@latest install` restores them.

## Ours

| Skill | Use it when |
|---|---|
| `galla-verify` | You changed a feature and need proof that it works in the running app |
| `galla-understanding` | A sentence is misread, or you are adding a phrase, entry type or question |

## From mattpocock/skills

| Skill | Use it when |
|---|---|
| `implement-spec` | Building a slice of the PRD |
| `tdd` | Any change in `core/` or `understand/` |
| `domain-modeling` | A shop word is unclear or used two ways (udhaar, jama, baaki) |
| `codebase-design` | Deciding where something belongs or what an interface hides |
| `improve-codebase-architecture` | After a milestone, to find shallow modules |
| `grilling` | Kaushal wants an idea stress-tested before building |
| `code-review` | Before merging a milestone |

## From cursor/plugins (pstack)

| Skill | Use it when |
|---|---|
| `principle-model-the-domain`, `principle-type-system-discipline` | Shaping types for entries, drafts, dues |
| `principle-boundary-discipline` | Touching routes, webhooks, call tools or Sarvam responses |
| `principle-make-operations-idempotent` | Confirm, webhooks, timer jobs, offline resend |
| `principle-test-behavior-not-implementation` | Writing or changing any test |
| `principle-prove-it-works` | Before saying something is done |
| `blast-radius` | Changing `core/entries.py`, `desk.py` or the schema |
| `correct` | An agent repeats a mistake: turn it into a check |
| `create-verification-skill` | Extending `galla-verify` |
| `typescript-best-practices` | Any `.ts` or `.tsx` change |
| `unslop` | README, video script, posts |
