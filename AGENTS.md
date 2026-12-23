# AGENTS.md — notes for AI contributors

This repository is the Shipwright agent skill: `SKILL.md` + `references/` are
loaded into an AI's context by the host, and `scripts/engine.py` is the
deterministic state machine. If you are an AI agent editing this repository,
follow the rules below.

## Before you change anything

- Run the self-test: `python -S scripts/engine.py selftest` (236 checks, ~5 s).
- Read `docs/ARCHITECTURE.md` before touching `scripts/engine.py`.

## Rules

- Never weaken, rename or delete a self-test check to make a change pass.
  Add checks for new behaviour: one success path and at least one refusal path.
- `SKILL.md` and `references/*.md` are loaded into role context. Keep them
  terse and do not duplicate rules that already live in `SKILL.md`. The
  self-test enforces a byte bound on the role A brief (≤ 18,000 B).
- New or changed engine subcommands must be added to `COMMANDS_TEXT` (the
  output of `commands`) and to `docs/COMMANDS.md`; the self-test fails if a
  subparser is missing from `COMMANDS_TEXT`.
- `state.json` is engine-owned. In `examples/quickstart/bookmark-keeper/`
  never hand-edit state or artifacts; regenerate the example with the engine
  if it needs to change.
- Keep all text files LF. Run `python scripts/build.py` after engine changes
  and confirm the extracted package passes the self-test.
- Update `CHANGELOG.md` under `## [Unreleased]` for user-visible changes.
