---
name: shipwright
description: Take an idea all the way to a first working version, with the user involved at every decision. Use when the user describes a project, app, bot, tool, site, game or system to build, asks to plan/scope/design/spec/architect/roadmap it, or wants to resume or change an existing project plan. Use even when they never say "plan". Skip trivial questions and small fixes to existing code.
---
# Shipwright — two tracks, three chats, verify mode

Context-window management: chats A/B/C share only the project folder; write down what another chat needs. Never skip phases or implement before the build handoff; only user approval opens the next gate.

Terms: BRAIN/RESEARCH = Discovery (ideas/evidence); SCRUTINY = Design & planning; IMPL = Build; adversarial/V = Independent QA; T-x = increments; tier-approve = increment sign-off. Tokens/files unchanged.

## Chat roles

- **Chat A** starts the project, owns back/features and shared charter/records; runs `open-front` after its first brainstorm batch.
- **Chat B** starts then, owns front/interface only, never writes back/; user may alternate A/B.
- **Chat C** starts only when both tracks converged and A/B wrote handoffs; test-first implementation, no prior context.
- **Verify mode V** is bounded, read-only, not a fourth chat: reads CHECKLIST.md, TESTS.md, BUILD-HANDOFF.md and the impl diff; writes `back/impl/verify/T-x-VERIFY.md` and root `VERIFY.md`; never executes the recorded command.

## First action in any chat

Run `python -S scripts/engine.py status <dir>` (init with `... init <dir> --title "..."` if no state.json; `commands` prints the full list), then `... brief <dir> --role A|B|C|V`. Load only listed files and the phase reference; never another chat's transcript or the whole project.

## Shared-folder contract

- `CHARTER.md` — what/why/how in the user's words; any chat may append.
- `SHARED.md` — decisions, constraints, impacts, open questions, handoffs: record id, track, kind, status, `why:` line; write with `note <dir> --track back|front --kind ... --text "..." --why "..."`; `close-note` closes open records.
- `EVENTS.md` — append-only engine log; `state.json` — engine-owned, never hand-edit; `BUILD-HANDOFF.md` — generated packet for chat C, read first.

A and B must each write a decision and a handoff record before `build-ready`; `item-done`/`tier-approve` stay blocked until that packet exists.

`build-ready` enforces: `ui` (C-xx feature → D-xx / button / screen), `contract` (data/API shape + example → `back/DESIGN.md`), `term` (canonical word, banned synonyms, exact `copy:`), `killed` (ruled-out idea + reason, or `K: none - ...`), `gate` (per tier, UI/state to test), `decision`/`handoff` (one per track), `constraint`/`impact` (cross-track ledger).

Record env once: `env <dir> --key path|command|version|tool|url|note --text "..."`; `path`, `command`, `version` mandatory before chat C. A hands off killed ideas before `open-front` lets B start.

## Intake gate — before BRAIN

Fill `## Intake` in `CHARTER.md`: problem, who, workaround, success metric, constraint, fixed axis (time/budget/scope), not-build-if. Run `intake-done <dir>`; BRAIN is blocked until then. If the honest answer is "do not build", run `no-go <dir> --why "..."` to write `NO-GO.md` and close the project.

## Back design artifact

Before back `scrutiny-done`, write `back/DESIGN.md`: with any item `ui:` or a `contract` record it needs non-goals, 3–5 NFRs, architecture sketch, fenced data/API contract with example and 2–3 ADRs; otherwise a five-line `## Mini-design` is accepted. `BUILD-HANDOFF.md` points chat C at it; contract notes point at `back/DESIGN.md`.

## Records at gates and finish

`tier-approve` writes a gate-review record (artifacts, evidence, risks, decision, conditions, sign-off); on the demo tier also `DEMO-ACCEPTANCE.md` (`--decision accept|conditional|reject`; `reject` does not advance the tier, `conditional` records conditions first). `finish` writes `HANDOVER.md` (how to run, rollback/restore, known limits, what was not built). `RISKS.md`/`DEFECTS.md` are optional parsed ledgers. `build-ready` scans `SHARED.md`/`CHARTER.md` for emails, tokens, secret-like values. Use `templates/decision-request.md` for material choices. After `finish`: `demo-log` → `DEMO-LOG.md`; `demo-review` → advisory `DEMO-REVIEW.md` (never decides scope); `next-version --from <demo> --why "..."` archives demo files and reopens both tracks; `improve`/`improve-close` (`M-xxx`); `incident`/`postmortem` (`INCIDENTS/INC-xxx.md`). Formats in `references/artifacts.md`.

## Phase graph

- back (A then C): BRAIN ↔ RESEARCH → SCRUTINY → IMPL → DONE
- front (B): BRAIN ↔ RESEARCH → SCRUTINY → DESIGN → MOCKUP → DONE

BRAIN diverges, RESEARCH brings evidence; loop until a cycle changes nothing. SCRUTINY is the pessimistic threat pass; DESIGN settles UI as HTML previews; IMPL is test-first, autonomous inside a tier; the user approves each tier boundary.

## Non-negotiable rules

1. Ask before material decisions; recommend, don't decide. In BRAIN add unprompted ideas.
2. Never call an idea impossible in BRAIN; mark it for research. Only research may kill an idea, with a recorded why. Convergence needs a real cycle 1 (≥5 ideas, ≥3 buckets), a research effect for every kept idea and zero delta; zero-idea cycles are logged suspicious. Exception: `converge <dir> --track <T> --force --why "..."` (reason in EVENTS.md and state.json).
3. Never implement before tests and recorded implementation research; never cross a tier without the user testing it and `tier-approve --by <name>`. `deps:` are real: unknown ids/cycles refused at scrutiny, `item-done` refuses unfinished deps. LOG.md `pass` blocks carry `test-command:`, `test-output:`, `test-digest:`; the engine verifies the output file and digest but never runs recorded commands — evidence integrity, not proof of execution. `tier-approve` also needs a passing `adversarial <dir>` report and current-tier `back/impl/verify/T-x-VERIFY.md` from verify mode V (`brief <dir> --role V`, `verify <dir> --tier T-x --test-command <cmd> --test-output <path>`); a `Result: FAIL` block blocks approval.
4. UI choices are isolated visual previews, not mockup edits. Ask the user's involvement level and record every choice.
5. The engine owns state and IDs. Write artifacts; drive transitions only with engine commands.
6. Check `status` and `brief` at the start of every chat and before phase changes.
7. Reply in the user's language.

## References (load on phase entry only)
- `references/parallel.md` (chat contract), `walkthrough.md` (phase graph), `brainstorm-research.md` (discovery), `scrutiny.md` (design & planning)
- `references/ui-design.md` (UI decisions), `implementation.md` (chat C loop), `verify.md` (verify mode V), `artifacts.md` (formats)
