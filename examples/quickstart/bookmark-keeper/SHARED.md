# SHARED — the only memory chats A, B and C have in common

Chats do not see each other's conversation. Anything another chat needs must be
written here. Do not delete or rewrite another chat's lines.

## Records

Add one line per record, then an indented why line. Indented example:

    - S-001 | back | decision | open | <the decision, short and concrete>
      - why: <why it was made; costs, evidence and rejected option>

Kinds: decision / constraint / impact / ui / contract / term / killed / gate / open / handoff.
- `ui`: C-xx feature -> D-xx / button / screen it needs.
- `contract`: data shape or API call with a tiny example. Use
  `data: <fields> | example: <payload>` or `api: <call> | example: <input/output>`.
- `term`: one canonical word with banned synonyms and exact user-facing copy.
  Use `term: <canonical> | avoid: <old words> | copy: <exact string>`.
- `killed`: an idea that must not be reintroduced. Use `K: <I-xxx> - <reason>`
  or `K: none - no ideas ruled out yet`.
- `gate`: tier testability. Use `gate: <T-x> | C-xx | UI: <D-xx / button / screen / state>`
  or `gate: <T-x> | C-xx | UI: none (backend-only, tested via CLI)`.
Status: open (needs an answer) or closed (resolved, with why).

## Environment
Write one line per item with `env <dir> --key ... --text ...`:
- path: <where the project, code and mockup live>
- command: <exact test / run commands>
- version: <runtime, Python, OS, browser>
- tool: <libraries, editors, services allowed>
- url: <local addresses that must be opened>
- note: <anything else the other chats must know>
