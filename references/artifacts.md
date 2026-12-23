# Artifact formats the engine parses

## Terminology — company labels for existing tokens

These labels are prose only. Commands, filenames, record kinds and state tokens
stay unchanged so `scripts/engine.py` and its 179 self-tests keep working.
Use the label in conversation and in human-facing headings; keep the token when
you run a command, write a record kind, or name a file.

| Token in code or files | Use in conversation and docs | Blueprint idea |
|---|---|---|
| `Intake`, `intake-done`, `no-go` | Intake / no-go decision | G0 |
| `BRAIN` | Discovery — ideation | G1 |
| `RESEARCH` | Discovery — evidence review | G1 |
| `IDEAS.md` | Discovery idea ledger | discovery artifact |
| `RESEARCH.md` | Evidence log | discovery artifact |
| `SCRUTINY` (back) | Design and delivery planning | G2 + G3 merged |
| `SCRUTINY.md` | Risk assessment and ordering rationale | design artifact |
| `CHECKLIST.md` | Delivery checklist / definition of done | G3 DoD |
| `DESIGN.md`, front `DESIGN` | Solution design / UX decision gate | G2 |
| `MOCKUP`, `mockup-done` | Interface prototype | G2 artifact |
| `build-ready`, `BUILD-HANDOFF.md` | Build handoff / mobilization | G3 exit |
| `IMPL`, `item-done` | Build (test-first) | Build |
| `adversarial`, `verify`, mode `V` | Independent QA (evidence review) | Verify |
| `T1`–`T5`, `tier-approve` | Delivery increments / increment sign-off | G4-lite |
| `finish`, `FIRST-VERSION.md` | First-version delivery and handover | handover |
| `check`, `VERIFICATION.md` | Final verification report | evidence bundle |
| `CHARTER.md` | Client / project brief | client brief |
| `SHARED.md` | Decision and contract register | decision log + contracts |
| `EVENTS.md` | Event log / provenance trail | decision log |
| `term` records | Glossary | glossary |
| `killed` records | Rejected options | options log |
| `gate` records | Increment test conditions | DoD |
| `ui` records | Feature-to-interface links | UX handoff |
| `env` records | Environment register | mobilization |
| `constraint` / `impact` records | Constraints / cross-track impacts | constraints and dependencies |
| Chat A / back track | Product-engineering workstream | delivery role |
| Chat B / front track | UX workstream | design role |
| Chat C | Build agent | engineer role |
| Mode V | QA reviewer, read-only | verifier role |

Do not call `CHECKLIST.md` a backlog (no task graph, owner or estimates).
Do not call `tier-approve` client acceptance (no UAT pack or release sign-off).
Do not call `finish` launch or release (no cutover, rollback or hypercare).

The engine reads these files with exact line shapes. Keep the prefixes intact.
Indented example lines in the templates are ignored — unindent when you write
real entries.

## CHARTER.md — shared what/why/how

Contains a fixed `## Intake` section with one line per field:

```
## Intake
- problem: <the problem>
- who: <who has it>
- workaround: <how they cope today>
- success-metric: <how we know it worked>
- constraint: <hard limits>
- fixed-axis: <time / budget / scope>
- not-build-if: <what would make us not build this>
```

`intake-done` refuses placeholders and unlocks BRAIN. `no-go <dir> --why "..."`
writes `NO-GO.md`, sets the project closed, and blocks further phase transitions.

```
# NO-GO — <title>
Date: ...
Reason: ...
## Intake on record
...
```

The rest of CHARTER.md is free markdown: what/why/how and the user's words.

## <track>/IDEAS.md
```
## I-001 | sure | short title
- claim: what the idea actually is
- added: cycle 1
- source: brainstorm / research / user / assistant
- why: why it matters
- status: open | kept | killed | parked
```
Bucket must be one of `sure`, `like`, `dont`, `unsure`, `unthought`.
Status changes are made by research, with the reason appended after the state.

Each brainstorm pass also appends one unindented marker line, even if it found
no new idea:

```
- brain pass: cycle 1
```

`brain-done` refuses to advance without the marker for the current cycle.

