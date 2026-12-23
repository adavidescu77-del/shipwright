# Contributing to Shipwright

Thanks for taking the time to contribute.

## Ground rules

- Every change must keep `python -S scripts/engine.py selftest` green (236 checks).
- `SKILL.md` and the reference files are loaded into an AI's context by role.
  Keep them terse and do not duplicate rules that already live in `SKILL.md`.
  The self-test enforces a byte bound on the role A brief (≤ 18,000 B).
- The engine owns state and IDs. Never make a gate pass by weakening a check;
  add evidence or fix the artifact instead.

## Development setup

No dependencies. You need Python 3.10+.

```bash
git clone https://github.com/adavidescu77-del/shipwright.git
cd shipwright
python -S scripts/engine.py selftest   # or: make test
python scripts/build.py                # or: make package -> dist/shipwright-<version>.skill
```

## Adding or changing an engine command

1. Add or update the `cmd_<name>` function in `scripts/engine.py`.
2. Register the subcommand in `build_parser()` and in the `fns` dispatch table.
3. Add the command to `COMMANDS_TEXT` (the output of `commands`) with its flags
   and one-line effect. The self-test fails if a subcommand is missing from the list.
4. Add self-test checks in `selftest()` covering the success path and at least
   one refusal path.
5. Update `docs/COMMANDS.md` to match the new `commands` output.
6. Update the relevant `references/*.md` file if a rule or artifact format changed.

## Pull requests

- One topic per pull request; describe the behaviour change and how you tested it.
- Confirm `python -S scripts/engine.py selftest` passes locally.
- Update `CHANGELOG.md` under `## [Unreleased]` for user-visible changes.
- By contributing you agree that your contributions are licensed under the
  [MIT License](LICENSE).
