# Architecture

Shipwright is three things: an agent contract (`SKILL.md` + `references/`), a
deterministic engine (`scripts/engine.py`), and a project folder that holds all
state. This document explains how they fit together and what the engine will
and will not do.

## Components

```mermaid
flowchart LR
    subgraph Host["AI host (WorkBuddy, OpenCode)"]
        A["Chat A<br/>back track"]
        B["Chat B<br/>front track"]
        C["Chat C<br/>implementation"]
        V["Verify mode V<br/>read-only"]
    end
    S["SKILL.md + references/"]
    E["scripts/engine.py"]
    P[("Project folder<br/>CHARTER.md, SHARED.md,<br/>state.json, back/, front/")]
    Host -- "reads on phase entry" --> S
    Host -- "engine commands" --> E
    E -- "gates, ids, state" --> P
    A --> P
    B --> P
    C --> P
    V --> P
```

- **The host AI writes markdown artifacts** (ideas, research notes, checklists,
  code, tests, reports) inside the project folder.
- **The engine owns state and ids.** It never writes prose for the AI, and the
  AI never hand-edits `state.json`.
- **`brief <dir> --role A|B|C|V`** lists exactly the files a role must load and
  their byte cost. Chats never read another chat's transcript; the folder is the
  shared memory.

## Two tracks, one folder

- **back (features):** `BRAIN ↔ RESEARCH → SCRUTINY → IMPL → DONE`
- **front (interface):** `BRAIN ↔ RESEARCH → SCRUTINY → DESIGN → MOCKUP → DONE`

```mermaid
stateDiagram-v2
    [*] --> BRAIN
    BRAIN --> RESEARCH: brain-done (needs a brain-pass marker)
    RESEARCH --> BRAIN: research-done (cycle delta computed)
    BRAIN --> SCRUTINY: converge (delta 0, or --force --why)
    SCRUTINY --> IMPL: scrutiny-done (back)
    SCRUTINY --> DESIGN: scrutiny-done (front)
    DESIGN --> MOCKUP: design-done (all D-xx locked)
    MOCKUP --> DONE: mockup-done (MOCKUP/index.html exists)
    IMPL --> DONE: last tier approved
    DONE --> BRAIN: reopen-brain --why
```

- **BRAIN** diverges: ideas are never called impossible.
- **RESEARCH** brings evidence, kills or confirms ideas with a recorded reason,
  and computes the cycle delta (`new`, `changed`, `total`).
- **`converge`** opens SCRUTINY only when a whole cycle changed nothing
  (`delta == 0`), or with `--force --why "..."` (recorded in `EVENTS.md` and
  `state.json`).
- **SCRUTINY** produces the risk-ordered five-tier checklist
  (`T1` foundation, `T2` must, `T3` should, `T4` could, `T5` risky) with
  measurable `done_when` conditions and test ids.
- **IMPL** is autonomous inside a tier but stops at every tier boundary for the
  user's `tier-approve --by <name>`.

## The project folder is the memory

| File | Written by | Purpose |
|---|---|---|
| `CHARTER.md` | chats (append-only) | what / why / how in the user's words, plus the `## Intake` section |
| `SHARED.md` | chats via `note` | decisions, constraints, impacts, UI links, contracts, glossary terms, killed ideas, tier gates, open questions, handoffs (`S-xxx`) |
| `EVENTS.md` | engine | append-only log of every transition and record |
| `state.json` | engine | phases, cycles, deltas, tiers, checklist items, approvals — never hand-edit |
| `BUILD-HANDOFF.md` | `build-ready` | the packet chat C reads first |
| `back/DESIGN.md` | chat A | non-goals, NFRs, architecture sketch, data/API contract, ADRs (or a five-line mini-design) |
| `back/IDEAS.md`, `RESEARCH.md`, `SCRUTINY.md`, `CHECKLIST.md` | chat A | back-track working documents |
| `back/impl/LOG.md`, `TESTS.md`, `src/`, `tests/`, `verify/` | chat C + V | test-first log, test index, code, tier verification reports |
| `front/IDEAS.md`, `RESEARCH.md`, `SCRUTINY.md`, `CHECKLIST.md` | chat B | front-track working documents |
| `front/DECISIONS/index.md`, `PREVIEWS/`, `MOCKUP/` | chat B | one record per UI decision, isolated HTML previews, assembled mockup |
| `FIRST-VERSION.md`, `HANDOVER.md` | `finish` | what exists, how to run it, rollback, known limits, what was not built |
| `VERIFICATION.md` | `check` | latest consistency check |
| `DEMO-LOG.md`, `DEMO-REVIEW.md`, `IMPROVEMENTS.md`, `INCIDENTS/`, `NEXT-VERSION.md`, `DEMO-ACCEPTANCE.md`, `NO-GO.md` | post-first-version commands | demo loop, tracked improvements, incidents and postmortems, demo sign-off, closed projects |

### `SHARED.md` record kinds

`note <dir> --track back|front|system --kind <kind> --text "..." --why "..."`

