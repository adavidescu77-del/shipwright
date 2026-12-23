# Build — chat C test-first increment loop

This stage belongs to **chat C**, which has no conversation context from the
planning/design chats. It exists specifically to keep that context bounded.

Before starting, run `brief <dir> --role C` and read `BUILD-HANDOFF.md`,
`SHARED.md`, `CHARTER.md`, `back/CHECKLIST.md`, `back/impl/TESTS.md` and
`front/DECISIONS/index.md`. `item-done` and `tier-approve` are blocked until
`build-ready` created the handoff packet. Do not try to work around this.

The stage is autonomous inside a tier. The user's involvement points are the
boundaries between tiers, so they can test basic functionality before
experimental features are added.

## One item at a time
`status` shows the current tier and the next un-done `C-xx`. For that item:

1. **Focused research.** Research how to implement this specific item and how
   to test it. Do not research the whole project again.
2. **Tests first.** Write tests under `back/impl/tests/` before implementation
   exists. Register them in `back/impl/TESTS.md`:
   - functional-must — must pass
   - functional-should — should pass
   - grading — measured metrics (speed, size, efficiency) with targets
3. **Implement** under `back/impl/src/`.
4. **Run the tests.** Fix failures. Measure the grading targets.
5. **Log** in `back/impl/LOG.md`:
   ```
   ## C-01 | pass
   - research: what you looked up for this item before coding
   - tests: T-01 pass; G-01 150ms
   - test-command: python -m unittest tests/test_c01.py
   - test-output: back/impl/tests/output/c01.txt
   - test-digest: sha256:<64 hex characters>
   - notes: what changed
   ```
   The `research:` line is mandatory. Save the raw test output at `test-output:`
   and record its SHA-256 in `test-digest:`. The engine verifies the file and
   digest but does not run the command; it cannot prove execution.
6. Mark done: `python -S scripts/engine.py item-done <dir> --id C-01`.
   The engine refuses if there is no `pass` block with a research note.

Repeat for the next item in the tier.

## Tier gates — the human checkpoints
Tiers come from SCRUTINY: T1 foundation, T2 must, T3 should, T4 could, T5 risky.
When every item in the current tier is done:

1. Stop. Tell the user exactly what was built in this tier and how it was tested.
2. Run the read-only adversarial pass:
   `python -S scripts/engine.py adversarial <dir> --tier T-x`
   It writes attempts and raw output to `back/impl/verify/T-x-adversarial.md`.
3. Open a fresh-context verify mode: `brief <dir> --role V`, then
   `verify <dir> --tier T-x --test-command "<cmd>" --test-output <path>`.
   This writes `VERIFY.md` with attempts, digest and tested/not-tested lists.
   **Behavior change:** `tier-approve` refuses without both reports.
4. Ask them to try it themselves.
5. Only after they approve, run:
   `python -S scripts/engine.py tier-approve <dir> --by <name>`

The engine records the approver in `FIRST-VERSION.md` later. Do not proceed to
the next tier without this step. This is the whole point of the skill.

## If something changes
- New feature idea during implementation → `reopen-brain --track back --why "..."`
  and run the loop again for that idea.
- A test reveals a checklist item was mis-specified → amend SCRUTINY/CHECKLIST
  with a note in EVENTS.md, or reopen back to SCRUTINY via `reopen-brain`.
- Never silently rewrite tests to make them pass. If a target was unrealistic,
  record why and get the user's agreement.

## Finishing
When all tiers are approved, back is DONE. When front is also DONE (mockup
finished), run `python -S scripts/engine.py finish <dir>` to write
`FIRST-VERSION.md` summarizing what was built and which user test gates passed.
