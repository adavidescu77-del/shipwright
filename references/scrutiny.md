# Design & planning (SCRUTINY)

Assume things will go wrong. For every surviving (`kept`) idea write difficulty, vulnerabilities, dependencies, early warning signs and time/resource cost under `## Threat assessment` in `<track>/SCRUTINY.md`.

Decide must/basic functions, priority order, dependencies, implementation order and resource budget; explain the ordering rationale (safe first, risky last) under `## Ordering rationale`. Ask the user to confirm the order and tiers they test themselves, then replace `confirmed: pending` with `confirmed: <name>`.

## The checklist
Write `<track>/CHECKLIST.md` with five tiers: T1 foundation, T2 must, T3 should, T4 could, T5 risky. One line per item:

```
- C-01 | <description> | done_when: <measurable condition> | deps: C-xx or - | tests: T-01, G-01
```

`done_when` must be checkable, not an adjective ("app starts and shows an empty state" yes, "works well" no). `deps` names C-ids or `-`; `tests` names T-xx and G-xx ids. The tier decides when the user tests: every tier boundary.

## Tests, before implementation
Write `<track>/impl/TESTS.md` (front: adapt into the design checklist) with functional-must (must pass), functional-should (should pass), grading (measured metrics like speed, size, efficiency with a target). Define how each item is judged before anyone builds it; implementation may not skip or weaken these tests.

When SCRUTINY.md is signed off and CHECKLIST.md has items, run `scrutiny-done <dir> --track <t>`. Back moves to IMPL; front moves to DESIGN.