## <track>/RESEARCH.md
```
## R-001 | cycle 1 | topic
- question: what we needed to learn
- findings: what we found
- sources: links or references
- effects:
  - I-002 -> killed (reason)
  - I-001 -> kept (reason)
- new: I-005, I-006
```
Effect verbs: `kept`, `killed`, `parked`, `reopened`. Cycle number must match the
engine's current cycle for that track.

Convergence is hardened: cycle 1 must contain at least five ideas spanning at
least three buckets, and every idea marked `kept` must have a `kept` effect in
RESEARCH.md. A cycle with zero new ideas and zero effects is appended to
EVENTS.md as `SUSPICIOUS zero-idea cycle N`.

## <track>/SCRUTINY.md
Free markdown, but must contain `- confirmed: <name>` (not `pending`) before
`scrutiny-done` is accepted.

## <track>/CHECKLIST.md
```
## T1 | foundation
- C-01 | description | done_when: checkable condition | deps: - | tests: T-01, G-01 | ui: D-01 button
```
Tiers are `T1` foundation, `T2` must, `T3` should, `T4` could, `T5` risky.
Only `## T1 | foundation` style headings are parsed.

`deps:` is enforced. It may contain one or more `C-xx` ids or `-`. The engine
rejects unknown dependencies and dependency cycles at `scrutiny-done`;
`item-done` refuses an item while any declared dependency is unfinished;
`status` lists blocked items as `C-xx <- C-yy`. Preserve the line shape above.

## back/DESIGN.md — risk-proportional design
````markdown
## Non-goals
- ...
## NFRs (3-5)
- ...
## Architecture sketch
...
## Data / API contract
```text
example: {"id": 1, "text": "hi"}
```
## ADRs (2-3)
### ADR-01 | local store | accepted
- decision: ...
- why: ...
- alternative: ...
````
When any back checklist item declares `ui:` or SHARED.md has a `contract`
record, the full design is required: at least one non-goal, 3–5 NFRs,
architecture sketch, fenced data/API contract with an example payload, and
2–3 ADRs. Otherwise a `## Mini-design` with five bullets is accepted.
`scrutiny-done` and `build-ready` check it. Contract notes in SHARED.md must
point at `back/DESIGN.md`.

## back/impl/TESTS.md
```
- T-01 | C-01 | functional-must | observable condition
- T-02 | C-01 | functional-should | observable condition
- G-01 | C-01 | grading | metric: what/how | target: number
```

## back/impl/LOG.md
```
## C-01 | pass
- research: what was looked up before coding this item
- tests: T-01 pass; G-01 150ms
- test-command: python -m unittest tests/test_c01.py
- test-output: back/impl/tests/output/c01.txt
- test-digest: sha256:<64 hex characters>
- notes: what changed
```
`item-done` only accepts an item whose log block says `pass`, has a `research:`
note, and carries `test-command:`, `test-output:` and `test-digest:`. The engine
reads the raw output file inside the project, requires it to be non-empty and
verifies its SHA-256 against the recorded digest. It does **not** execute the
command and therefore proves evidence integrity, not that the command ran.
Never write a digest without the real raw output file.
Running `check` writes `VERIFICATION.md` at the project root with the PASS/FAIL
result, so the final check leaves proof on disk.

**Behavior change — adversarial gate.** Before `tier-approve`, run
`adversarial <dir> [--tier T-x]`. It is read-only with respect to implementation
and writes `back/impl/verify/T-x-adversarial.md` containing attempts, raw output
and `Result: PASS|FAIL`. `tier-approve` refuses without a passing report for the
current tier.

