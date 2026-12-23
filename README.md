# Shipwright

**An AI project workflow that takes an idea all the way to a first working version — with you in the loop at every decision.**

[![CI](https://github.com/adavidescu77-del/shipwright/actions/workflows/ci.yml/badge.svg)](https://github.com/adavidescu77-del/shipwright/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)

Landing page: **https://adavidescu77-del.github.io/shipwright/**

Shipwright is an agent skill for WorkBuddy, OpenCode and other hosts that load
`SKILL.md` skills. It turns one long chat into a small studio: bounded chats for
discovery, design, build and verification that share a **project folder on disk**
instead of a conversation transcript.

It prevents two common failure modes:

- an AI picks one interpretation of your idea and starts building, leaving you
  with something you did not ask for;
- a single chat grows until it forgets what was already decided.

A small deterministic engine (`scripts/engine.py`, Python standard library only)
owns phase state and gates; the AI writes the markdown artifacts. The engine
refuses to advance a track while a gate is unmet, so the process is enforced,
not just suggested.

![Shipwright engine demo: commands, status and selftest in a terminal](docs/assets/demo.gif)

`commands` prints the full command list, `status` prints the next step for each
track, `selftest` runs the 236 built-in checks.

## How it works

```mermaid
flowchart LR
    I["Intake<br/>CHARTER.md"] --> B["BRAIN<br/>optimistic"]
    B <--> R["RESEARCH<br/>evidence"]
    R --> S["SCRUTINY<br/>threats"]
    S --> BK["back: IMPL<br/>tier-gated"]
    S --> FR["front: DESIGN → MOCKUP"]
    BK --> D["DONE"]
    FR --> D
    D --> F["FIRST-VERSION.md<br/>+ HANDOVER.md"]
```

- **back (features):** `BRAIN ↔ RESEARCH → SCRUTINY → IMPL → DONE`
- **front (interface):** `BRAIN ↔ RESEARCH → SCRUTINY → DESIGN → MOCKUP → DONE`
- After the first version: `demo-log → demo-review → next-version` (plus
  `improve` and `incident`/`postmortem` ledgers).

| Role | Who | Owns | Starts when |
|---|---|---|---|
| **Chat A** | user + AI | Discovery and planning for the **back** track, `CHARTER.md`, `SHARED.md` | project start |
| **Chat B** | user + AI | the **front** track only: UI decisions, previews, mockup | after chat A's first brainstorm (`open-front`) |
| **Chat C** | AI, no prior context | test-first **implementation** of the back checklist | after both tracks converge and hand off (`build-ready`) |
| **Verify mode V** | AI, read-only | independent verification report per tier | during `IMPL` |

The chats never share a transcript. Everything another chat needs — decisions,
data/API contracts, glossary terms, killed ideas, tier gates, environment facts —
is written to `SHARED.md` with a `why:` line and read from disk.

## Quick start

**Requirements:** Python 3.10+ (standard library only, no `pip install`).

**1. Install** — copy this folder into your host's skills directory:

| Host | Destination |
|---|---|
| WorkBuddy (user) | `~/.workbuddy-ai/skills/shipwright/` |
| WorkBuddy (project) | `<project>/.workbuddy-ai/skills/shipwright/` |
| OpenCode | `~/.config/opencode/skills/shipwright/` |

```bash
git clone https://github.com/adavidescu77-del/shipwright.git
cp -r shipwright ~/.workbuddy-ai/skills/shipwright     # WorkBuddy
# or
cp -r shipwright ~/.config/opencode/skills/shipwright  # OpenCode
```

Windows PowerShell:

```powershell
git clone https://github.com/adavidescu77-del/shipwright.git
Copy-Item -Recurse shipwright "$env:USERPROFILE\.workbuddy-ai\skills\shipwright"
```

Prefer a file? Download `shipwright-1.0.0.skill` from
[Releases](https://github.com/adavidescu77-del/shipwright/releases/latest) and
unzip it as `~/.workbuddy-ai/skills/shipwright/` (or the OpenCode equivalent).

**2. Use it** — open a chat and describe the project you want to build. The
skill triggers on project ideas, plans, specs, roadmaps and existing plans.
Or drive the engine yourself from the skill folder:

```bash
python -S scripts/engine.py init my-project --title "My project"
python -S scripts/engine.py status my-project
python -S scripts/engine.py commands
```

`status` prints the phase of each track and the exact next step. `commands`
prints the complete, pre-established list of all 33 engine commands with their
flags and effects. A real project folder after the first ten minutes with chat A
lives in [examples/quickstart](examples/quickstart/).

## Command surface

`python -S scripts/engine.py commands` is the authoritative list (grouped and
copy-paste friendly). The groups:

- **Orientation** — `init`, `status`, `brief`, `commands`
- **Discovery** — `brain-done`, `research-done`, `converge`, `reopen-brain`,
  `note`, `close-note`, `env`
- **Intake** — `intake-done`, `no-go`
- **Design and planning** — `scrutiny-done`, `open-front`, `build-ready`,
  `design-done`, `mockup-done`, `reopen-decision`
- **Build and verify** — `item-done`, `adversarial`, `verify`, `tier-approve`,
  `finish`, `check`
- **After the first version** — `demo-log`, `demo-review`, `improve`,
  `improve-close`, `incident`, `postmortem`, `next-version`
- **Development** — `selftest`

## What the engine enforces

| Gate | Requires |
|---|---|
| `intake-done` | all seven intake fields filled in `CHARTER.md` |
| `brain-done` | a recorded brain pass for the cycle |
| `converge` | a zero-delta cycle, or `--force --why "..."` with a recorded reason |
| `open-front` | chat A's first brainstorm, a shared record and killed-idea handoff |
| `build-ready` | both tracks converged; a decision and a handoff from each; `ui`, `contract`, `term`, `killed`, `gate` records; no open records; environment facts; secret scan of `SHARED.md`/`CHARTER.md` |
| `item-done` | a passing `LOG.md` block with test command, output file and digest plus a research note; dependencies finished |
| `adversarial` | a read-only counterexample pass per tier |
| `verify` | a tier report from verify mode V (`T-x-VERIFY.md`) |
| `tier-approve` | adversarial and verify reports present, user name, decision `accept|conditional|reject` |
| `finish` | both tracks `DONE` → `FIRST-VERSION.md` and `HANDOVER.md` |
| `check` | state and artifacts consistent → `VERIFICATION.md` |

The engine verifies **evidence integrity** (files exist, digests match) but never
executes recorded test commands and makes no network calls.

## What a project folder looks like

```
my-project/
├── CHARTER.md          what / why / how, in your words, plus the Intake section
├── SHARED.md           decisions, constraints, impacts, contracts, glossary, handoffs (S-xxx)
├── EVENTS.md           append-only engine log
├── state.json          engine-owned state (never hand-edit)
├── BUILD-HANDOFF.md    packet for chat C
├── FIRST-VERSION.md    written by `finish`
├── HANDOVER.md         how to run, rollback/restore, known limits, what was not built
├── VERIFICATION.md     written by `check`
├── back/               features track
│   ├── IDEAS.md  RESEARCH.md  SCRUTINY.md  CHECKLIST.md  DESIGN.md
│   └── impl/           LOG.md, TESTS.md, src/, tests/, verify/
└── front/              interface track
    ├── IDEAS.md  RESEARCH.md  SCRUTINY.md  CHECKLIST.md
    ├── DECISIONS/  PREVIEWS/  MOCKUP/
```

After the first version the same folder can hold `DEMO-LOG.md`, `DEMO-REVIEW.md`,
`IMPROVEMENTS.md`, `INCIDENTS/` and `NEXT-VERSION.md`.

## Design principles

- **The folder is the memory.** `brief <dir> --role A|B|C|V` lists exactly the
  files a role must load and their byte cost; no role reads another chat's
  transcript.
- **Evidence over intuition.** Only RESEARCH may kill an idea, with a recorded
  reason. BRAIN never calls an idea impossible.
- **You own the gates.** The AI recommends, never decides material choices;
  every tier is tested by you before `tier-approve --by <name>`.
- **Non-linear by design.** `reopen-brain` and `reopen-decision` are normal,
  recorded events — not failures.
- **Isolated UI choices.** Interface decisions are settled in small
  self-contained HTML previews, locked one by one, before the full mockup.
- **Bounded scope after launch.** Demo observations, improvements, incidents and
  postmortems are tracked, not improvised.

## Limitations

- This is a workflow skill, not an autonomous coder: you are expected to answer
  material decisions and test each tier.
- The engine validates artifacts and digests; it does not run your test suite.
- One project folder, one user. No server, no cloud sync.
- Research depth depends on the host agent's web access.
- Tested with WorkBuddy and OpenCode.

## Development

```bash
python -S scripts/engine.py selftest     # 236 built-in checks
python -S scripts/engine.py commands     # full command list
python -S scripts/engine.py --version    # shipwright 1.0.0
python scripts/build.py                  # dist/shipwright-1.0.0.skill (self-verifying)
make test package check                  # or use the Makefile targets
```

Repository layout:

```
SKILL.md            entry point loaded by the host
references/         phase guides and artifact formats (loaded on demand)
scripts/engine.py   deterministic state machine + built-in self-test
scripts/build.py    deterministic .skill package builder
templates/          decision request template
examples/           real project folders produced by the engine
docs/               architecture guide, command reference, landing page
```

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the state machine, gates
and evidence model, and [docs/COMMANDS.md](docs/COMMANDS.md) for the command
reference. CI runs the self-test on Linux and Windows across Python 3.10–3.13;
tagged releases build and attach the `.skill` package automatically. See
[CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md) for the change
checklist.

## Contributing

Issues and pull requests are welcome. Please read
[CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md) first. Security reports: see
[SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) © 2026 adavidescu77-del
