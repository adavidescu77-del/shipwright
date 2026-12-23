# Roadmap

Shipwright 1.0.0 is the first public release. This is a short, honest list of
what may come next — not a promise.

## In 1.0

- Idea → first working version workflow: two tracks (back / front), three
  bounded chats (A / B / C) and read-only verify mode V.
- Deterministic engine: 33 commands, 236 self-test checks, stdlib only.
- Pre-established `commands` list and `--version`.
- Quickstart example, architecture guide, command reference, landing page.
- CI on Linux and Windows (Python 3.10–3.13), reproducible `.skill` package
  attached to releases.

## Next (candidates)

- Split the self-test out of `engine.py` into `tests/`.
- More worked examples: the UI track (B), the demo loop, `next-version`.
- Optional `install.sh` / `install.ps1` helpers.
- A recorded demo (asciinema / GIF) in the README.

## Non-goals

- Autonomous coding without user gates.
- Running the user's tests inside the engine.
- A multi-user server or cloud sync.