## Tier VERIFY.md — independent verifier mode V
Verify mode is bounded and read-only. It reads `back/CHECKLIST.md`,
`back/impl/TESTS.md`, `BUILD-HANDOFF.md` and the implementation diff. Run:
```
python -S scripts/engine.py verify <dir> --tier T1 \
  --test-command "<command the verifier ran>" \
  --test-output back/impl/tests/output/T1.txt
```
`verify` writes `back/impl/verify/T1-VERIFY.md` and copies the latest result to
root `VERIFY.md`. The tier file contains the test command, raw output excerpt
and SHA-256 digest, the implementation diff manifest, one counterexample block
per `done_when` with named probes, and explicit `## Tested` / `## Not tested`
lists. A probe returns `not disproven` or `FALSIFIED`; `Result: PASS` needs no
FALSIFIED probe. `tier-approve` reads the current tier file and refuses if it is
missing or failed. The engine does not execute the test command; it checks
evidence consistency only.

## Gate review, handover and optional ledgers

- `tier-approve` writes `back/impl/verify/T-x-gate-review.md` with artifacts,
  evidence, risks, decision, conditions and sign-off.
- `finish` writes `HANDOVER.md` (how to run, rollback/restore, known limits,
  what was not built) alongside `FIRST-VERSION.md`.
- `RISKS.md` and `DEFECTS.md` are optional. When present, lines are parsed as
  `- R-01 | risk text ...` and `- DF-01 | defect text ...`. A present file with
  no valid lines fails `check`.
- Before `build-ready`, `SHARED.md` and `CHARTER.md` are scanned for emails,
  token-like strings and secret assignments; any hit blocks the handoff.
- `templates/decision-request.md` is the decision-request template (options,
  trade-offs, recommendation, needed-by, consequence of delay, chosen/by/date).

## SHARED.md — the only memory chats A/B/C share
```
- S-001 | back | decision | closed | local JSON store
  - why: no cloud allowed; chat C needs to know the storage choice
```
Track is `back`, `front` or `system`; kind is `decision`, `constraint`,
`impact`, `ui`, `contract`, `term`, `killed`, `gate`, `open` or `handoff`;
status is `open` or `closed`. Every record needs a `why:` line.

- `ui`: `C-01 needs D-04 ask button`
- `contract`: `data: note{id,text,date} | example: {id:1,text:hi,date:2026-12-21}`
  or `api: recall(q) | example: recall('why') -> [note]`
- `term`: `term: decision | avoid: memory, entry | copy: Decision`.
  Both `avoid:` and a non-empty `copy:` are mandatory. `note --kind term`
  rejects a record without them, and `build-ready`/`check` reject a shared
  glossary term whose `copy:` string is missing or blank. `copy:` is the exact
  wording chats must use, so an empty value leaves the glossary undefined.
- `killed`: `K: I-002 - licensing cost` or `K: none - no ideas ruled out`
- `gate`: `gate: T1 | C-01 | UI: D-04 ask button` or
  `gate: T2 | C-02 | UI: none (CLI test)`
- `open`: unresolved question; close it with `close-note`

The `## Environment` section of SHARED.md is written with
`env <dir> --key path|command|version|tool|url|note --text "..."`. Lines look
like `- path: project in <dir>; code in back/impl/src`. Paths, command and
version are mandatory before `build-ready`. Use `note`, `close-note`, `open-front`, `brief --role` and
`build-ready`; never hand-write `state.json`. Chat B cannot start until chat A
wrote a shared record, and chat C cannot implement until both tracks wrote a
decision and a handoff record. `brief` reports the byte cost of each role's
context so the chat split can be measured, not just asserted.

## front/DECISIONS/index.md
```
## D-01 | color-palette | visual | high | open
- file: DECISIONS/01-color-palette.md
- previews: PREVIEWS/palette-a.html, PREVIEWS/palette-b.html
- chosen: dark
- confirmed: Alex
```
Kinds: `visual` or `text`. Levels: `high`, `medium`, `low`, `delegate`.
States: `open` or `locked`. `design-done` requires all locked, at least one
visual decision, and `chosen:` + `confirmed:` on each.

## Demo loop — after the first version

The demo loop starts only after `finish` wrote `FIRST-VERSION.md`. It never
changes scope by itself; only a recorded decision request does.

- Kept ideas in `<track>/IDEAS.md` carry `- target: demo-1 | future`. `demo-1`
  means "in the first demo"; `future` means "a later version". `build-ready`
  requires a target on every kept idea.
