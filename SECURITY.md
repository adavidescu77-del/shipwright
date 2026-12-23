# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 1.x | yes |

## Reporting a vulnerability

Please do not open a public issue for security problems.
Use GitHub's private vulnerability reporting on this repository
(Security → Report a vulnerability), or contact the maintainer via GitHub
(@adavidescu77-del).

## Scope and design notes

- `scripts/engine.py` uses only the Python standard library and makes no
  network calls. It reads and writes files inside the project folder you pass
  to it, and it never executes recorded test commands.
- The skill instructs the AI to scan `SHARED.md` and `CHARTER.md` for
  secret-like values at `build-ready`, and to reject unredacted demo notes.
- The AI host you run the skill in executes commands suggested by the workflow
  (for example tests during `IMPL`). Review those commands before approving a
  tier; `tier-approve --by <name>` is the human gate.
