# UI design — small isolated decisions

The user wants to be deeply involved here, and wants visual decisions to be
actual files they can look at, not prose descriptions. The goal is to avoid
iterating on a big, complex full mockup later: settle many small parts first.

## The decision list
From `front/SCRUTINY.md`, produce a list of decisions, each with its own
`D-xx` id in `front/DECISIONS/index.md`. Typical decisions:

- number of colors, palette style (flat, neon, high-contrast, low-contrast,
  textured), rounded vs square vs sharp corners, degree and type of animation,
  one palette or several, the exact color values
- button aspect and states
- icons and icon style
- menu structure — which buttons exist, what they open, which menu they sit in
- layout — where things sit, responsiveness, hierarchy
- typography, spacing, density

Menu structure is mostly textual. Layout, color, buttons, icons and animation
are visual and need previews.

## Involvement level — ask for every decision
Ask the user how involved they want to be, and give a recommended default:

- **high** — show several options as HTML files, let them iterate, wait for
  explicit choice
- **medium** — show 2 options and a recommendation, accept a quick pick
- **low** — show one recommended option, accept unless they object
- **delegate** — choose for them, record what you chose and why

Record the level in the decision line:
`## D-01 | palette | visual | high | open`

## Visual previews
For a visual decision, create 2-3 small standalone HTML files under
`front/PREVIEWS/`. Each must:
- be self-contained (inline CSS, no external dependencies)
- show the same sample content so only the decision varies
- open directly in a browser/preview panel
- be quick and disposable — they are options, not the product

Show them, ask which they prefer, invite requests for more variants or a custom
idea from the user. Do not combine several visual decisions into one preview.

## Decision records
Once a choice is made, write `front/DECISIONS/NN-slug.md` containing:
- the decision and its id
- options that were shown (with preview file names)
- what was chosen and why
- involvement level and who confirmed it
- any rejected ideas worth keeping for later

Then lock the line in `index.md`: change `open` to `locked` and add
`chosen: ...` and `confirmed: <user>` under that heading. The engine refuses to
move to MOCKUP while any decision is open or lacks these fields.

The front track can run its own BRAIN ↔ RESEARCH loop too: new ideas about the
interface can be researched and can kill earlier UI ideas. Use the same idea
ledger and convergence rules as the back track.

## Reopening
If the assembled mockup shows an earlier choice was wrong:
`python -S scripts/engine.py reopen-decision <dir> --id D-xx --why "..."`.
Make new previews, re-decide, re-lock, then `design-done` again. No shame in it —
this is exactly the non-linear behavior the skill is for.

When all decisions are locked, run `design-done <dir>`.
