# Command reference

This file mirrors the output of `python -S scripts/engine.py commands`
(Shipwright 1.0.0). `commands` needs no project folder and takes no arguments —
the AI can copy the list straight into chat. Update this file whenever
`COMMANDS_TEXT` in `scripts/engine.py` changes.

---

# Shipwright — all engine commands

Usage: `python -S scripts/engine.py <command> <dir> [flags]` (only `commands` and `selftest` take no `<dir>`).

## Orientation
- `init <dir> [--title "..."]` — create the workspace (idempotent)
- `status <dir> [--track back|front|both]` — phase, cycle, tier and next-step text per track
- `brief <dir> --role A|B|C|V` — list the files that role must load, with byte cost
- `commands` — print this pre-established list

## Discovery (BRAIN <-> RESEARCH)
- `brain-done <dir> --track back|front` — close a BRAIN pass (needs a `- brain pass: cycle N` marker)
- `research-done <dir> --track back|front` — close a RESEARCH pass and compute the cycle delta
- `converge <dir> --track back|front [--force --why "..."]` — BRAIN -> SCRUTINY (delta 0, or forced with a recorded reason)
- `reopen-brain <dir> --track back|front --why "..."` — jump back to a fresh BRAIN cycle
- `note <dir> --track back|front|system --kind <kind> --text "..." --why "..."` — add a SHARED.md record; kinds: decision, constraint, impact, ui, contract, term, killed, gate, open, handoff
- `close-note <dir> --id S-xxx [--track back|front|system] [--why "..."]` — close an open SHARED.md record
- `env <dir> --key path|command|version|tool|url|note --text "..."` — record an environment fact once

## Intake
- `intake-done <dir>` — accept the filled `## Intake` in CHARTER.md; unlocks BRAIN
- `no-go <dir> --why "..."` — write NO-GO.md and close the project without building

## Design and planning (SCRUTINY, DESIGN, MOCKUP)
- `scrutiny-done <dir> --track back|front` — SCRUTINY -> IMPL (back) or DESIGN (front)
- `open-front <dir>` — let chat B start (needs chat A's first brainstorm, a shared record and killed-idea handoff)
- `build-ready <dir>` — enforce every cross-track contract and write BUILD-HANDOFF.md for chat C
- `design-done <dir>` — DESIGN -> MOCKUP (all decisions locked)
- `mockup-done <dir>` — MOCKUP -> DONE (needs front/MOCKUP/index.html)
- `reopen-decision <dir> --id D-xx [--why "..."]` — unlock a UI decision

## Build and verify (chat C, verify mode V)
- `item-done <dir> --id C-xx` — mark a checklist item done (needs a passing LOG.md block with test evidence and a research note)
- `adversarial <dir> [--tier T-x]` — read-only counterexample pass; writes back/impl/verify/T-x-adversarial.md
- `verify <dir> --tier T-x --test-command CMD --test-output FILE` — verify mode V writes back/impl/verify/T-x-VERIFY.md
- `tier-approve <dir> --by NAME [--decision accept|conditional|reject]` — approve the current tier (reject blocks demo sign-off)
- `finish <dir>` — both tracks DONE -> FIRST-VERSION.md and HANDOVER.md
- `check <dir> [--track back|front|both]` — validate state and artifacts; writes VERIFICATION.md

## After the first version
- `demo-log <dir> --demo <slug> --subject C-xx|I-xx|general --kind used|unused|friction|defect|new-idea --note "..." [--count N]` — append a DEMO-LOG.md observation
- `demo-review <dir> --demo <slug>` — summarize DEMO-LOG.md into advisory DEMO-REVIEW.md
- `improve <dir> --from L-xxx --text "..." --why "..."` — track a demo observation as improvement M-xxx
- `improve-close <dir> --id M-xxx --resolution "..."` — close a tracked improvement
- `incident <dir> --title "..." --impact "..." --why "..."` — open a bounded post-demo incident (INCIDENTS/INC-xxx.md)
- `postmortem <dir> --id INC-xxx --cause "..." --actions "..."` — write a postmortem and close the incident
- `next-version <dir> --from <demo-slug> --why "..."` — archive the demo and reopen both tracks

## Development
- `selftest` — built-in regression suite
