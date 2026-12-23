# Quickstart example — Bookmark keeper

This folder is a real project folder produced by the engine after the first
ten minutes with **chat A** (the back track). Nothing here is mocked.

What happened, in order:

1. `init` created the workspace — `CHARTER.md`, `SHARED.md`, `EVENTS.md`,
   `state.json`, `back/`, `front/`.
2. `CHARTER.md` was filled in: the seven intake answers.
3. `intake-done` accepted the intake and unlocked BRAIN.
4. Chat A brainstormed six ideas into `back/IDEAS.md` — one in each bucket
   (`sure`, `like`, `dont`, `unsure`, `unthought`) plus one more — and closed
   the pass with the `- brain pass: cycle 1` marker.
5. `brain-done --track back` moved the back track from BRAIN to RESEARCH.
6. `check` confirmed that state and artifacts are consistent
   (`VERIFICATION.md`).

## Reproduce it

```bash
python -S scripts/engine.py init my-project --title "Bookmark keeper"
# fill the ## Intake section of my-project/CHARTER.md, then:
python -S scripts/engine.py intake-done my-project
# write ideas to my-project/back/IDEAS.md and append: - brain pass: cycle 1
python -S scripts/engine.py brain-done my-project --track back
python -S scripts/engine.py status my-project
python -S scripts/engine.py check my-project
```

## What `status` prints next

```text
=== SHIPWRIGHT: Bookmark keeper ===
  intake: True | no-go: False
  back  RESEARCH  cycle 1 | delta None | converged False
  front BRAIN     cycle 1 | delta None | converged False

--- BACK ---
PHASE RESEARCH — REALISTIC CONVERGENCE (cycle 1)
Goal: find what actually works, and what nobody in the room has thought of.
...
```

`status` prints the exact next step for each track. From here chat A writes
`back/RESEARCH.md` (evidence, kills, new ideas) and runs `research-done`,
returning to BRAIN for the next cycle. Chat B starts only after chat A's
first brainstorm, with `open-front`.

## Things to try (from the repository root)

```bash
python -S scripts/engine.py commands                              # all 33 commands
python -S scripts/engine.py brief examples/quickstart/bookmark-keeper --role A
python -S scripts/engine.py status examples/quickstart/bookmark-keeper
python -S scripts/engine.py check examples/quickstart/bookmark-keeper
```

Copy the `bookmark-keeper` folder somewhere writable before continuing the
flow, so the example in the repository stays as it is.
