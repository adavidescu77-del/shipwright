# Three chats, one folder — the shared-memory contract

## Folder layout
Root: `CHARTER.md`, `SHARED.md`, `EVENTS.md`, `state.json`, `BUILD-HANDOFF.md`, `FIRST-VERSION.md`, `VERIFICATION.md`. `back/`: IDEAS.md, RESEARCH.md, SCRUTINY.md, CHECKLIST.md, impl/*; `front/`: the same four + DECISIONS/*, PREVIEWS/*, MOCKUP/*.

## Context management rules
1. `brief <dir> --role A|B|C` lists that role's files and byte cost; load only those plus the phase reference (after `status <dir>`).
2. Never assume the other chat knows what you discussed; write anything it needs in `SHARED.md` with a `note` and `why:` line.
3. Never read or copy another chat's transcript here; the shared files are the durable memory.
4. `CHARTER.md` may be appended by any chat, never erased.
5. Cross-track impact: if a front decision changes a backend feature, record an `impact` note, `close-note` once resolved, reopen the back track if needed; symmetric for back discoveries affecting UI. UI case: A puts `ui: D-xx <control>` on the checklist item and writes `note --kind ui` naming the C-xx feature; B reads `brief --role B`, checks `front/DECISIONS/index.md`, adds missing decisions, writes its own `ui` note; `build-ready` blocks if a declared UI was never shared.

## The full cross-chat contract set
`build-ready` also requires:
1. **Contracts** — `note --kind contract` with `data: <fields> | example: <tiny payload>` or `api: <call> | example: <input/output>` from both tracks; storage and expectations must match.
2. **Glossary** — `note --kind term` with `term: <canonical> | avoid: <synonyms> | copy: <exact UI string>`; `avoid:` and non-empty `copy:` are mandatory.
3. **Killed ideas** — `note --kind killed` with `K: I-xxx - reason` or `K: none - reason`. Chat A hands these off before `open-front`, chat B before the build. Nothing ruled out may be reintroduced.
4. **Tier test gates** — `note --kind gate` with `gate: T1 | C-01 | UI: D-01 button` or `gate: T2 | C-02 | UI: none (CLI test)`. Every tier with items needs a gate saying what must exist for the user to test it.
5. **Environment** — `env --key path|command|version|tool|url|note --text "..."`; at least path, command and version, so chat C never re-derives them.
6. `open-front` needs A's brainstorm and a shared record; `build-ready` needs both tracks converged and a decision plus handoff from each.

## Starting chat C
Never ask "what did we decide earlier?" Read `brief <dir> --role C`, `BUILD-HANDOFF.md`, `SHARED.md`, `CHARTER.md`, `back/CHECKLIST.md`, `back/impl/TESTS.md` and `front/DECISIONS/index.md`, then follow `references/implementation.md`.
