# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-23

First public release as **Shipwright** (renamed from the internal Project Planner v12.5).

### Added

- Agent skill `shipwright`: the full idea → first working version workflow —
  intake, recursive BRAIN ↔ RESEARCH convergence, SCRUTINY, parallel back/front
  tracks, tier-gated test-first implementation, verify mode V, and a post-demo
  loop (demo log, review, improvements, incidents, postmortems, next version).
- `scripts/engine.py`: deterministic state machine with 33 commands, Python
  standard library only.
- `commands` subcommand: a pre-established, copy-paste list of every command with
  its flags and effects.
- `--version` flag.
- 236 built-in self-test checks (`python -S scripts/engine.py selftest`).
- GitHub Actions CI across Linux, macOS and Windows, Python 3.10–3.13.
- README, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY and MIT license.

[1.0.0]: https://github.com/adavidescu77-del/shipwright/releases/tag/v1.0.0