- Back checklist items carry `| demo: 1 |` (in demo 1) or `| demo: later |`.
  `build-ready` requires one of the two on every back item and at least one
  `demo: 1`. The highest tier holding a `demo: 1` item is the demo sign-off tier.
- `build-ready` writes `DEMO-SCOPE.md` with sections `## Demo 1 checklist`,
  `## Demo 1 ideas`, `## Future checklist`, `## Future ideas` and `## Rule`.
  `check` fails if `build_ready` is set and this file is missing.
- `tier-approve` on the demo tier adds `Demo: 1` to the gate review and records
  `DEMO 1 SIGN-OFF` in `EVENTS.md`. `finish` copies the demo 1 and future scope
  into `FIRST-VERSION.md` and notes demo feedback in `HANDOVER.md`.

### DEMO-LOG.md
Append one observation with
`demo-log <dir> --demo 1 --subject C-01|I-xx|general --kind <kind> [--count N] --note "..."`.
Kinds: `used`, `unused`, `friction`, `defect`, `new-idea`. Entries look like
`## L-001 | C-01 | used | count: 12 | note: memory recall`. `count` is optional
and must be an integer; notes are redaction-scanned. Subjects must be `C-xx`,
`I-xx` or `general`; `parse_demo_log` flags unknown ids at `check`.

### DEMO-REVIEW.md
`demo-review <dir> --demo 1` summarizes `DEMO-LOG.md` into sections
`## Most used`, `## Unused`, `## Friction and defects`, `## New ideas` and
`## Recommendations`. It is advisory only: it never decides scope.

### NEXT-VERSION.md
`next-version <dir> --from <demo> --why "..."` requires `FIRST-VERSION.md` and
`DEMO-REVIEW.md`. It copies `DEMO-SCOPE.md`, `DEMO-LOG.md` and `DEMO-REVIEW.md`
into `history/demo-<slug>/`, increments `version`, deletes `BUILD-HANDOFF.md`,
resets both tracks to BRAIN at cycle +1 and writes `NEXT-VERSION.md` with the
source demo, reason, archived paths, future scope and new ideas from the log.

### DEMO-ACCEPTANCE.md
`tier-approve <dir> --by <name> [--decision accept|conditional|reject]` writes
`DEMO-ACCEPTANCE.md` when the approved tier is the demo tier. The record has
`## Evidence`, `## Tested`, `## Defect disposition`, `## Decision` and
`## Sign-off`. The decision line is `ACCEPTED`, `CONDITIONAL` or `REJECTED`.
`reject` writes the record, logs `DEMO 1 REJECTED` in `EVENTS.md` and does not
advance the tier. `conditional` advances the tier and adds a `## Conditions`
section. `finish` copies the decision into `FIRST-VERSION.md` and `HANDOVER.md`;
`check` blocks if a demo tier was approved without this record or if the
record says `REJECTED`.

### IMPROVEMENTS.md
`improve <dir> --from L-xxx --text "..." --why "..."` turns a demo-log entry
into a tracked `M-xxx` item. Each line is
`## M-001 | source: L-002 | subject: C-02 | kind: unused | status: open`
followed by `- text:` and `- why:`. `improve-close <dir> --id M-001
--resolution "..."` sets status `closed` and records the resolution.
`next-version` lists open items in `NEXT-VERSION.md`. `check` validates the
file when present. This ledger does not change scope by itself; decisions still
require a recorded decision request.

### INCIDENTS/INC-xxx.md and postmortems
`incident <dir> --title "..." --impact "..." --why "..."` requires
`FIRST-VERSION.md` and writes `INCIDENTS/INC-001.md` with date, impact, status,
workaround, owner, next update, a timeline and a link to `DEMO-ACCEPTANCE.md`.
`postmortem <dir> --id INC-001 --cause "..." --actions "..."` writes
`INC-001-postmortem.md` with `## Cause`, `## Actions` and `## Lessons`, and sets
the incident status to `closed`. This is operate-lite only: no SLOs, monitoring
or service reviews. `check` validates required fields and sections;
`next-version` lists open incidents in `NEXT-VERSION.md`.
