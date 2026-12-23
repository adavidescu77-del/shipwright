# Discovery — ideas and evidence

Chat A runs back, chat B front. After the **first** brainstorm batch, A writes a `decision` or `handoff` note in `SHARED.md` (`note <dir> --track back --kind decision|handoff --text "..." --why "..."`) and runs `open-front <dir>` so B starts context-free; `why:` is mandatory — B has no context.

## BRAIN — optimistic divergence

Talk, do not interrogate. Start from the user's words. Five buckets: **sure** (want for certain), **like** (would like), **dont** (definitely not), **unsure** (not sure), **unthought** (you suggest).

Append new ideas to `<track>/IDEAS.md` (`I-xxx` id, bucket, claim, `added: cycle N`, source, why, `status: open`; format in `artifacts.md`), plus unindented `- brain pass: cycle N` even with no new idea; `brain-done` refuses without it (a silent cycle is recorded). Offer unprompted ideas (`source: assistant` / `unthought`). Recommend when they hesitate, never as `sure` unless they say so. Light feasibility only: "unverified — needs research", never "impossible". Ask which ideas the next research covers, then `brain-done <dir> --track <t>`.

## RESEARCH — realistic convergence

Research techniques, prior work, competing features, features others lack: feasibility, cost, licensing, platform limits, maintenance burden. Write `<track>/RESEARCH.md` entries: question, findings, concrete sources, `effects:` (`- I-002 -> killed (reason)`; kept/killed/parked/reopened), `new:`. Apply status changes in `IDEAS.md` too; a killed idea keeps its line with `status: killed` and reason. Report what died, was born, stays uncertain, then `research-done <dir> --track <t>`.

## The loop and convergence

Each cycle's **delta** = added ideas + effects. delta > 0 returns to BRAIN; delta = 0 allows `converge <dir> --track <t>` → SCRUTINY. Cycle 1 needs ≥5 ideas across 3 buckets; every `kept` idea needs a `kept` effect. Zero-change cycles are logged `SUSPICIOUS zero-idea cycle N`. Never force convergence by writing fewer ideas — the loop exists to be real.

Exception: `converge <dir> --track <t> --force --why "..."`; the engine needs a real reason and writes `FORCED convergence` with it to `EVENTS.md` and `state.json`. Use it only for an honest narrow first slice, never to skip research. A wrong assumption found later → `reopen-brain --why ...` opens a fresh cycle.
