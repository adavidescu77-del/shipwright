# Walkthrough

## Phase graph (distinct, recursive, non-linear)

```
BRAIN (optimistic) ⇄ RESEARCH (realistic)  loop until a cycle changes nothing
        ↓
  SCRUTINY (pessimistic threat assessment)
        ├── back:  IMPL → DONE
        └── front: DESIGN → MOCKUP → DONE
        ↓
  FIRST-VERSION.md
```

Both tracks start at BRAIN; either may be reopened with a recorded reason:

- `reopen-brain <dir> --track back|front --why "..."` — fresh BRAIN cycle when a design decision invalidates a feature or a new idea appears.
- `reopen-decision <dir> --id D-xx --why "..."` — unlock a UI decision even from MOCKUP or DONE.

Reopening is expected behavior, not a failure. Always record the reason.