| Kind | Holds | Enforced at |
|---|---|---|
| `decision` | a choice with its reason | `build-ready` (one per track) |
| `handoff` | what the next chat needs | `build-ready` (one per track) |
| `constraint` | a hard limit both tracks must respect | `build-ready` |
| `impact` | a cross-track consequence; closed with `close-note` | `build-ready` (no open records) |
| `ui` | links a `C-xx` feature to a `D-xx` decision, button or screen | `build-ready` |
| `contract` | `data: <fields> \| example: <payload>` or `api: <call> \| example: <io>` | `build-ready` |
| `term` | canonical word, banned synonyms, exact `copy:` string | `build-ready` |
| `killed` | `K: I-xxx - reason` or `K: none - reason` | `open-front`, `build-ready` |
| `gate` | what must exist for the user to test a tier | `build-ready` |
| `open` | an unresolved question; `close-note` closes it | `build-ready` (none open) |

## Gates: what the engine refuses

Every command prints `OK: ...` on success and `BLOCKED: ...` / `ERROR: ...`
with a non-zero exit code when a gate is unmet. The main gates:

| Gate | Requires |
|---|---|
| `intake-done` | all seven intake fields in `CHARTER.md` |
| `brain-done` | a `- brain pass: cycle N` marker for the current cycle |
| `converge` | zero delta, or `--force --why` with a non-empty reason |
| `open-front` | chat A finished its first brainstorm, wrote a shared record, and handed off killed ideas |
| `build-ready` | both tracks converged; decision + handoff per track; `ui`/`contract`/`term`/`killed`/`gate` records; no open records; environment facts (`path`, `command`, `version`); secret scan of `SHARED.md`/`CHARTER.md` |
| `item-done` | a passing `LOG.md` block with `research:` note and test evidence (`test-command`, `test-output`, `test-digest`); dependencies finished |
| `adversarial` | a read-only counterexample pass per tier, written to `back/impl/verify/T-x-adversarial.md` |
| `verify` | all tier items done; test output file exists and its digest is recorded; writes `T-x-VERIFY.md` |
| `tier-approve` | adversarial report passes, `T-x-VERIFY.md` passes, `--by <name>` given; on the demo tier also writes `DEMO-ACCEPTANCE.md` (`accept` / `conditional` / `reject`) |
| `finish` | both tracks `DONE`; writes `FIRST-VERSION.md` and `HANDOVER.md` |
| `check` | validates state and artifacts against each other; writes `VERIFICATION.md` |

## Evidence model

The engine checks **evidence integrity**, not execution:

- A `LOG.md` pass block records the test command, the output file and its
  SHA-256 digest. `item-done` verifies the file exists and the digest matches;
  it never runs the recorded command.
- Verify mode V is read-only: it reads `CHECKLIST.md`, `TESTS.md`,
  `BUILD-HANDOFF.md` and the implementation diff, then writes
  `back/impl/verify/T-x-VERIFY.md` (and the latest copy in `VERIFY.md`). A
  `Result: FAIL` block blocks tier approval.
- The adversarial pass runs counterexample probes and writes its attempts, raw
  output and a `Result: PASS|FAIL` line; a failed or incomplete report blocks
  `tier-approve`.
- `build-ready` scans `SHARED.md` and `CHARTER.md` for emails, tokens and
  secret-like values; `demo-log` rejects notes that look like secrets.

## Non-linear moves

Reopening is normal and always recorded:

- `reopen-brain <dir> --track back|front --why "..."` — fresh BRAIN cycle.
- `reopen-decision <dir> --id D-xx --why "..."` — unlock a UI decision even
  from `MOCKUP` or `DONE`.
- `next-version <dir> --from <demo> --why "..."` — archive the demo under
  `history/demo-N/`, carry open improvements and incidents, reopen both tracks.
- `no-go <dir> --why "..."` — close the project without building; writes
  `NO-GO.md`.
- `improve` / `improve-close` track demo observations as `M-xxx`; `incident` /
  `postmortem` record bounded post-demo incidents as `INC-xxx`.

## Roles and context slices

`brief <dir> --role A|B|C|V` prints the files a role must load (from
`ROLE_FILES` in `engine.py`) and their byte cost:

| Role | Files in the slice |
|---|---|
| A | `SKILL.md`, `walkthrough.md`, `brainstorm-research.md`, `scrutiny.md`, `parallel.md` |
| B | `SKILL.md`, `brainstorm-research.md`, `scrutiny.md`, `ui-design.md`, `parallel.md` |
| C | `SKILL.md`, `implementation.md` |
| V | `SKILL.md`, `verify.md` |

`references/artifacts.md` (all file formats) is in no slice, so it can hold
detail without costing role context. The self-test enforces a byte bound on the
role A brief (≤ 18,000 B).

## Extension points

To add or change an engine command:

1. Add or update the `cmd_<name>` function in `scripts/engine.py`.
2. Register the subcommand in `build_parser()` and the `fns` dispatch table.
3. Add it to `COMMANDS_TEXT` — the self-test fails if a subcommand is missing.
4. Add self-test checks for the success path and at least one refusal path.
5. Update the matching `references/*.md` file and `docs/COMMANDS.md`.

## Repository files

| Path | Role |
|---|---|
| `SKILL.md` | entry point the host loads; frontmatter `name` + `description` |
| `references/` | phase guides and artifact formats, loaded on demand |
| `scripts/engine.py` | state machine, gates, 33 commands, 236 self-test checks |
| `scripts/build.py` | deterministic `.skill` package builder |
| `templates/decision-request.md` | template for material choices |
| `examples/quickstart/` | a real project folder after the first ten minutes |
| `docs/` | this guide, the command reference, and the landing page |
