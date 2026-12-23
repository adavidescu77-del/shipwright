#!/usr/bin/env python3
"""Shipwright — recursive project copilot engine.

Two parallel tracks (back / front) share one project folder. Each track runs a
recursive BRAIN <-> RESEARCH loop that only converges when a whole cycle adds
no ideas and kills/changes none. Then SCRUTINY produces a risk-ordered checklist,
and each track does its own build work. The engine owns phase transitions and
the user-involvement gates; the AI owns the markdown artifacts.

Commands:
  init <dir> [--title T]              create workspace (idempotent)
  status <dir> [--track T]            print phase + stage-aware instructions
  commands                            print the pre-established list of all commands
  brief <dir> --role A|B|C|V          list the files a role must load (byte cost)
  brain-done <dir> --track T          BRAIN -> RESEARCH (requires a brain pass)
  research-done <dir> --track T       RESEARCH -> BRAIN, computes cycle delta
  converge <dir> --track T [--force --why R]  BRAIN -> SCRUTINY (delta == 0, or forced)
  scrutiny-done <dir> --track T       SCRUTINY -> IMPL(back) / DESIGN(front)
  item-done <dir> --id C-xx           mark checklist item done (needs logged pass + evidence)
  adversarial <dir> [--tier T-x]     read-only counterexample pass; writes raw report
  verify <dir> --tier T --test-command C --test-output F  write a tier VERIFY.md
  tier-approve <dir> --by NAME [--decision accept|conditional|reject]
                                      approve a tier; reject blocks demo sign-off
  design-done <dir>                   DESIGN -> MOCKUP (all decisions locked)
  mockup-done <dir>                   MOCKUP -> DONE (needs MOCKUP/index.html)
  reopen-brain <dir> --track T --why  non-linear jump back to BRAIN
  reopen-decision <dir> --id D-xx     unlock a UI decision
  finish <dir>                        both tracks DONE -> FIRST-VERSION.md
  check <dir> [--track T]             validate artifacts
  demo-log <dir> --demo T --subject S --kind K --note N [--count N]
                                      append a demo observation to DEMO-LOG.md
  demo-review <dir> --demo T          summarize DEMO-LOG.md into DEMO-REVIEW.md
  improve <dir> --from L-x --text T --why R
                                      track a demo observation as M-xx
  improve-close <dir> --id M-x --resolution R
                                      close a tracked improvement
  incident <dir> --title T --impact I --why R
                                      open a bounded post-demo incident record
  postmortem <dir> --id INC-x --cause C --actions A
                                      write a short postmortem and close incident
  next-version <dir> --from T --why R archive the demo and reopen both tracks
  selftest                            built-in regression suite
"""
import argparse
import datetime
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

# Some Windows consoles use cp1252. Replace unprintable glyphs instead of
# crashing on the Unicode arrows used in status and brief output.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

VERSION = 1
SKILL_VERSION = "1.0.0"
TRACKS = ("back", "front")
PHASES = {
    "back": ("BRAIN", "RESEARCH", "SCRUTINY", "IMPL", "DONE"),
    "front": ("BRAIN", "RESEARCH", "SCRUTINY", "DESIGN", "MOCKUP", "DONE"),
}
TIERS = ("T1", "T2", "T3", "T4", "T5")
TIER_NAMES = {"T1": "foundation", "T2": "must", "T3": "should", "T4": "could", "T5": "risky"}
MIN_CYCLE1_IDEAS = 5
MIN_CYCLE1_BUCKETS = 3
INTAKE_FIELDS = ("problem", "who", "workaround", "success-metric",
                 "constraint", "fixed-axis", "not-build-if")
BUCKETS = ("sure", "like", "dont", "unsure", "unthought")

IDEA_H = re.compile(r"^##\s+(I-\d+)\s*\|\s*(sure|like|dont|unsure|unthought)\s*\|\s*(.+)$", re.I)
FIELD = re.compile(r"^-\s*([A-Za-z][A-Za-z0-9 _-]*):\s*(.*)$")
RES_H = re.compile(r"^##\s+(R-\d+)\s*\|\s*cycle\s+(\d+)\s*\|\s*(.+)$", re.I)
EFFECT = re.compile(r"^\s*-\s*(I-\d+)\s*->\s*(kept|killed|parked|reopened)\b(?:\s*\((.*)\))?", re.I)
NEWIDEAS = re.compile(r"^\s*-\s*new:\s*(.*)$", re.I)
TIER_H = re.compile(r"^##\s+(T[1-5])\s*\|\s*(\w+)\s*$")
CHECK = re.compile(r"^-\s*(C-\d+)\s*\|\s*(.+)$")
LOG_H = re.compile(r"^##\s+(C-\d+)\s*\|\s*(pass|fail)\b", re.I)
DEC_H = re.compile(r"^##\s+(D-\d+)\s*\|\s*(\S+)\s*\|\s*(visual|text)\s*\|\s*(high|medium|low|delegate)\s*\|\s*(open|locked)\s*$", re.I)
CYCLE_TAG = re.compile(r"cycle\s*0*(\d+)\b", re.I)
BRAIN_PASS = re.compile(r"brain pass:\s*cycle\s*0*(\d+)\b", re.I)
SHARED_ITEM = re.compile(r"^-\s*(S-\d+)\s*\|\s*(back|front|system)\s*\|\s*"
                         r"(decision|constraint|impact|ui|contract|term|killed|gate|open|handoff)\s*\|\s*(open|closed)\s*\|\s*(.+)$", re.I)
ENV_ITEM = re.compile(r"^\s*-\s*(path|command|version|tool|url|note):\s*(.+)$", re.I)
DEMO_H = re.compile(r"^##\s+(L-\d+)\s*\|\s*(C-\d+|I-\d+|general)\s*\|\s*"
                    r"(used|unused|friction|defect|new-idea)\b", re.I)
IMP_H = re.compile(r"^##\s+(M-\d+)\s*\|\s*source:\s*(L-\d+)\s*\|\s*"
                   r"subject:\s*(C-\d+|I-\d+|GENERAL)\s*\|\s*"
                   r"kind:\s*(used|unused|friction|defect|new-idea)\s*\|\s*"
                   r"status:\s*(open|closed)\s*$", re.I)
INC_H = re.compile(r"^#\s+(INC-\d+)\s+—\s+(.+)$", re.I)
INC_FIELD = re.compile(r"^(Date|Impact|Status|Workaround|Owner|Next update):\s*(.*)$", re.I)


# --------------------------------------------------------------- templates
CHARTER = """# CHARTER — {title}

Shared north star. Both tracks read and update this file. Append, never erase
the user's own words.

## Intake
- problem: (fill in)
- who: (fill in)
- workaround: (fill in)
- success-metric: (fill in)
- constraint: (fill in)
- fixed-axis: (fill in: time / budget / scope)
- not-build-if: (fill in)

## What
- What are we building? (fill in)

## Why
- What problem does it solve, and for whom?

## How
- Platform, constraints, budget, deadline known so far.

## User's words
- Verbatim lines that must not be lost.

## Last touched
- (track / date)
"""

IDEAS = """# Ideas — {track}

Buckets: sure (want for sure) | like (would like) | dont (do not want) |
unsure (not certain) | unthought (had not occurred to us).
Status starts `open`; research sets kept / killed / parked.
Every brainstorm pass must append one line, even when it finds nothing new.
The engine requires a real marker for the current cycle; see the indented
example below (unindent it when you write the real line).

Copy this shape, replacing angle-bracket text. Keep the four-space indent
on the example so it is not mistaken for a real idea:

    ## I-001 | sure | <short title>
    - claim: <what the idea actually is>
    - added: cycle 1
    - source: brainstorm / research / user
    - why: <why it matters>
    - status: open
    - target: demo-1 | future
"""

RESEARCH = """# Research — {track}

Copy this shape (example is indented so it is not read as data):

    ## R-001 | cycle 1 | <topic>
    - question: <what we needed to learn>
    - findings: <techniques, prior work, features others offer, features we have that others lack>
    - sources: <links or concrete references>
    - effects:
      - I-001 -> kept (reason)
      - I-002 -> killed (reason)
    - new: I-005, I-006
"""

SCRUTINY = """# Scrutiny — {track} (pessimistic pass)

## Threat assessment
Indented example:

    - I-001: difficulty / vulnerabilities / dependencies / early warning signs

## What survives
- (write which ideas remain and why)

## Ordering rationale
- (why the safest things come first, and the risky things last)

## User sign-off
- confirmed: pending
"""

CHECKLIST = """# Checklist — {track}

T1 foundation | T2 must | T3 should | T4 could | T5 risky.
Every item needs a measurable done_when and test ids.

## T1 | foundation

## T2 | must

## T3 | should

## T4 | could

## T5 | risky

Example shape (indented):

    - C-01 | <description> | done_when: <checkable condition> | deps: - | tests: T-01, G-01 | ui: D-01 button | demo: 1

Add `| demo: 1 |` for the first demo, or `| demo: later |` for a future
version. Every back checklist item needs one of the two at build-ready.
"""

DESIGN = """# DESIGN — back

Risk-proportional design. Fill the full form when any back checklist item has
`ui:` or SHARED.md has a `contract` record; otherwise a five-line Mini-design
is accepted.

## Non-goals
- (fill in)

## NFRs (3-5)
- (fill in)
- (fill in)
- (fill in)

## Architecture sketch
(fill in)

## Data / API contract
```text
example: (fill in)
```

## ADRs (2-3)
### ADR-01 | (fill in) | accepted
- decision: (fill in)
- why: (fill in)
- alternative: (fill in)

## Mini-design (five lines; only when no ui:/contract is required)
- (fill in)
- (fill in)
- (fill in)
- (fill in)
- (fill in)
"""

TESTS = """# Tests — {track}

## Functional (must pass)

## Functional (should pass)

## Grading (measured, not pass/fail)

Example shapes (indented):

    - T-01 | C-01 | functional-must | <observable condition>
    - T-02 | C-01 | functional-should | <observable condition>
    - G-01 | C-01 | grading | metric: <what/how> | target: <number>
"""

LOG = """# Implementation log — back

Append one block per finished item. The engine only accepts `pass`.
Example (indented):

    ## C-01 | pass
    - research: <what was looked up for this item before coding>
    - tests: T-01 pass; G-01 150ms
    - notes: <what changed>
"""

DECISIONS = """# UI decisions

One line per decision. Change `open` to `locked` only after the choice is
recorded in its own file under DECISIONS/ and confirmed by the user.
Example (indented):

    ## D-01 | color-palette | visual | high | open
    - file: DECISIONS/01-color-palette.md
    - previews: PREVIEWS/palette-a.html, PREVIEWS/palette-b.html

When locked, add under the same heading:

    - chosen: <option>
    - confirmed: <user>
"""

EVENTS = """# Events (append-only, both tracks)

"""

SHARED = """# SHARED — the only memory chats A, B and C have in common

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
"""

STAGE = {
"BRAIN": """PHASE {phase} — OPTIMISTIC DIVERGENCE (cycle {cycle})
Goal: widen the idea space WITH the user. Do not build. Do not dismiss.
1. Read CHARTER.md and {t}/IDEAS.md. Talk to the user: what they want for sure
   (sure), would like (like), do not want (dont), are unsure about (unsure),
   and what they had not thought of (unthought).
2. Offer your own unprompted suggestions and more ideas. Help them decide.
3. Use only LIGHT feasibility checks. Never say "impossible" — say
   "unverified, needs research". We do not yet know what sticks.
4. Append new ideas to {t}/IDEAS.md with `added: cycle {cycle}`, bucket, claim,
   source, why, `status: open`. Also append the line
   `- brain pass: cycle {cycle}` so the engine knows a real pass happened, even
   if you found nothing new this time.
5. Ask which ideas to research this cycle; offer a recommended default.
6. Then run: python -S scripts/engine.py brain-done <dir> --track {t}
Nothing here is final. You are diverging, not narrowing.""",

"RESEARCH": """PHASE RESEARCH — REALISTIC CONVERGENCE (cycle {cycle})
Goal: find what actually works, and what nobody in the room has thought of.
1. Research techniques, prior work and how it was built, features others offer
   that we missed, and features of ours that others lack.
2. Append to {t}/RESEARCH.md: `## R-xxx | cycle {cycle} | topic` with question,
   findings, sources, `effects:` lines that change idea status
   (kept / killed / parked, each with a reason) and `new:` lines for new ideas.
3. New ideas found here also go into {t}/IDEAS.md with `added: cycle {cycle}`.
4. Tell the user plainly: what died, what was born, what became feasible.
5. Then run: python -S scripts/engine.py research-done <dir> --track {t}
You will return to BRAIN with a delta report. Repeat until the delta is zero.""",

"SCRUTINY": """PHASE SCRUTINY — PESSIMISTIC THREAT ASSESSMENT ({t})
Goal: turn surviving ideas into a risk-ordered, dependency-aware checklist.
1. For each kept idea: difficulty, vulnerabilities, dependencies, early signs.
2. Write {t}/SCRUTINY.md with the assessment and the ordering rationale.
3. Write {t}/CHECKLIST.md with tiers T1 foundation / T2 must / T3 should /
   T4 could / T5 risky. Each item: C-id | description | done_when: <measurable>
   | deps: <C-ids or -> | tests: <T/G ids> | ui: <D-xx button/screen or none>.
   For back items needing a UI control, write `note --kind ui` in SHARED.md
   naming the C-id and the D-xx/control so chat B can add it.
4. Write {t}/impl/TESTS.md: functional-must, functional-should, and grading
   metrics (speed, size, efficiency — measured, not pass/fail).
5. Record a shared `gate` note for each tier: what UI/state must exist for the
   user to test it, or `UI: none (CLI test)`.
6. For back: write back/DESIGN.md. Full form when any item has `ui:` or a
   `contract` record exists; otherwise a five-line Mini-design. Contract notes
   must point at back/DESIGN.md.
7. Ask the user to confirm the tier order and which tiers they want to test
   themselves. Set `confirmed: <name>` in SCRUTINY.md.
8. Then run: python -S scripts/engine.py scrutiny-done <dir> --track {t}""",

"IMPL": """PHASE IMPL — TEST-FIRST BUILD LOOP (CHAT C, no prior context)
This stage belongs to a third chat. Chats A and B must have written their
records to SHARED.md and `build-ready <dir>` must exist before item-done works.
Start with `brief <dir> --role C` and read BUILD-HANDOFF.md, not the old chats.
1. `status` shows the current tier and the next item.
2. Do focused implementation research for that one item.
3. Write tests FIRST under impl/tests/ and register them in impl/TESTS.md.
4. Implement under impl/src/. Run the tests.
5. Append to impl/LOG.md: `## C-xx | pass` with test results and notes.
6. Run: python -S scripts/engine.py item-done <dir> --id C-xx
7. At a tier boundary STOP. Run adversarial <dir> --tier T-x, then open a fresh
   verify mode with brief <dir> --role V and run verify <dir> --tier T-x
   --test-command "<cmd>" --test-output <path>; it writes VERIFY.md.
8. Ask the user to test the finished tier, then run
   python -S scripts/engine.py tier-approve <dir> --by <name>
Work autonomously inside a tier. The only human gates are tier changes.
Never write implementation before its tests exist.""",

"DESIGN": """PHASE DESIGN — VISUAL DECISIONS, ONE AT A TIME (front track)
Goal: decide small isolated parts so the full mockup rarely needs rework.
1. From front/SCRUTINY.md list every UI decision: number of colors, palette
   style (flat/neon/high-contrast/textured), corner radius, animation degree,
   one palette or several, exact colors, button aspect, icons, menu structure,
   layout, and anything else relevant.
2. For EACH decision ask the user how involved they want to be
   (high / medium / low / delegate) and give a recommended default.
3. For visual decisions create 2-3 quick HTML/CSS files in front/PREVIEWS/,
   open/show them, let the user pick, ask for more, or supply their own.
   For structural decisions (menu, flow) text is enough.
4. Record each choice in its own front/DECISIONS/NN-slug.md and add/lock its
   line in front/DECISIONS/index.md with `chosen:` and `confirmed:`.
5. Decisions may be reopened: python -S scripts/engine.py reopen-decision <dir> --id D-xx
6. When all are locked: python -S scripts/engine.py design-done <dir>
Do not assemble the mockup yet. Isolate and settle one small thing at a time.""",

"MOCKUP": """PHASE MOCKUP — ASSEMBLE (front track)
1. Build front/MOCKUP/index.html from the locked decisions.
2. Reuse the exact HTML/CSS patterns from the chosen previews.
3. Ask the user to review. Iterate on individual parts, not the whole thing.
4. Then run: python -S scripts/engine.py mockup-done <dir>""",

"DONE": """PHASE DONE for this track. The other track may still be working.
Run `status <dir>` to see both, and `finish <dir>` when both are done.""",
}


# --------------------------------------------------------------- utilities
def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def wf(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def load(d):
    f = Path(d) / "state.json"
    if not f.exists():
        raise SystemExit("No project workspace here. Run: engine.py init <dir>")
    return json.loads(f.read_text(encoding="utf-8"))


def save(d, s):
    s["updated"] = now()
    wf(Path(d) / "state.json", json.dumps(s, indent=2, ensure_ascii=False) + "\n")


def event(d, s, track, msg):
    line = "- %s | %s | %s\n" % (now(), track, msg)
    with (Path(d) / "EVENTS.md").open("a", encoding="utf-8") as fh:
        fh.write(line)
    s.setdefault("events", []).append(line.strip())


def tdir(d, t):
    return Path(d) / t


def ok(msg):
    print("OK: " + msg)
    return 0


def bad(msg):
    print("BLOCKED: " + msg, file=sys.stderr)
    return 1


# --------------------------------------------------------------- parsers
def parse_ideas(d, t):
    f = tdir(d, t) / "IDEAS.md"
    out = []
    if not f.exists():
        return out
    cur = None
    for line in f.read_text(encoding="utf-8").splitlines():
        m = IDEA_H.match(line)
        if m:
            cur = {"id": m[1].upper(), "bucket": m[2].lower(), "title": m[3].strip(), "f": {}}
            out.append(cur)
            continue
        m = FIELD.match(line)
        if m and cur:
            cur["f"][m[1].strip().lower()] = m[2].strip()
    return out


def parse_research(d, t):
    f = tdir(d, t) / "RESEARCH.md"
    out = []
    if not f.exists():
        return out
    cur = None
    for line in f.read_text(encoding="utf-8").splitlines():
        m = RES_H.match(line)
        if m:
            cur = {"id": m[1].upper(), "cycle": int(m[2]), "title": m[3].strip(),
                   "effects": [], "new": []}
            out.append(cur)
            continue
        if not cur:
            continue
        m = EFFECT.match(line)
        if m:
            cur["effects"].append((m[1].upper(), m[2].lower(), (m[3] or "").strip()))
            continue
        m = NEWIDEAS.match(line)
        if m:
            cur["new"] += [x.strip().upper() for x in re.findall(r"I-\d+", m[1], re.I)]
    return out


def parse_checklist(d, t):
    f = tdir(d, t) / "CHECKLIST.md"
    tiers = {}
    if not f.exists():
        return tiers
    cur = None
    for line in f.read_text(encoding="utf-8").splitlines():
        m = TIER_H.match(line)
        if m:
            cur = m[1]
            tiers[cur] = []
            continue
        m = CHECK.match(line)
        if m and cur:
            rest = [x.strip() for x in m[2].split("|")]
            fmap = {}
            for x in rest[1:]:
                if ":" in x:
                    k, v = x.split(":", 1)
                    fmap[k.strip().lower()] = v.strip()
            tiers[cur].append({"id": m[1].upper(), "desc": rest[0], "f": fmap})
    return tiers


def parse_deps(item):
    """Return C-ids declared in a checklist item's `deps:` field."""
    raw = item.get("f", {}).get("deps", "")
    ids = [x.upper() for x in re.findall(r"\bC-\d+\b", raw, re.I)]
    return sorted(set(ids))


def validate_deps(cl):
    """Return errors for unknown dependencies and cycles in one checklist."""
    graph = {}
    for items in cl.values():
        for item in items:
            graph[item["id"]] = parse_deps(item)
    errors = []
    for cid, deps in graph.items():
        for dep in deps:
            if dep not in graph:
                errors.append("%s depends on unknown item %s" % (cid, dep))
            if dep == cid:
                errors.append("%s depends on itself" % cid)
    color = {}

    def visit(node, stack):
        color[node] = 1
        stack.append(node)
        for dep in graph.get(node, ()):
            if dep not in graph:
                continue
            if color.get(dep) == 1:
                cycle = stack[stack.index(dep):] + [dep]
                errors.append("dependency cycle: " + " -> ".join(cycle))
            elif not color.get(dep):
                visit(dep, stack)
        stack.pop()
        color[node] = 2

    for node in graph:
        if not color.get(node):
            visit(node, [])
    return errors


def convergence_guard(d, t):
    """Errors that prevent a track from converging honestly."""
    errors = []
    ideas = parse_ideas(d, t)
    first = [i for i in ideas if any(
        int(m[1]) == 1 for m in CYCLE_TAG.finditer(
            i["f"].get("added", "") + " " + i["f"].get("source", "")))]
    if len(first) < MIN_CYCLE1_IDEAS:
        errors.append("cycle 1 has %d ideas; need at least %d" % (len(first), MIN_CYCLE1_IDEAS))
    buckets = {i["bucket"] for i in first}
    if len(buckets) < MIN_CYCLE1_BUCKETS:
        errors.append("cycle 1 covers %d buckets; need at least %d" % (
            len(buckets), MIN_CYCLE1_BUCKETS))
    kept = {i["id"] for i in ideas if i["f"].get("status", "").lower() == "kept"}
    effects = [e for r in parse_research(d, t) for e in r["effects"]]
    kept |= {eid for eid, status, _ in effects if status == "kept"}
    for iid in sorted(kept):
        if not any(eid == iid and status == "kept" for eid, status, _ in effects):
            errors.append("%s is kept but has no research effect" % iid)
    return errors


def blocked_items(d, t, done):
    """Checklist items whose declared dependencies are not done."""
    out = []
    for tier, items in parse_checklist(d, t).items():
        for item in items:
            missing = [x for x in parse_deps(item) if x not in done]
            if missing:
                out.append((tier, item["id"], missing))
    return out


def parse_decisions(d):
    f = Path(d) / "front/DECISIONS/index.md"
    out = []
    if not f.exists():
        return out
    cur = None
    for line in f.read_text(encoding="utf-8").splitlines():
        m = DEC_H.match(line)
        if m:
            cur = {"id": m[1].upper(), "name": m[2], "kind": m[3].lower(),
                   "level": m[4].lower(), "state": m[5].lower(), "f": {}}
            out.append(cur)
            continue
        m = FIELD.match(line)
        if m and cur:
            cur["f"][m[1].strip().lower()] = m[2].strip()
    return out


def logged(d):
    """Per-item LOG fields: status, research, test-command, test-output, test-digest."""
    f = Path(d) / "back/impl/LOG.md"
    out = {}
    if not f.exists():
        return out
    cur = None
    for line in f.read_text(encoding="utf-8").splitlines():
        m = LOG_H.match(line)
        if m:
            cur = m[1].upper()
            out[cur] = {"status": m[2].lower(), "research": "",
                        "test-command": "", "test-output": "", "test-digest": ""}
            continue
        if not cur:
            continue
        m = FIELD.match(line)
        if m:
            key = m[1].strip().lower()
            if key in out[cur]:
                out[cur][key] = m[2].strip()
    return out


def verify_test_evidence(d, rec):
    """Verify the recorded raw test-output artifact. Never executes commands.

    This proves evidence integrity, not that a command actually ran. The engine
    deliberately does not run arbitrary commands supplied in project files.
    """
    cmd = rec.get("test-command", "").strip()
    out = rec.get("test-output", "").strip()
    dig = rec.get("test-digest", "").strip().lower()
    if not cmd:
        return "no `test-command:` recorded"
    if not out:
        return "no `test-output:` path recorded"
    if not dig.startswith("sha256:"):
        return "no `test-digest: sha256:<hex>` recorded"
    hexpart = dig.split(":", 1)[1].strip()
    if not re.fullmatch(r"[0-9a-f]{64}", hexpart):
        return "malformed test-digest"
    base = Path(d).resolve()
    p = Path(out)
    if not p.is_absolute():
        p = base / p
    p = p.resolve()
    try:
        p.relative_to(base)
    except ValueError:
        return "test-output path is outside the project"
    if not p.is_file():
        return "test-output file missing: " + out
    if p.stat().st_size == 0:
        return "test-output file is empty: " + out
    if hashlib.sha256(p.read_bytes()).hexdigest() != hexpart:
        return "test-output digest mismatch: " + out
    return None


def delta(d, t, cycle):
    ideas = parse_ideas(d, t)
    new = 0
    for i in ideas:
        blob = i["f"].get("added", "") + " " + i["f"].get("source", "")
        m = CYCLE_TAG.search(blob)
        if m and int(m[1]) == cycle:
            new += 1
    res = parse_research(d, t)
    changed = sum(len(r["effects"]) for r in res if r["cycle"] == cycle)
    return new, changed, new + changed


def parse_shared(d):
    f = Path(d) / "SHARED.md"
    out = []
    if not f.exists():
        return out
    cur = None
    for line in f.read_text(encoding="utf-8").splitlines():
        m = SHARED_ITEM.match(line)
        if m:
            cur = {"id": m[1].upper(), "from": m[2].lower(), "kind": m[3].lower(),
                   "status": m[4].lower(), "text": m[5].strip(), "why": ""}
            out.append(cur)
            continue
        if cur:
            m = re.match(r"^\s*-\s*why:\s*(.*)$", line, re.I)
            if m:
                cur["why"] = m[1].strip()
    return out


def parse_design(d):
    f = Path(d) / "back/DESIGN.md"
    if not f.exists():
        return "", {}
    text = f.read_text(encoding="utf-8")
    sections = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            cur = m[1].strip().lower()
            sections[cur] = []
            continue
        if cur is not None:
            sections[cur].append(line)
    return text, sections


def design_requires_full(d):
    for items in parse_checklist(d, "back").values():
        for item in items:
            ui = item["f"].get("ui", "").strip().lower()
            if ui and ui not in ("none", "-", "n/a"):
                return True
    return any(r["kind"] == "contract" for r in parse_shared(d))


def design_errors(d):
    text, sections = parse_design(d)
    if not text:
        return ["back/DESIGN.md missing"]
    full = design_requires_full(d)
    substantive = lambda lines: [l for l in lines if l.strip() and "(fill in)" not in l
                                 and not l.strip().startswith("```")]
    errs = []
    non_goals = substantive(sections.get("non-goals", []))
    nfrs = [l for l in substantive(sections.get("nfrs (3-5)", sections.get("nfrs", [])))
            if l.lstrip().startswith("-")]
    arch = substantive(sections.get("architecture sketch", []))
    contract_lines = sections.get("data / api contract", [])
    contract = "\n".join(contract_lines)
    adrs = re.findall(r"(?m)^###\s+ADR-\d+", text)
    mini = [l for l in substantive(sections.get("mini-design (five lines; only when no ui:/contract is required)",
                                              sections.get("mini-design", []))) if l.lstrip().startswith("-")]
    full_ok = (non_goals and 3 <= len(nfrs) <= 5 and arch and
               re.search(r"```[^\n]*\n(.+?)\n```", contract, re.S) and
               re.search(r"example\s*:|\{", contract, re.I) and 2 <= len(adrs) <= 3)
    mini_ok = len(mini) >= 5
    if full:
        if not non_goals:
            errs.append("DESIGN.md needs at least one non-goal")
        if not 3 <= len(nfrs) <= 5:
            errs.append("DESIGN.md needs 3-5 NFR bullets (found %d)" % len(nfrs))
        if not arch:
            errs.append("DESIGN.md needs an architecture sketch")
        if not re.search(r"```[^\n]*\n(.+?)\n```", contract, re.S) or not re.search(
                r"example\s*:|\{", contract, re.I):
            errs.append("DESIGN.md needs a fenced data/API contract with an example payload")
        if not 2 <= len(adrs) <= 3:
            errs.append("DESIGN.md needs 2-3 ADRs (found %d)" % len(adrs))
    elif not mini_ok and not full_ok:
        errs.append("DESIGN.md needs a five-line Mini-design (no ui:/contract required)")
    return errs


REDACTION_PATTERNS = (
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("token", re.compile(r"\b(?:sk|ghp|gho|ghs|AKIA)[-_A-Za-z0-9]{12,}\b")),
    ("secret", re.compile(r"(?i)\b(?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,}")),
)


def redaction_labels(text):
    """Kinds of likely secrets/PII found in one line of text."""
    return [kind for kind, pat in REDACTION_PATTERNS if pat.search(text)]


def redaction_issues(d):
    """Find likely secrets/PII in the shared files before build-ready."""
    issues = []
    for rel in ("SHARED.md", "CHARTER.md"):
        f = Path(d) / rel
        if not f.exists():
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            for kind in redaction_labels(line):
                issues.append("%s:%d looks like a %s; redact it" % (rel, n, kind))
    return issues


def demo_tier(d):
    """Highest tier holding a back checklist item with `demo: 1` (default T1)."""
    cl = parse_checklist(d, "back")
    tiers = [tier for tier in TIERS
             for item in cl.get(tier, [])
             if item["f"].get("demo", "").strip() == "1"]
    return max(tiers, key=TIERS.index) if tiers else "T1"


def parse_demo_log(d):
    """Parse root DEMO-LOG.md. Returns (entries, errors); absent file is fine."""
    f = Path(d) / "DEMO-LOG.md"
    if not f.exists():
        return [], []
    entries, errors = [], []
    cur = None
    ids = {x["id"] for items in parse_checklist(d, "back").values() for x in items}
    ideas = {i["id"] for i in parse_ideas(d, "back")}
    for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        m = DEMO_H.match(line)
        if m:
            cur = {"id": m[1].upper(), "subject": m[2].upper(),
                   "kind": m[3].lower(), "f": {}}
            entries.append(cur)
            subject = cur["subject"]
            if subject.startswith("C-") and subject not in ids:
                errors.append("DEMO-LOG.md:%d unknown checklist item %s" % (n, subject))
            if subject.startswith("I-") and subject not in ideas:
                errors.append("DEMO-LOG.md:%d unknown idea %s" % (n, subject))
            for part in line[m.end():].split("|"):
                part = part.strip()
                if not part:
                    continue
                fm = FIELD.match("- " + part)
                if fm:
                    cur["f"][fm[1].strip().lower()] = fm[2].strip()
            continue
        if line.startswith("## "):
            errors.append("DEMO-LOG.md:%d malformed entry line" % n)
            cur = None
            continue
        if not cur:
            continue
        m = FIELD.match(line)
        if m:
            cur["f"][m[1].strip().lower()] = m[2].strip()
    for e in entries:
        if "count" in e["f"] and not re.fullmatch(r"-?\d+", e["f"]["count"]):
            errors.append("DEMO-LOG.md %s has a non-integer count" % e["id"])
    return entries, errors


def improvement_path(d):
    return Path(d) / "IMPROVEMENTS.md"


def parse_improvements(d):
    """Parse root IMPROVEMENTS.md. Returns (entries, errors); absent file is fine."""
    f = improvement_path(d)
    if not f.exists():
        return [], []
    entries, errors = [], []
    logs = {e["id"]: e for e in parse_demo_log(d)[0]}
    cur = None
    for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        m = IMP_H.match(line)
        if m:
            cur = {"id": m[1].upper(), "source": m[2].upper(),
                   "subject": m[3].upper(), "kind": m[4].lower(),
                   "status": m[5].lower(), "f": {}}
            entries.append(cur)
            if cur["source"] not in logs:
                errors.append("IMPROVEMENTS.md:%d unknown source %s" % (n, cur["source"]))
            continue
        if line.startswith("## "):
            errors.append("IMPROVEMENTS.md:%d malformed entry line" % n)
            cur = None
            continue
        if not cur:
            continue
        fm = FIELD.match(line)
        if fm:
            cur["f"][fm[1].strip().lower()] = fm[2].strip()
    for e in entries:
        if not (e["f"].get("why") or e["f"].get("text")):
            errors.append("IMPROVEMENTS.md %s has no why or text" % e["id"])
    return entries, errors


def cmd_improve(a):
    s = load(a.dir)
    if s.get("no_go"):
        return bad("project is NO-GO; see NO-GO.md")
    base = Path(a.dir)
    entries, errs = parse_demo_log(base)
    if errs:
        return bad("DEMO-LOG.md malformed: " + "; ".join(errs[:3]))
    src = a.from_demo.strip().upper()
    hit = next((e for e in entries if e["id"] == src), None)
    if not hit:
        return bad("unknown demo log entry " + src)
    why = a.why.strip()
    text = a.text.strip()
    if not why or not text:
        return bad("improve needs --text and --why")
    f = improvement_path(base)
    items, perrs = parse_improvements(base)
    if perrs:
        return bad("IMPROVEMENTS.md malformed: " + "; ".join(perrs[:3]))
    nums = [int(x["id"].split("-")[1]) for x in items if x["id"].startswith("M-")]
    mid = "M-%03d" % (max(nums) + 1 if nums else 1)
    if not f.exists():
        wf(f, "# Improvements — %s\n\n" % s["title"])
    line = "## %s | source: %s | subject: %s | kind: %s | status: open\n" % (
        mid, hit["id"], hit["subject"], hit["kind"])
    with f.open("a", encoding="utf-8") as fh:
        fh.write(line + "- text: " + text + "\n- why: " + why + "\n")
    event(a.dir, s, "system", "improvement %s recorded from %s" % (mid, hit["id"]))
    save(a.dir, s)
    return ok("IMPROVEMENTS.md entry %s appended" % mid)


def cmd_improve_close(a):
    s = load(a.dir)
    if s.get("no_go"):
        return bad("project is NO-GO; see NO-GO.md")
    f = improvement_path(a.dir)
    if not f.exists():
        return bad("IMPROVEMENTS.md missing; run improve first")
    mid = a.id.strip().upper()
    resolution = a.resolution.strip()
    if not resolution:
        return bad("improve-close needs --resolution")
    lines = f.read_text(encoding="utf-8").splitlines()
    found = False
    for i, line in enumerate(lines):
        if line.startswith("## " + mid + " |") and "status: open" in line:
            lines[i] = line.replace("status: open", "status: closed")
            lines.insert(i + 1, "- resolution: " + resolution)
            found = True
            break
    if not found:
        return bad("unknown or already closed improvement " + mid)
    wf(f, "\n".join(lines) + "\n")
    event(a.dir, s, "system", "improvement %s closed: %s" % (mid, resolution))
    save(a.dir, s)
    return ok("improvement %s closed" % mid)


def incident_dir(d):
    return Path(d) / "INCIDENTS"


def incident_path(d, iid):
    return incident_dir(d) / (iid.upper() + ".md")


def postmortem_path(d, iid):
    return incident_dir(d) / (iid.upper() + "-postmortem.md")


def parse_incidents(d):
    """Return (incidents, errors) for INCIDENTS/INC-*.md."""
    root = incident_dir(d)
    out, errs = [], []
    if not root.exists():
        return out, errs
    for f in sorted(root.glob("INC-*.md")):
        if f.name.endswith("-postmortem.md"):
            continue
        m = INC_H.match(f.read_text(encoding="utf-8").splitlines()[0])
        if not m:
            errs.append("%s has no INC heading" % f.name)
            continue
        rec = {"id": m[1].upper(), "title": m[2].strip(), "f": {}}
        for line in f.read_text(encoding="utf-8").splitlines():
            fm = INC_FIELD.match(line)
            if fm:
                rec["f"][fm[1].strip().lower()] = fm[2].strip()
        for key in ("date", "impact", "status", "workaround", "owner", "next update"):
            if not rec["f"].get(key):
                errs.append("%s missing %s" % (f.name, key))
        out.append(rec)
    return out, errs


def cmd_incident(a):
    s = load(a.dir)
    if s.get("no_go"):
        return bad("project is NO-GO; see NO-GO.md")
    base = Path(a.dir)
    if not (base / "FIRST-VERSION.md").exists():
        return bad("incident needs FIRST-VERSION.md (after the first version)")
    title = a.title.strip()
    impact = a.impact.strip()
    why = a.why.strip()
    if not title or not impact or not why:
        return bad("incident needs --title, --impact and --why")
    root = incident_dir(base)
    root.mkdir(exist_ok=True)
    nums = [int(m[1].split("-")[1]) for m in
            (INC_H.match(f.read_text(encoding="utf-8").splitlines()[0] or "")
             for f in root.glob("INC-*.md")) if m]
    iid = "INC-%03d" % (max(nums) + 1 if nums else 1)
    lines = ["# %s — %s" % (iid, title), "",
             "Date: " + now(), "Impact: " + impact, "Status: open",
             "Workaround: none recorded", "Owner: unassigned",
             "Next update: not scheduled", "",
             "## Timeline", "", "- %s: incident opened — %s" % (now(), why), "",
             "## Related", "", "- DEMO-ACCEPTANCE.md", ""]
    wf(incident_path(base, iid), "\n".join(lines) + "\n")
    event(a.dir, s, "system", "incident %s opened: %s" % (iid, title))
    save(a.dir, s)
    return ok("incident %s written" % iid)


def cmd_postmortem(a):
    s = load(a.dir)
    if s.get("no_go"):
        return bad("project is NO-GO; see NO-GO.md")
    iid = a.id.strip().upper()
    cause = a.cause.strip()
    actions = a.actions.strip()
    if not cause or not actions:
        return bad("postmortem needs --cause and --actions")
    f = incident_path(a.dir, iid)
    if not f.exists():
        return bad("unknown incident " + iid)
    lines = ["# Postmortem — %s" % iid, "", "Date: " + now(), "",
             "## Cause", "", cause, "", "## Actions", "",
             "- " + actions, "", "## Lessons", "",
             "- Recorded in the project folder; no blame assigned.", ""]
    wf(postmortem_path(a.dir, iid), "\n".join(lines) + "\n")
    text = f.read_text(encoding="utf-8")
    if "Status: open" in text:
        f.write_text(text.replace("Status: open", "Status: closed", 1), encoding="utf-8")
    event(a.dir, s, "system", "postmortem written for %s" % iid)
    save(a.dir, s)
    return ok("postmortem written for %s" % iid)


def demo_scope_sections(d):
    """Return lower-cased `## ...` section -> lines for DEMO-SCOPE.md."""
    f = Path(d) / "DEMO-SCOPE.md"
    out = {}
    if not f.exists():
        return out
    cur = None
    for line in f.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            cur = m[1].strip().lower()
            out[cur] = []
            continue
        if cur is not None:
            out[cur].append(line)
    return out


def write_demo_scope(d, s):
    """Write DEMO-SCOPE.md from checklist `demo:` and kept-idea `target:`."""
    cl = parse_checklist(d, "back")
    kept = [i for i in parse_ideas(d, "back")
            if i["f"].get("status", "").lower() == "kept"]
    d1_items = ["- %s (%s): %s" % (x["id"], tier, x["desc"])
                for tier in TIERS for x in cl.get(tier, [])
                if x["f"].get("demo", "").strip() == "1"]
    future_items = ["- %s (%s): %s" % (x["id"], tier, x["desc"])
                    for tier in TIERS for x in cl.get(tier, [])
                    if x["f"].get("demo", "").strip() == "later"]
    d1_ideas = ["- %s: %s" % (i["id"], i["title"]) for i in kept
                if i["f"].get("target", "").strip().lower() == "demo-1"]
    future_ideas = ["- %s: %s" % (i["id"], i["title"]) for i in kept
                    if i["f"].get("target", "").strip().lower() == "future"]
    lines = ["# Demo scope — %s" % s["title"], "", "## Demo 1 checklist", ""]
    lines += d1_items or ["- (none)"]
    lines += ["", "## Demo 1 ideas", ""] + (d1_ideas or ["- (none)"])
    lines += ["", "## Future checklist", ""] + (future_items or ["- (none)"])
    lines += ["", "## Future ideas", ""] + (future_ideas or ["- (none)"])
    lines += ["", "## Rule", "",
              "Changes to Demo 1 scope require a recorded decision request "
              "(templates/decision-request.md).", ""]
    wf(Path(d) / "DEMO-SCOPE.md", "\n".join(lines) + "\n")


def parse_risks(d):
    f = Path(d) / "RISKS.md"
    out = []
    if not f.exists():
        return out
    for line in f.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^-\s*(R-\d+)\s*\|\s*(.+)$", line.strip(), re.I)
        if m:
            out.append({"id": m[1].upper(), "text": m[2].strip()})
    return out


def parse_defects(d):
    f = Path(d) / "DEFECTS.md"
    out = []
    if not f.exists():
        return out
    for line in f.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^-\s*(DF-\d+)\s*\|\s*(.+)$", line.strip(), re.I)
        if m:
            out.append({"id": m[1].upper(), "text": m[2].strip()})
    return out


def parse_intake(d):
    f = Path(d) / "CHARTER.md"
    out = {}
    if not f.exists():
        return out
    section = False
    for line in f.read_text(encoding="utf-8").splitlines():
        if line.strip() == "## Intake":
            section = True
            continue
        if section and line.startswith("## "):
            break
        if section:
            m = re.match(r"^-\s*([a-z-]+):\s*(.*)$", line.strip(), re.I)
            if m:
                out[m[1].lower()] = m[2].strip()
    return out


def intake_errors(d):
    fields = parse_intake(d)
    errs = []
    for key in INTAKE_FIELDS:
        v = fields.get(key, "").strip()
        if not v or v.startswith("(") or v.startswith("<") or v.lower() == "pending":
            errs.append("intake field `%s` is empty or placeholder" % key)
    return errs


def shared_block(rec):
    return "- %s | %s | %s | %s | %s\n  - why: %s\n" % (
        rec["id"], rec["from"], rec["kind"], rec["status"], rec["text"], rec["why"])


def parse_env(d):
    f = Path(d) / "SHARED.md"
    out = []
    if not f.exists():
        return out
    section = False
    for line in f.read_text(encoding="utf-8").splitlines():
        if line.startswith("## Environment"):
            section = True
            continue
        if section and line.startswith("## "):
            break
        if section:
            m = ENV_ITEM.match(line)
            if m:
                val = m[2].strip()
                if not val or val.startswith("(") or val.startswith("<") or val.lower() in ("pending", "tbd", "none"):
                    continue
                out.append((m[1].lower(), val))
    return out


def killed_ideas(d, t):
    """Ideas ruled out by research or marked killed in the ledger."""
    out = {}
    for i in parse_ideas(d, t):
        if i["f"].get("status", "").lower() == "killed":
            out[i["id"]] = i["f"].get("why", "") or "killed in idea ledger"
    for r in parse_research(d, t):
        for iid, status, reason in r["effects"]:
            if status == "killed":
                out[iid] = reason or "killed in research"
    return out


def rec_lines(recs, kind):
    return [r for r in recs if r["kind"] == kind]


def shared_text(d, label, kinds):
    recs = [r for r in parse_shared(d) if r["kind"] in kinds]
    if not recs:
        return "NO %s RECORD — chats cannot assume this was decided." % label
    return "\n".join("- %s: %s (why: %s)" % (r["id"], r["text"], r["why"] or "none") for r in recs)


def ui_map(d):
    """Backend feature -> frontend surface. This is why chats must exchange info."""
    out = []
    for tier in TIERS:
        for item in parse_checklist(d, "back").get(tier, []):
            ui = item["f"].get("ui", "").strip()
            if ui and ui.lower() not in ("none", "-", "n/a"):
                out.append((tier, item["id"], ui))
    return out


def ui_map_text(d):
    rows = ui_map(d)
    if not rows:
        return "No backend feature declares a UI surface. Check the checklist: every feature needs `ui:` (a D-xx / control, or `none`)."
    return "\n".join("- %s / %s needs UI: %s" % r for r in rows)


ROLE_FILES = {
    "A": ("SKILL.md", "references/walkthrough.md", "references/brainstorm-research.md",
          "references/scrutiny.md", "references/parallel.md", "CHARTER.md", "SHARED.md"),
    "B": ("SKILL.md", "references/brainstorm-research.md",
          "references/scrutiny.md", "references/ui-design.md", "references/parallel.md",
          "CHARTER.md", "SHARED.md"),
    "C": ("SKILL.md", "references/implementation.md",
          "BUILD-HANDOFF.md", "CHARTER.md", "SHARED.md", "back/DESIGN.md",
          "back/CHECKLIST.md", "back/impl/TESTS.md", "back/impl/LOG.md",
          "front/DECISIONS/index.md"),
    "V": ("SKILL.md", "references/verify.md", "back/CHECKLIST.md",
          "back/impl/TESTS.md", "BUILD-HANDOFF.md"),
}


def context_budget(d, role, extra=()):
    """Bytes a role must load: proof that context is bounded by design."""
    base = Path(__file__).resolve().parent.parent
    total = 0
    rows = []
    for rel in tuple(ROLE_FILES[role]) + tuple(extra):
        for root in (Path(d), base):
            f = root / rel
            if f.exists():
                n = f.stat().st_size
                rows.append("%s %d B" % (rel, n))
                total += n
                break
    return total, rows


def brief_text(d, s, role):
    if role == "V":
        total, rows = context_budget(d, role)
        return "\n".join([
            "# Brief for verify mode — %s" % s["title"], "",
            "Bounded, read-only verification. No shared records are loaded.", "",
            "## Files to read", "- back/CHECKLIST.md", "- back/impl/TESTS.md",
            "- BUILD-HANDOFF.md", "- implementation diff (generated by `verify`)", "",
            "## Job", "Run `verify <dir> --tier <T-x> --test-command <cmd> --test-output <path>`.",
            "It writes back/impl/verify/T-x-VERIFY.md and a latest copy at VERIFY.md.",
            "Each done_when gets static falsification probes and a tested/untested list.", "",
            "## Context budget", "- " + "; ".join(rows),
            "- Approximate on-disk context: %d bytes (~%d tokens)" % (total, round(total / 4)), "",
        ]) + "\n"
    recs = parse_shared(d)
    out = ["# Brief for chat %s — %s" % (role, s["title"]), "",
           "This is generated from the shared folder. No prior conversation is assumed.", ""]
    for t in TRACKS:
        tr = s["tracks"][t]
        out.append("- %s: %s, cycle %d, converged %s" % (t, tr["phase"], tr["cycle"], tr["converged"]))
    out.append("- front opened: %s | build ready: %s" % (s.get("front_opened"), s.get("build_ready")))
    out += ["", "## Shared records (the common memory)", ""]
    out += [shared_block(r).strip() for r in recs] or ["(none yet — chats must write records)"]
    out += ["", "## Feature → UI surface (why the chats exchange info)", "",
            ui_map_text(d), ""]
    out += ["", "## Data / API contracts (compact, with example)", "",
            shared_text(d, "CONTRACT", ("contract",)), "",
            "## Glossary — canonical words and banned synonyms", "",
            shared_text(d, "TERM", ("term",)), "",
            "## Killed ideas — do not reintroduce", "",
            shared_text(d, "KILLED", ("killed",)), "",
            "## Tier test gates — what must exist to test each tier", "",
            shared_text(d, "GATE", ("gate",)), "",
            "## Environment — paths, commands, versions", ""]
    env = parse_env(d)
    out += ["- %s: %s" % kv for kv in env] or ["NO ENVIRONMENT RECORD — paths/commands/versions are unknown"]
    out += [""]
    out += ["", "## Context budget — why the chat split exists", "",
            "This is context-window management, not only convenience. Each chat loads its",
            "own role slice and reads durable state from the shared folder. Never load",
            "another chat's transcript or the whole project into one context.", ""]
    total, rows = context_budget(d, role)
    out += ["- Load in this chat: " + "; ".join(rows),
            "- Approximate on-disk context: %d bytes (~%d tokens)" % (total, round(total / 4)), ""]
    out += ["## Files to read", "",
            "- CHARTER.md — what/why/how, in the user's words",
            "- SHARED.md — decisions, constraints, impacts, handoffs",
            "- back/IDEAS.md, back/RESEARCH.md, back/SCRUTINY.md, back/CHECKLIST.md",
            "- back/DESIGN.md (design + fenced contract), front/DECISIONS/index.md and DECISIONS/*.md, front/MOCKUP/index.html", ""]
    if role == "V":
        out += ["## Verify mode — bounded, read-only", "",
                "You are a fresh-context verifier, not a persistent chat. Read only",
                "back/CHECKLIST.md, back/impl/TESTS.md, BUILD-HANDOFF.md and the",
                "implementation diff. Run `verify <dir> --tier <T-x> --test-command <cmd>",
                "--test-output <path>`; it writes VERIFY.md with attempts and raw output.",
                "Do not edit implementation files.", ""]
    elif role == "C":
        out += ["## Chat C job", "", "Run the autonomous test-first implementation in back/impl/.",
                "Stop at each tier boundary for the user's `tier-approve --by <name>`.",
                "Then run `check` and `finish`. Read BUILD-HANDOFF.md first.", ""]
    elif role == "B":
        out += ["## Chat B job", "", "Work the front track only. Do not write back/ files.",
                "Start with `status <dir> --track front` and follow the printed stage.", ""]
    else:
        out += ["## Chat A job", "", "Own the back track and the shared charter/records.",
                "After the first brainstorm batch, run `open-front <dir>` so chat B can start.", ""]
    return "\n".join(out) + "\n"


# --------------------------------------------------------------- commands
def cmd_init(a):
    d = Path(a.dir)
    f = d / "state.json"
    if f.exists():
        return ok("workspace already exists at %s" % d)
    s = {
        "version": VERSION, "title": a.title, "created": now(), "updated": now(),
        "tracks": {
            t: {"phase": "BRAIN", "cycle": 1, "cycles_completed": 0,
                "brain_seen": [], "research_seen": [], "last_delta": None,
                "converged": False, "tier": "T1", "items": {}, "tier_approved": {}}
            for t in TRACKS
        },
        "events": [], "front_opened": False, "build_ready": False,
    }
    wf(d / "CHARTER.md", CHARTER.format(title=a.title))
    wf(d / "EVENTS.md", EVENTS)
    wf(d / "SHARED.md", SHARED)
    for t in TRACKS:
        bd = tdir(d, t)
        wf(bd / "IDEAS.md", IDEAS.format(track=t))
        wf(bd / "RESEARCH.md", RESEARCH.format(track=t))
        wf(bd / "SCRUTINY.md", SCRUTINY.format(track=t))
        wf(bd / "CHECKLIST.md", CHECKLIST.format(track=t))
    wf(d / "back/DESIGN.md", DESIGN)
    wf(d / "back/impl/TESTS.md", TESTS.format(track="back"))
    wf(d / "back/impl/LOG.md", LOG)
    wf(d / "front/DECISIONS/index.md", DECISIONS)
    for p in ("back/impl/src/.keep", "back/impl/tests/.keep",
              "front/PREVIEWS/.keep", "front/MOCKUP/.keep"):
        wf(d / p, "")
    save(d, s)
    event(d, s, "system", "init '%s'" % a.title)
    save(d, s)
    return ok("created %s — both tracks at BRAIN cycle 1" % d)


def stage_text(s, t):
    tr = s["tracks"][t]
    return STAGE[tr["phase"]].format(phase=tr["phase"], cycle=tr["cycle"], t=t)


def cmd_status(a):
    s = load(a.dir)
    print("=== SHIPWRIGHT: %s ===" % s["title"])
    print("  intake: %s | no-go: %s" % (s.get("intake_done", False), s.get("no_go", False)))
    for t in TRACKS:
        tr = s["tracks"][t]
        extra = ""
        if t == "back" and tr["phase"] == "IMPL":
            cl = parse_checklist(a.dir, t)
            done = tr["items"]
            items = cl.get(tr["tier"], [])
            nxt = next((i["id"] for i in items if i["id"] not in done), None)
            blocked = blocked_items(a.dir, t, done)
            extra = " | tier %s (%s) | done %d | next %s" % (
                tr["tier"], TIER_NAMES.get(tr["tier"], ""), len(done), nxt or "-")
            if blocked:
                extra += " | BLOCKED " + ", ".join(
                    "%s<-%s" % (cid, "+".join(m)) for _, cid, m in blocked)
        print("  %-5s %-9s cycle %d | delta %s | converged %s%s" % (
            t, tr["phase"], tr["cycle"], tr["last_delta"], tr["converged"], extra))
    for t in ([a.track] if a.track != "both" else TRACKS):
        print("\n--- %s ---\n%s" % (t.upper(), stage_text(s, t)))
    recs = parse_shared(a.dir)
    print("\nShared files: CHARTER.md, SHARED.md (%d records), EVENTS.md, BUILD-HANDOFF.md (%s)." %
          (len(recs), "ready" if s.get("build_ready") else "not ready"))
    print("Chats A/B/C share no context. Read the shared files, never assume the other chat's conversation.")
    return 0


COMMANDS_TEXT = """# Shipwright — all engine commands

Usage: `python -S scripts/engine.py <command> <dir> [flags]` (only `commands` and `selftest` take no `<dir>`).

## Orientation
- `init <dir> [--title "..."]` — create the workspace (idempotent)
- `status <dir> [--track back|front|both]` — phase, cycle, tier and next-step text per track
- `brief <dir> --role A|B|C|V` — list the files that role must load, with byte cost
- `commands` — print this pre-established list

## Discovery (BRAIN <-> RESEARCH)
- `brain-done <dir> --track back|front` — close a BRAIN pass (needs a `- brain pass: cycle N` marker)
- `research-done <dir> --track back|front` — close a RESEARCH pass and compute the cycle delta
- `converge <dir> --track back|front [--force --why "..."]` — BRAIN -> SCRUTINY (delta 0, or forced with a recorded reason)
- `reopen-brain <dir> --track back|front --why "..."` — jump back to a fresh BRAIN cycle
- `note <dir> --track back|front|system --kind <kind> --text "..." --why "..."` — add a SHARED.md record; kinds: decision, constraint, impact, ui, contract, term, killed, gate, open, handoff
- `close-note <dir> --id S-xxx [--track back|front|system] [--why "..."]` — close an open SHARED.md record
- `env <dir> --key path|command|version|tool|url|note --text "..."` — record an environment fact once

## Intake
- `intake-done <dir>` — accept the filled `## Intake` in CHARTER.md; unlocks BRAIN
- `no-go <dir> --why "..."` — write NO-GO.md and close the project without building

## Design and planning (SCRUTINY, DESIGN, MOCKUP)
- `scrutiny-done <dir> --track back|front` — SCRUTINY -> IMPL (back) or DESIGN (front)
- `open-front <dir>` — let chat B start (needs chat A's first brainstorm, a shared record and killed-idea handoff)
- `build-ready <dir>` — enforce every cross-track contract and write BUILD-HANDOFF.md for chat C
- `design-done <dir>` — DESIGN -> MOCKUP (all decisions locked)
- `mockup-done <dir>` — MOCKUP -> DONE (needs front/MOCKUP/index.html)
- `reopen-decision <dir> --id D-xx [--why "..."]` — unlock a UI decision

## Build and verify (chat C, verify mode V)
- `item-done <dir> --id C-xx` — mark a checklist item done (needs a passing LOG.md block with test evidence and a research note)
- `adversarial <dir> [--tier T-x]` — read-only counterexample pass; writes back/impl/verify/T-x-adversarial.md
- `verify <dir> --tier T-x --test-command CMD --test-output FILE` — verify mode V writes back/impl/verify/T-x-VERIFY.md
- `tier-approve <dir> --by NAME [--decision accept|conditional|reject]` — approve the current tier (reject blocks demo sign-off)
- `finish <dir>` — both tracks DONE -> FIRST-VERSION.md and HANDOVER.md
- `check <dir> [--track back|front|both]` — validate state and artifacts; writes VERIFICATION.md

## After the first version
- `demo-log <dir> --demo <slug> --subject C-xx|I-xx|general --kind used|unused|friction|defect|new-idea --note "..." [--count N]` — append a DEMO-LOG.md observation
- `demo-review <dir> --demo <slug>` — summarize DEMO-LOG.md into advisory DEMO-REVIEW.md
- `improve <dir> --from L-xxx --text "..." --why "..."` — track a demo observation as improvement M-xxx
- `improve-close <dir> --id M-xxx --resolution "..."` — close a tracked improvement
- `incident <dir> --title "..." --impact "..." --why "..."` — open a bounded post-demo incident (INCIDENTS/INC-xxx.md)
- `postmortem <dir> --id INC-xxx --cause "..." --actions "..."` — write a postmortem and close the incident
- `next-version <dir> --from <demo-slug> --why "..."` — archive the demo and reopen both tracks

## Development
- `selftest` — built-in regression suite
"""


def cmd_commands(a):
    sys.stdout.write(COMMANDS_TEXT)
    return 0


def need_phase(s, t, phase):
    if s.get("no_go"):
        print("BLOCKED: project is closed as NO-GO; see NO-GO.md", file=sys.stderr)
        return False
    cur = s["tracks"][t]["phase"]
    if cur != phase:
        print("BLOCKED: %s track is in %s, expected %s" % (t, cur, phase), file=sys.stderr)
        return False
    return True


def cmd_note(a):
    s = load(a.dir)
    if not a.text.strip():
        return bad("note needs --text")
    if not a.why.strip():
        return bad("note needs --why: the other chats have no context")
    recs = parse_shared(a.dir)
    nums = [int(r["id"].split("-")[1]) for r in recs if r["id"].startswith("S-")]
    sid = "S-%03d" % (max(nums) + 1 if nums else 1)
    text = a.text.strip()
    if a.kind == "contract" and not re.search(r"(data|api|fields)\s*:|example\s*:", text, re.I):
        return bad("contract needs `data:`/`api:` and `example:` with a tiny payload")
    if a.kind == "contract" and "back/DESIGN.md" not in text:
        return bad("contract note must point at `back/DESIGN.md` (see fenced contract)")
    if a.kind == "term" and not re.search(r"avoid\s*:", text, re.I):
        return bad("term needs canonical word and `avoid:` synonyms")
    if a.kind == "term" and not re.search(r"copy\s*:\s*\S", text, re.I):
        return bad("term needs a non-empty `copy:` string")
    if a.kind == "killed" and not re.search(r"K\s*:", text, re.I):
        return bad("killed record must start `K: I-xxx - reason` or `K: none - ...`")
    if a.kind == "gate" and not re.search(r"gate\s*:\s*T[1-5]", text, re.I):
        return bad("gate must name a tier, e.g. `gate: T1 | C-01 | UI: D-01 button`")
    rec = {"id": sid, "from": a.track, "kind": a.kind, "status": "open" if a.kind in ("open", "impact") else "closed",
           "text": text, "why": a.why.strip()}
    f = Path(a.dir) / "SHARED.md"
    t = f.read_text(encoding="utf-8")
    marker = "\n## Environment"
    block = "\n" + shared_block(rec)
    t = t.replace(marker, block + marker, 1) if marker in t else t + block
    f.write_text(t, encoding="utf-8")
    event(a.dir, s, a.track, "shared %s %s: %s" % (rec["kind"], sid, rec["text"][:70]))
    save(a.dir, s)
    return ok("%s recorded by %s in SHARED.md" % (sid, a.track))


def cmd_env(a):
    s = load(a.dir)
    if a.key not in ("path", "command", "version", "tool", "url", "note"):
        return bad("unknown environment key " + a.key)
    if not a.text.strip():
        return bad("env needs --text")
    f = Path(a.dir) / "SHARED.md"
    t = f.read_text(encoding="utf-8")
    line = "- %s: %s\n" % (a.key, a.text.strip())
    if line in t:
        return ok("environment already recorded: " + a.key)
    if "## Environment" not in t:
        t += "\n## Environment\n"
    t = t.replace("\n## Environment\n", "\n## Environment\n" + line, 1)
    f.write_text(t, encoding="utf-8")
    event(a.dir, s, "system", "environment %s: %s" % (a.key, a.text.strip()[:70]))
    save(a.dir, s)
    return ok("environment %s recorded" % a.key)


def cmd_close_note(a):
    s = load(a.dir)
    f = Path(a.dir) / "SHARED.md"
    t = f.read_text(encoding="utf-8")
    lines = t.splitlines()
    hit = False
    for i, l in enumerate(lines):
        if l.startswith("- " + a.id.upper() + " |") and SHARED_ITEM.match(l):
            parts = l.split(" | ")
            parts[3] = "closed"
            lines[i] = " | ".join(parts)
            hit = True
            break
    if not hit:
        return bad("unknown shared record " + a.id)
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    event(a.dir, s, a.track, "closed shared record " + a.id.upper() + ": " + (a.why or ""))
    save(a.dir, s)
    return ok("%s closed" % a.id.upper())


def cmd_intake_done(a):
    s = load(a.dir)
    if s.get("no_go"):
        return bad("project is already closed as NO-GO")
    errs = intake_errors(a.dir)
    if errs:
        return bad("intake incomplete: " + "; ".join(errs))
    s["intake_done"] = True
    event(a.dir, s, "system", "intake confirmed; BRAIN may start")
    save(a.dir, s)
    return ok("intake confirmed — both tracks may brainstorm")


def cmd_no_go(a):
    s = load(a.dir)
    if not a.why.strip():
        return bad("no-go needs --why: why are we not building this?")
    fields = parse_intake(a.dir)
    lines = ["# NO-GO — %s" % s["title"], "",
             "Date: " + now(), "",
             "Reason: " + a.why.strip(), "",
             "## Intake on record", ""]
    for k in INTAKE_FIELDS:
        lines.append("- %s: %s" % (k, fields.get(k, "(not recorded)")))
    lines += ["", "The project is closed. Do not start implementation.", ""]
    wf(Path(a.dir) / "NO-GO.md", "\n".join(lines))
    s["no_go"] = True
    event(a.dir, s, "system", "NO-GO recorded: " + a.why.strip()[:80])
    save(a.dir, s)
    return ok("NO-GO.md written — project closed without building")


def cmd_open_front(a):
    s = load(a.dir)
    if s.get("front_opened"):
        return ok("front chat already opened")
    if not s["tracks"]["back"]["brain_seen"]:
        return bad("chat A must finish its first brainstorm (brain-done) before chat B starts")
    recs = parse_shared(a.dir)
    if not any(r["from"] == "back" for r in recs):
        return bad("chat A must write at least one SHARED.md record before chat B starts")
    kills = killed_ideas(a.dir, "back")
    krecs = [r for r in recs if r["kind"] == "killed" and r["from"] == "back"]
    if not krecs:
        return bad("chat A must record killed ideas before chat B starts (`K: none - ...` if none)")
    if kills:
        named = " ".join(r["text"] for r in krecs)
        missing = [i for i in kills if i not in named]
        if missing:
            return bad("chat A killed ideas not handed off: " + ", ".join(missing))
    s["front_opened"] = True
    event(a.dir, s, "system", "front chat opened after back brainstorm")
    save(a.dir, s)
    print(brief_text(a.dir, s, "B"))
    return ok("chat B can now start on the front track")


def cmd_brief(a):
    s = load(a.dir)
    if a.role == "C" and not s.get("build_ready"):
        return bad("chat C needs `build-ready <dir>` first; implementation cannot start from memory")
    if a.role == "C" and not (Path(a.dir) / "BUILD-HANDOFF.md").exists():
        return bad("BUILD-HANDOFF.md missing; run `build-ready <dir>` to regenerate the chat C packet")
    print(brief_text(a.dir, s, a.role))
    return ok("brief generated from disk (role %s)" % a.role)


def validate_shared_contracts(d, recs, strict=True):
    """The five extra records that let the two tracks stay compatible."""
    errors = []
    contracts = [r for r in recs if r["kind"] == "contract"]
    for t in TRACKS:
        if not any(r["from"] == t for r in contracts):
            errors.append("%s has no data/API contract record" % t)
    if not any(r["from"] == "system" or r["from"] in TRACKS for r in recs if r["kind"] == "term"):
        errors.append("no glossary/term record (canonical word + banned synonyms)")
    for r in recs:
        if r["kind"] == "term" and not re.search(r"copy\s*:\s*\S", r["text"], re.I):
            errors.append("term record %s has no non-empty copy string" % r["id"])
    for t in TRACKS:
        kills = killed_ideas(d, t)
        kr = [r for r in recs if r["kind"] == "killed" and r["from"] == t]
        if not kr:
            errors.append("%s has no killed-ideas record (use `K: none - ...` if none)" % t)
        elif kills:
            named = " ".join(r["text"] for r in kr)
            for iid in kills:
                if iid not in named:
                    errors.append("%s killed idea %s not recorded in SHARED.md" % (t, iid))
        elif not any("none" in r["text"].lower() for r in kr):
            errors.append("%s records killed ideas but does not say `K: none`" % t)
    gates = [r for r in recs if r["kind"] == "gate"]
    for tier, items in parse_checklist(d, "back").items():
        if items and not any(re.search(r"\b" + tier + r"\b", r["text"], re.I) for r in gates):
            errors.append("tier %s has no testability gate record" % tier)
    for r in gates:
        if not re.search(r"UI\s*:", r["text"], re.I):
            errors.append("gate %s has no `UI:` condition" % r["id"])
    env = dict(parse_env(d))
    for key in ("path", "command", "version"):
        if not env.get(key):
            errors.append("environment missing `%s` in SHARED.md" % key)
    return errors


def cmd_build_ready(a):
    s = load(a.dir)
    if s.get("build_ready") and (Path(a.dir) / "BUILD-HANDOFF.md").exists():
        return ok("build packet already exists: BUILD-HANDOFF.md")
    if not s.get("front_opened"):
        return bad("front chat was never opened (`open-front <dir>`)")
    b, f = s["tracks"]["back"], s["tracks"]["front"]
    if not (b["converged"] and f["converged"]):
        return bad("both tracks must converge before the build chat starts")
    if b["phase"] not in ("IMPL", "DONE") or f["phase"] not in ("DESIGN", "MOCKUP", "DONE"):
        return bad("build needs back at IMPL+ and front at DESIGN+: got %s / %s" % (b["phase"], f["phase"]))
    recs = parse_shared(a.dir)
    for t in TRACKS:
        if not any(r["from"] == t and r["kind"] == "handoff" for r in recs):
            return bad("%s chat has no handoff record in SHARED.md" % t)
        if not any(r["from"] == t and r["kind"] == "decision" for r in recs):
            return bad("%s chat has no decision record in SHARED.md" % t)
    if any(r["kind"] == "open" and r["status"] == "open" for r in recs):
        return bad("unresolved open records in SHARED.md: " +
                   ", ".join(r["id"] for r in recs if r["kind"] == "open" and r["status"] == "open"))
    ui_pairs = ui_map(a.dir)
    ui_recs = [r for r in recs if r["kind"] == "ui"]
    for tier, cid, surface in ui_pairs:
        if not any(cid in r["text"] for r in ui_recs):
            return bad("%s needs a UI surface (%s) but no shared `ui` record names it" % (cid, surface))
    for r in ui_recs:
        if not re.search(r"C-\d+", r["text"]) or not re.search(r"D-\d+|button|screen|control", r["text"], re.I):
            return bad("ui record %s must name a C-xx feature and a D-xx/control" % r["id"])
    extra_errors = validate_shared_contracts(a.dir, recs)
    if extra_errors:
        return bad("shared contract incomplete: " + "; ".join(extra_errors[:4]))
    red = redaction_issues(a.dir)
    if red:
        return bad("redaction scan failed: " + "; ".join(red[:4]))
    de = design_errors(a.dir)
    if de:
        return bad("back design incomplete: " + "; ".join(de[:4]))
    cl = parse_checklist(a.dir, "back")
    if not any(cl.values()):
        return bad("back checklist is empty")
    if not (Path(a.dir) / "back/impl/TESTS.md").exists():
        return bad("back/impl/TESTS.md missing")
    if f["phase"] in ("MOCKUP", "DONE"):
        ds = parse_decisions(a.dir)
        if any(x["state"] != "locked" for x in ds):
            return bad("front decisions not all locked")
    ideas = parse_ideas(a.dir, "back")
    targets = {i["id"]: i["f"].get("target", "").strip().lower() for i in ideas}
    kept = {i["id"] for i in ideas if i["f"].get("status", "").lower() == "kept"}
    effects = [e for r in parse_research(a.dir, "back") for e in r["effects"]]
    kept |= {eid for eid, status, _ in effects if status == "kept"}
    for iid in sorted(kept):
        if targets.get(iid, "") not in ("demo-1", "future"):
            return bad("kept idea %s needs - target: demo-1 | future" % iid)
    for tier in TIERS:
        for item in cl.get(tier, []):
            if item["f"].get("demo", "").strip() not in ("1", "later"):
                return bad("%s needs | demo: 1 | or | demo: later |" % item["id"])
    if not any(item["f"].get("demo", "").strip() == "1"
               for tier in TIERS for item in cl.get(tier, [])):
        return bad("at least one back checklist item needs | demo: 1 |")
    write_demo_scope(a.dir, s)
    s["build_ready"] = True
    event(a.dir, s, "system", "BUILD-HANDOFF.md generated for chat C")
    save(a.dir, s)
    packet = brief_text(a.dir, s, "C")
    packet += "\n## Design artifact\n\n- back/DESIGN.md — authoritative design and fenced data/API contract.\n"
    packet += "\n## Build order from the checklist\n\n"
    for tier in TIERS:
        items = cl.get(tier, [])
        if items:
            packet += "- %s (%s): %s\n" % (tier, TIER_NAMES[tier], ", ".join(x["id"] for x in items))
    packet += "\n## Test plan\n\n" + (Path(a.dir) / "back/impl/TESTS.md").read_text(encoding="utf-8")
    wf(Path(a.dir) / "BUILD-HANDOFF.md", packet)
    return ok("BUILD-HANDOFF.md written — chat C can start with no prior context")


def cmd_brain_done(a):
    s = load(a.dir); tr = s["tracks"][a.track]
    if not need_phase(s, a.track, "BRAIN"): return 1
    if not s.get("intake_done"):
        return bad("intake gate not done: fill CHARTER.md ## Intake and run `intake-done <dir>`")
    c = tr["cycle"]
    if c in tr["brain_seen"]:
        return bad("cycle %d already has a brainstorm pass; advance research first" % c)
    if not parse_ideas(a.dir, a.track):
        return bad("IDEAS.md has no ideas. Write the brainstorm batch first.")
    ideas_text = (tdir(a.dir, a.track) / "IDEAS.md").read_text(encoding="utf-8")
    if not any(int(m[1]) == c for m in BRAIN_PASS.finditer(ideas_text)):
        return bad("IDEAS.md has no `brain pass: cycle %d` line. Record the pass first." % c)
    tr["brain_seen"].append(c)
    tr["phase"] = "RESEARCH"
    event(a.dir, s, a.track, "brain pass cycle %d done -> research" % c)
    save(a.dir, s)
    return ok("brain pass recorded for cycle %d; now RESEARCH" % c)


def cmd_research_done(a):
    s = load(a.dir); tr = s["tracks"][a.track]
    if not need_phase(s, a.track, "RESEARCH"): return 1
    c = tr["cycle"]
    if c not in tr["brain_seen"]:
        return bad("no brainstorm pass recorded for cycle %d" % c)
    if c in tr["research_seen"]:
        return bad("cycle %d already has a research pass" % c)
    rs = [r for r in parse_research(a.dir, a.track) if r["cycle"] == c]
    if not rs:
        return bad("RESEARCH.md has no entry for cycle %d" % c)
    n, ch, total = delta(a.dir, a.track, c)
    tr["research_seen"].append(c)
    tr["last_delta"] = {"cycle": c, "new": n, "changed": ch, "total": total}
    tr["cycles_completed"] += 1
    tr["cycle"] = c + 1
    tr["phase"] = "BRAIN"
    event(a.dir, s, a.track, "research cycle %d done: new=%d changed=%d" % (c, n, ch))
    if n == 0 and ch == 0:
        event(a.dir, s, a.track,
              "SUSPICIOUS zero-idea cycle %d: no ideas added and no effects; convergence candidate" % c)
    save(a.dir, s)
    verdict = "CONVERGED candidate" if total == 0 else "loop again"
    return ok("cycle %d delta: %d new, %d killed/changed (%s); back at BRAIN cycle %d"
              % (c, n, ch, verdict, c + 1))


def cmd_converge(a):
    s = load(a.dir); tr = s["tracks"][a.track]
    if not need_phase(s, a.track, "BRAIN"): return 1
    if tr["cycles_completed"] < 1:
        return bad("no completed research cycle yet")
    forced = bool(getattr(a, "force", False))
    why = getattr(a, "why", "").strip()
    if forced:
        if not why:
            return bad("converge --force needs --why with a recorded reason")
        if why.startswith("(") or why.lower() in ("pending", "n/a", "none"):
            return bad("converge --force needs a real reason, not a placeholder")
    else:
        if not tr["last_delta"] or tr["last_delta"]["total"] != 0:
            d = tr["last_delta"]
            return bad("last cycle still had change (new=%s changed=%s). Research again."
                       % (d["new"] if d else "?", d["changed"] if d else "?"))
        errors = convergence_guard(a.dir, a.track)
        if errors:
            return bad("convergence guard failed: " + "; ".join(errors[:4]))
    tr["converged"] = True
    tr["phase"] = "SCRUTINY"
    if forced:
        tr["converge_forced"] = {"why": why, "cycles": tr["cycles_completed"]}
        event(a.dir, s, a.track, "FORCED convergence after %d cycles -> scrutiny; why: %s"
              % (tr["cycles_completed"], why[:120]))
    else:
        event(a.dir, s, a.track, "converged after %d cycles -> scrutiny" % tr["cycles_completed"])
    save(a.dir, s)
    suffix = " (FORCED: %s)" % why if forced else ""
    return ok("converged after %d cycles; now SCRUTINY (pessimistic pass)%s"
              % (tr["cycles_completed"], suffix))


def cmd_scrutiny_done(a):
    s = load(a.dir); tr = s["tracks"][a.track]
    if not need_phase(s, a.track, "SCRUTINY"): return 1
    cl = parse_checklist(a.dir, a.track)
    if not any(cl.values()):
        return bad("CHECKLIST.md has no items")
    de = validate_deps(cl)
    if de:
        return bad("invalid dependencies: " + "; ".join(de[:5]))
    sc = (tdir(a.dir, a.track) / "SCRUTINY.md").read_text(encoding="utf-8")
    if "confirmed: pending" in sc or "confirmed:" not in sc:
        return bad("SCRUTINY.md needs user sign-off (`confirmed: <name>`)")
    if a.track == "back" and not (Path(a.dir) / "back/impl/TESTS.md").exists():
        return bad("back/impl/TESTS.md is missing")
    if a.track == "back":
        design_err = design_errors(a.dir)
        if design_err:
            return bad("back design incomplete: " + "; ".join(design_err[:4]))
    tr["phase"] = "IMPL" if a.track == "back" else "DESIGN"
    if a.track == "back":
        tr["tier"] = "T1"
    event(a.dir, s, a.track, "scrutiny signed off -> " + tr["phase"])
    save(a.dir, s)
    return ok("scrutiny accepted; %s track now %s" % (a.track, tr["phase"]))


def require_build(a, s):
    if not s.get("build_ready"):
        print("BLOCKED: implementation belongs to chat C. Write the shared handoffs and run "
              "`build-ready <dir>` first; chat C then reads BUILD-HANDOFF.md with no context.",
              file=sys.stderr)
        return False
    if not (Path(a.dir) / "BUILD-HANDOFF.md").exists():
        print("BLOCKED: BUILD-HANDOFF.md missing; run `build-ready <dir>` to regenerate the chat C packet.",
              file=sys.stderr)
        return False
    return True


def cmd_item_done(a):
    s = load(a.dir); tr = s["tracks"]["back"]
    if not need_phase(s, "back", "IMPL"): return 1
    if not require_build(a, s): return 1
    cid = a.id.upper()
    cl = parse_checklist(a.dir, "back")
    allitems = [x for v in cl.values() for x in v]
    allids = [x["id"] for x in allitems]
    if cid not in allids:
        return bad("unknown checklist item " + cid)
    item = next(x for x in allitems if x["id"] == cid)
    missing = [x for x in parse_deps(item) if x not in tr["items"]]
    if missing:
        return bad("%s is blocked by unfinished dependenc%s: %s"
                   % (cid, "y" if len(missing) == 1 else "ies", ", ".join(missing)))
    rec = logged(a.dir).get(cid, {})
    if rec.get("status") != "pass":
        return bad("impl/LOG.md has no passing block for %s (found %s)"
                   % (cid, rec.get("status") or "none"))
    if not rec.get("research"):
        return bad("impl/LOG.md block for %s has no `research:` note" % cid)
    ev = verify_test_evidence(a.dir, rec)
    if ev:
        return bad("test evidence for %s invalid: %s" % (cid, ev))
    tr["items"][cid] = "done"
    event(a.dir, s, "back", "%s done (test evidence verified, not executed by engine)" % cid)
    save(a.dir, s)
    return ok("%s marked done" % cid)


def adversarial_report_path(d, tier):
    return Path(d) / ("back/impl/verify/%s-adversarial.md" % tier)


def verify_path(d, tier=None):
    """Tier-scoped verification artifact. The root VERIFY.md is a latest copy."""
    if tier is None:
        tier = load(d)["tracks"]["back"].get("tier", "T1")
    return Path(d) / ("back/impl/verify/%s-VERIFY.md" % tier)


def latest_verify_path(d):
    return Path(d) / "VERIFY.md"


def gate_review_path(d, tier):
    return Path(d) / ("back/impl/verify/%s-gate-review.md" % tier)


def write_gate_review(d, tier, by, demo=False):
    risks = parse_risks(d)
    risk_lines = ["- " + r["id"] + ": " + r["text"] for r in risks] or ["- none recorded"]
    lines = ["# Gate review — %s" % tier, "",
             "Date: " + now(), ""]
    if demo:
        lines += ["Demo: 1", ""]
    lines += ["## Artifacts reviewed", "",
             "- back/CHECKLIST.md", "- back/impl/TESTS.md",
             "- back/impl/verify/%s-VERIFY.md" % tier,
             "- back/impl/verify/%s-adversarial.md" % tier, "",
             "## Evidence", "",
             "- The tier VERIFY.md contains the test command, raw output digest, probes and tested/untested lists.",
             "- Adversarial report result: PASS.", "",
             "## Risks", ""] + risk_lines + ["",
             "## Decision", "", "APPROVED — user tested this tier and signed off.", "",
             "## Conditions", "", "- Proceed to the next tier only under the recorded checklist.",
             "", "## Sign-off", "", "- Approved by: " + by, ""]
    wf(gate_review_path(d, tier), "\n".join(lines) + "\n")


def demo_acceptance_path(d):
    return Path(d) / "DEMO-ACCEPTANCE.md"


def write_demo_acceptance(d, tier, by, decision):
    defects = parse_defects(d)
    dlines = ["- %s: %s" % (x.get("id", "DF"), x.get("text", "")) for x in defects]
    dlines = dlines or ["- none recorded"]
    vpath = verify_path(d, tier)
    label = {"accept": "ACCEPTED", "conditional": "CONDITIONAL", "reject": "REJECTED"}[decision]
    lines = ["# Demo 1 acceptance — %s" % tier, "", "Date: " + now(), "",
             "## Evidence", "", "- %s" % vpath.as_posix(),
             "- %s" % adversarial_report_path(d, tier).as_posix(), "",
             "## Tested", "", "- see %s" % vpath.as_posix(), "",
             "## Defect disposition", ""] + dlines + ["",
             "## Decision", "", "Decision: " + label, "",
             "## Sign-off", "", "- by: " + by, ""]
    if decision == "conditional":
        lines += ["## Conditions", "",
                  "- Conditional acceptance; close listed defects before the next version.", ""]
    wf(demo_acceptance_path(d), "\n".join(lines) + "\n")


def demo_decision(d):
    f = demo_acceptance_path(d)
    if not f.exists():
        return "none"
    m = re.search(r"(?m)^Decision:\s*(\S+)", f.read_text(encoding="utf-8"))
    return m[1] if m else "unknown"


def impl_diff(d):
    """Bounded, deterministic manifest of implementation files (no git needed)."""
    roots = [Path(d) / "back/impl/src", Path(d) / "back/impl/tests/output"]
    files = []
    for root in roots:
        if root.exists():
            files += [p for p in root.rglob("*") if p.is_file()]
    files = sorted(files)[:40]
    rows = []
    for p in files:
        b = p.read_bytes()
        rows.append("- %s | %d B | sha256:%s" % (
            p.relative_to(Path(d)).as_posix(), len(b), hashlib.sha256(b).hexdigest()[:16]))
    return rows or ["(no implementation files found)"]


def safe_output_path(d, rel):
    base = Path(d).resolve()
    p = Path(rel)
    if not p.is_absolute():
        p = base / p
    p = p.resolve()
    try:
        p.relative_to(base)
    except ValueError:
        return None, "test-output path is outside the project"
    if not p.is_file():
        return None, "test-output file missing: " + rel
    if p.stat().st_size == 0:
        return None, "test-output file is empty: " + rel
    return p, None


def verify_probes(d, item, rec, tests, digest, out, command, raw_text, diff_rows):
    """Deterministic attempts to disprove one item's acceptance evidence.

    These are static checks. The engine never executes the recorded command.
    """
    cid = item["id"]
    probes = []

    def add(name, ok_flag, detail):
        probes.append((name, "not disproven" if ok_flag else "FALSIFIED", detail))

    dw = item["f"].get("done_when", "").strip()
    add("acceptance text present", bool(dw), "done_when=%r" % dw)
    add("LOG.md pass block", rec.get("status") == "pass", "status=%s" % rec.get("status", "none"))
    add("implementation research note", bool(rec.get("research")),
        "research=%s" % ("recorded" if rec.get("research") else "missing"))
    has_test = bool(re.search(r"(?m)^-\s*T-\d+\s*\|\s*" + re.escape(cid) + r"\b", tests))
    add("test id for item", has_test, "TESTS.md %s T-xx for %s" % ("has" if has_test else "has no", cid))
    add("test command recorded", bool(rec.get("test-command")),
        "command=%s" % (rec.get("test-command") or "missing"))
    rec_out = rec.get("test-output", "").strip()
    same_path = False
    if rec_out:
        rp = Path(rec_out)
        if not rp.is_absolute():
            rp = Path(d) / rp
        same_path = rp.resolve() == out.resolve()
    add("supplied output is the recorded evidence", same_path,
        "recorded=%s supplied=%s" % (rec_out or "missing", out.name))
    rec_dig = rec.get("test-digest", "").strip().lower()
    add("recorded digest matches raw output", rec_dig == digest,
        "recorded=%s computed=%s" % (rec_dig or "missing", digest))
    text = raw_text.lower()
    add("raw output has a success marker",
        bool(re.search(r"(?i)\b(ok|pass|passed|success|0 failed)\b", text)),
        "first 80 chars: %r" % raw_text[:80])
    add("raw output has no failure marker",
        not re.search(r"(?i)\b(fail|failed|error|traceback|exception)\b", text),
        "failure marker scan on %d bytes" % len(raw_text))
    add("implementation diff found files", diff_rows != ["(no implementation files found)"],
        "%d files listed" % len(diff_rows))
    return probes


def cmd_verify(a):
    """Read-only independent verification. Writes tier evidence; runs no commands."""
    s = load(a.dir); tr = s["tracks"]["back"]
    if not need_phase(s, "back", "IMPL"): return 1
    if not require_build(a, s): return 1
    tier = a.tier or tr["tier"]
    if tier not in TIERS:
        return bad("unknown tier " + tier)
    if not (Path(a.dir) / "BUILD-HANDOFF.md").exists():
        return bad("BUILD-HANDOFF.md missing")
    items = parse_checklist(a.dir, "back").get(tier, [])
    pending = [x["id"] for x in items if x["id"] not in tr["items"]]
    if pending:
        return bad("verify needs all tier items done: " + ", ".join(pending))
    if not a.test_command.strip():
        return bad("verify needs --test-command")
    out, err = safe_output_path(a.dir, a.test_output)
    if err:
        return bad(err)
    raw = out.read_bytes()
    digest = "sha256:" + hashlib.sha256(raw).hexdigest()
    excerpt = raw[:8192].decode("utf-8", "replace")
    raw_text = raw.decode("utf-8", "replace")
    tests = (Path(a.dir) / "back/impl/TESTS.md").read_text(encoding="utf-8")
    logs = logged(a.dir)
    diff_rows = impl_diff(a.dir)

    attempts, tested, not_tested = [], [], []
    for item in items:
        cid = item["id"]
        probes = verify_probes(a.dir, item, logs.get(cid, {}), tests, digest,
                               out, a.test_command.strip(), raw_text, diff_rows)
        fails = [p for p in probes if p[1] == "FALSIFIED"]
        attempts.append("- %s | done_when: %s" % (cid, item["f"].get("done_when", "") or "(missing)"))
        for name, result, detail in probes:
            attempts.append("  - probe: %s | result: %s | %s" % (name, result, detail))
        if fails:
            not_tested.append("%s: %s" % (cid, ", ".join(p[0] for p in fails)))
        else:
            tested.append(cid)

    artifact = ["# Independent verification — %s" % tier, "",
                "Tier: " + tier, "",
                "Scope: static evidence probes. The engine does not execute commands.", "",
                "Test command: " + a.test_command.strip(), "",
                "Raw output: " + a.test_output, "",
                "Raw output digest: " + digest, "",
                "## Raw output excerpt", "```", excerpt, "```", "",
                "## Implementation diff", ""]
    artifact += diff_rows
    artifact += ["", "## Counterexample attempts", ""]
    artifact += attempts or ["(no done_when conditions found)"]
    artifact += ["", "## Tested", ""]
    artifact += ["- " + c for c in tested] or ["(none)"]
    artifact += ["", "## Not tested", ""]
    artifact += ["- " + c for c in not_tested] or ["(none)"]
    artifact += ["", "Result: %s" % ("PASS" if items and not not_tested else "FAIL"), ""]
    text = "\n".join(artifact) + "\n"
    wf(verify_path(a.dir, tier), text)
    wf(latest_verify_path(a.dir), text)
    event(a.dir, s, "back", "verify %s: %d tested, %d not static-falsified" % (
        tier, len(tested), len(not_tested)))
    save(a.dir, s)
    return ok("verify %s: %d tested, %d not statically verified (see %s)" % (
        tier, len(tested), len(not_tested), verify_path(a.dir, tier).as_posix()))


def run_adversarial(d, tier):
    """Read-only sanity attacks on one tier. Writes only its evidence report."""
    items = parse_checklist(d, "back").get(tier, [])
    tests = (Path(d) / "back/impl/TESTS.md").read_text(encoding="utf-8")
    log = logged(d)
    attempts = []
    failures = []
    for item in items:
        cid = item["id"]
        attempts.append("Try to falsify %s acceptance: done_when=%r" % (
            cid, item["f"].get("done_when", "")))
        if not item["f"].get("done_when"):
            failures.append("%s has no done_when" % cid)
        attempts.append("Try to falsify %s test coverage in TESTS.md" % cid)
        if cid not in tests:
            failures.append("%s has no test id in TESTS.md" % cid)
        attempts.append("Try to falsify %s evidence and dependencies" % cid)
        rec = log.get(cid, {})
        if rec.get("status") != "pass":
            failures.append("%s log is not pass" % cid)
        ev = verify_test_evidence(d, rec)
        if ev:
            failures.append("%s %s" % (cid, ev))
    if not items:
        attempts.append("Try to find a tier with no items")
        failures.append("tier %s has no items to attack" % tier)
    raw = ["# Adversarial verification — %s" % tier, "",
           "Attempts: %d" % len(attempts), "", "## Attempts", ""]
    raw += ["- " + a for a in attempts]
    raw += ["", "## Raw output", ""]
    raw += attempts or ["(no attempts recorded)"]
    raw += ["", "Failures: %d" % len(failures)]
    raw += ["- " + f for f in failures]
    raw += ["", "Result: %s" % ("PASS" if not failures else "FAIL"), ""]
    return attempts, failures, "\n".join(raw) + "\n"


def cmd_adversarial(a):
    s = load(a.dir); tr = s["tracks"]["back"]
    if not need_phase(s, "back", "IMPL"): return 1
    if not require_build(a, s): return 1
    tier = a.tier or tr["tier"]
    if tier not in TIERS:
        return bad("unknown tier " + tier)
    attempts, failures, text = run_adversarial(a.dir, tier)
    wf(adversarial_report_path(a.dir, tier), text)
    event(a.dir, s, "back", "adversarial pass %s: %d attempts, %d failures" % (
        tier, len(attempts), len(failures)))
    save(a.dir, s)
    if failures:
        return bad("adversarial pass FAILED for %s: %s" % (tier, "; ".join(failures[:3])))
    return ok("adversarial pass %s: %d attempts, 0 failures" % (tier, len(attempts)))


def cmd_tier_approve(a):
    s = load(a.dir); tr = s["tracks"]["back"]
    if not need_phase(s, "back", "IMPL"): return 1
    if not require_build(a, s): return 1
    if not a.by.strip():
        return bad("tier approval needs --by <name> (the user must test this tier)")
    decision = getattr(a, "decision", "accept").strip().lower()
    if decision not in ("accept", "conditional", "reject"):
        return bad("decision must be accept|conditional|reject")
    cur = tr["tier"]
    items = parse_checklist(a.dir, "back").get(cur, [])
    pending = [x["id"] for x in items if x["id"] not in tr["items"]]
    if pending:
        return bad("tier %s not finished: %s" % (cur, ", ".join(pending)))
    adv = adversarial_report_path(a.dir, cur)
    if not adv.exists():
        return bad("tier %s has no adversarial verification; run `adversarial <dir>` first" % cur)
    at = adv.read_text(encoding="utf-8")
    if "## Attempts" not in at or "## Raw output" not in at or "Result: PASS" not in at:
        return bad("adversarial report for %s is incomplete or failed" % cur)
    if not re.search(r"(?m)^- Try to ", at):
        return bad("adversarial report for %s has no counterexample attempt" % cur)
    vf = verify_path(a.dir, cur)
    if not vf.exists():
        return bad("tier %s has no %s; run `verify <dir> --tier %s` first"
                   % (cur, vf.as_posix(), cur))
    vt = vf.read_text(encoding="utf-8")
    if "Tier: %s" % cur not in vt or "Result: PASS" not in vt:
        return bad("VERIFY.md is missing or failed for tier %s" % cur)
    for section in ("## Counterexample attempts", "## Not tested", "Raw output digest:"):
        if section not in vt:
            return bad("VERIFY.md lacks %s" % section)
    demo_signoff = cur == demo_tier(a.dir)
    marker = " | DEMO 1 SIGN-OFF" if demo_signoff else ""
    write_gate_review(a.dir, cur, a.by, demo=demo_signoff)
    if demo_signoff:
        write_demo_acceptance(a.dir, cur, a.by, decision)
        if decision == "reject":
            event(a.dir, s, "back", "DEMO 1 REJECTED by %s; see DEMO-ACCEPTANCE.md" % a.by)
            save(a.dir, s)
            return bad("demo 1 rejected by %s; tier not advanced" % a.by)
    tr["tier_approved"][cur] = a.by
    i = TIERS.index(cur)
    if i + 1 >= len(TIERS):
        tr["phase"] = "DONE"
        event(a.dir, s, "back", "all tiers approved by %s%s -> DONE" % (a.by, marker))
        save(a.dir, s)
        return ok("all tiers approved by %s; back track DONE" % a.by)
    tr["tier"] = TIERS[i + 1]
    event(a.dir, s, "back", "tier %s approved by %s%s -> %s" % (cur, a.by, marker, tr["tier"]))
    save(a.dir, s)
    return ok("tier %s approved by %s; next tier %s (%s)"
              % (cur, a.by, tr["tier"], TIER_NAMES[tr["tier"]]))


def cmd_design_done(a):
    s = load(a.dir); tr = s["tracks"]["front"]
    if not need_phase(s, "front", "DESIGN"): return 1
    ds = parse_decisions(a.dir)
    if not ds:
        return bad("DECISIONS/index.md has no decisions")
    open_ = [x["id"] for x in ds if x["state"] != "locked"]
    if open_:
        return bad("unlocked decisions: " + ", ".join(open_))
    if not any(x["kind"] == "visual" for x in ds):
        return bad("at least one visual decision with previews is expected")
    for x in ds:
        if not x["f"].get("chosen") or not x["f"].get("confirmed"):
            return bad("%s needs chosen: and confirmed:" % x["id"])
    tr["phase"] = "MOCKUP"
    event(a.dir, s, "front", "%d decisions locked -> mockup" % len(ds))
    save(a.dir, s)
    return ok("%d decisions locked; front track now MOCKUP" % len(ds))


def cmd_mockup_done(a):
    s = load(a.dir); tr = s["tracks"]["front"]
    if not need_phase(s, "front", "MOCKUP"): return 1
    f = Path(a.dir) / "front/MOCKUP/index.html"
    if not f.exists() or f.stat().st_size < 200:
        return bad("front/MOCKUP/index.html missing or under 200 bytes")
    tr["phase"] = "DONE"
    event(a.dir, s, "front", "mockup assembled -> DONE")
    save(a.dir, s)
    return ok("mockup in place; front track DONE")


def cmd_reopen_brain(a):
    s = load(a.dir); tr = s["tracks"][a.track]
    if not a.why.strip():
        return bad("reopening needs --why <reason>")
    old = tr["phase"]
    tr["phase"] = "BRAIN"
    tr["converged"] = False
    tr["cycle"] += 1
    tr["last_delta"] = None
    event(a.dir, s, a.track, "REOPEN %s -> BRAIN cycle %d: %s" % (old, tr["cycle"], a.why))
    save(a.dir, s)
    return ok("reopened %s track at cycle %d (reason recorded)" % (a.track, tr["cycle"]))


def cmd_reopen_decision(a):
    s = load(a.dir)
    tr = s["tracks"]["front"]
    if tr["phase"] not in ("DESIGN", "MOCKUP", "DONE"):
        return bad("reopen-decision allowed in DESIGN/MOCKUP/DONE, currently " + tr["phase"])
    f = Path(a.dir) / "front/DECISIONS/index.md"
    t = f.read_text(encoding="utf-8")
    m = re.search(r"(?m)^##\s+" + re.escape(a.id.upper()) + r"\s*\|.*$", t)
    if not m:
        return bad("unknown decision " + a.id)
    line = m[0]
    if not line.rstrip().endswith("locked"):
        return bad(a.id + " is not locked")
    f.write_text(t.replace(line, re.sub(r"locked\s*$", "open", line), 1), encoding="utf-8")
    tr["phase"] = "DESIGN"
    event(a.dir, s, "front", "reopened decision %s: %s" % (a.id.upper(), a.why or "no reason given"))
    save(a.dir, s)
    return ok("%s reopened; make new previews and re-lock" % a.id.upper())


def cmd_finish(a):
    s = load(a.dir)
    if s.get("no_go"):
        return bad("project is NO-GO; see NO-GO.md")
    not_done = [t for t in TRACKS if s["tracks"][t]["phase"] != "DONE"]
    if not_done:
        return bad("still working: " + ", ".join(not_done))
    cl = parse_checklist(a.dir, "back")
    n = sum(len(v) for v in cl.values())
    out = [
        "# First version — %s\n" % s["title"],
        "Both tracks reached DONE on %s.\n" % now(),
        "## What was built\n- %d backend checklist items, all tier-approved.\n" % n,
        "- Front-end mockup: front/MOCKUP/index.html (from locked decisions).\n",
        "## User test gates passed\n",
    ]
    out += ["- %s by %s\n" % (k, v) for k, v in s["tracks"]["back"]["tier_approved"].items()]
    out += ["\n## Where to continue\n- Open questions and any reopened ideas remain in back/IDEAS.md.\n",
            "- Reopen either track with `reopen-brain --track ... --why ...`.\n"]
    secs = demo_scope_sections(a.dir)
    d1 = [l for l in secs.get("demo 1 checklist", []) + secs.get("demo 1 ideas", []) if l.strip()]
    fut = [l for l in secs.get("future checklist", []) + secs.get("future ideas", []) if l.strip()]
    out += ["\n## Demo 1 scope\n"]
    out += ([l + "\n" for l in d1] or ["- (none)\n"])
    out += ["\n## Future versions\n"]
    out += ([l + "\n" for l in fut] or ["- (none)\n"])
    dec = demo_decision(a.dir)
    out += ["\n## Demo acceptance\n", "- Decision: %s\n" % dec]
    wf(Path(a.dir) / "FIRST-VERSION.md", "".join(out))
    env = dict(parse_env(a.dir))
    killed = [r["text"] for r in parse_shared(a.dir) if r["kind"] == "killed"]
    hand = ["# Handover — %s" % s["title"], "", "Date: " + now(), "",
            "## How to run", "",
            "- Path: " + (env.get("path") or "see SHARED.md Environment"),
            "- Command: " + (env.get("command") or "see SHARED.md Environment"), "",
            "## Rollback / restore", "",
            "- Keep a copy of the project folder before applying changes.",
            "- Restore the previous folder copy to roll back; local data files stay in the project.", "",
            "## Known limits", "",
            "- See DEFECTS.md if present; otherwise no known defects recorded.", "",
            "## What was not built", ""]
    hand += ["- " + k for k in killed] or ["- See back/IDEAS.md for parked and killed ideas."]
    if (Path(a.dir) / "DEMO-LOG.md").exists() or (Path(a.dir) / "DEMO-REVIEW.md").exists():
        hand += ["", "## Demo feedback", "",
                 "- DEMO-LOG.md: observations recorded after the first version.",
                 "- DEMO-REVIEW.md: recommendations only; it never decides scope."]
    else:
        hand += ["", "## Demo feedback", "", "- No demo feedback recorded yet."]
    hand += ["", "## Demo acceptance", "", "- Decision: " + demo_decision(a.dir)]
    hand += ["", "## Artifacts", "", "- FIRST-VERSION.md", "- VERIFY.md", "- back/DESIGN.md", ""]
    wf(Path(a.dir) / "HANDOVER.md", "\n".join(hand))
    event(a.dir, s, "system", "first version and handover recorded")
    save(a.dir, s)
    return ok("FIRST-VERSION.md and HANDOVER.md written")


def cmd_check(a):
    s = load(a.dir)
    errs = []
    base = Path(a.dir)
    if not (base / "CHARTER.md").exists():
        errs.append("CHARTER.md missing")
    if not (base / "SHARED.md").exists():
        errs.append("SHARED.md missing — chats have no shared memory")
    if s.get("build_ready") and not (base / "BUILD-HANDOFF.md").exists():
        errs.append("build_ready set but BUILD-HANDOFF.md missing")
    if (s["tracks"]["back"]["items"] or s["tracks"]["back"]["tier_approved"]) and not s.get("build_ready"):
        errs.append("implementation happened without the chat C handoff")
    if s.get("no_go") and not (base / "NO-GO.md").exists():
        errs.append("no_go set but NO-GO.md missing")
    if s.get("build_ready") and not (base / "DEMO-SCOPE.md").exists():
        errs.append("build_ready set but DEMO-SCOPE.md missing")
    if (base / "DEMO-LOG.md").exists():
        _entries, demo_errs = parse_demo_log(base)
        errs.extend(demo_errs)
    if (base / "DEMO-REVIEW.md").exists() and not (base / "DEMO-LOG.md").exists():
        errs.append("DEMO-REVIEW.md present but DEMO-LOG.md missing")
    _imps, imp_errs = parse_improvements(base)
    errs.extend(imp_errs)
    _incs, inc_errs = parse_incidents(base)
    errs.extend(inc_errs)
    for f in incident_dir(base).glob("INC-*-postmortem.md"):
        pt = f.read_text(encoding="utf-8")
        for section in ("## Cause", "## Actions", "## Lessons"):
            if section not in pt:
                errs.append("%s lacks %s" % (f.name, section))
    dt = demo_tier(base)
    if dt in s["tracks"]["back"]["tier_approved"]:
        if not demo_acceptance_path(base).exists():
            errs.append("demo tier approved but DEMO-ACCEPTANCE.md missing")
        elif demo_decision(base) == "REJECTED":
            errs.append("demo 1 rejected; acceptance not recorded")
    if not s.get("intake_done") and any(s["tracks"][t]["phase"] != "BRAIN" for t in TRACKS):
        errs.append("track moved past BRAIN without intake-done")
    if (base / "RISKS.md").exists() and not parse_risks(base):
        errs.append("RISKS.md present but no valid R-xx lines")
    if (base / "DEFECTS.md").exists() and not parse_defects(base):
        errs.append("DEFECTS.md present but no valid DF-xx lines")
    for t in ([a.track] if a.track != "both" else TRACKS):
        tr = s["tracks"][t]
        bd = tdir(base, t)
        ph = tr["phase"]
        idx = PHASES[t].index(ph)
        if idx >= 1 and not parse_ideas(base, t):
            errs.append("%s: past BRAIN but no ideas" % t)
        if tr["cycles_completed"] > 0:
            for c in tr["research_seen"]:
                if not any(r["cycle"] == c for r in parse_research(base, t)):
                    errs.append("%s: research cycle %d recorded but missing" % (t, c))
        if idx >= 2 and not any(parse_checklist(base, t).values()):
            errs.append("%s: past scrutiny but no checklist items" % t)
        if t == "back" and idx >= PHASES[t].index("IMPL"):
            tg = parse_checklist(base, t)
            allids = {x["id"] for v in tg.values() for x in v}
            if not (base / "back/impl/TESTS.md").exists():
                errs.append("back: TESTS.md missing in IMPL")
            for cid, st in tr["items"].items():
                if cid not in allids:
                    errs.append("back: done item %s not in checklist" % cid)
                rec = logged(base).get(cid, {})
                if rec.get("status") != "pass":
                    errs.append("back: %s done without logged test pass" % cid)
                if not rec.get("research"):
                    errs.append("back: %s done without recorded implementation research" % cid)
                ev = verify_test_evidence(base, rec)
                if ev:
                    errs.append("back: %s invalid test evidence: %s" % (cid, ev))
        if t == "front" and ph == "MOCKUP":
            ds = parse_decisions(base)
            if any(x["state"] != "locked" for x in ds):
                errs.append("front: unlocked decision in MOCKUP")
    lines = ["# Verification record", "", "Checked: " + now(),
             "Back: " + s["tracks"]["back"]["phase"],
             "Front: " + s["tracks"]["front"]["phase"], ""]
    if errs:
        lines.append("Result: FAIL")
        lines += ["- " + e for e in errs]
        for e in errs:
            print("ERROR: " + e)
        wf(Path(a.dir) / "VERIFICATION.md", "\n".join(lines) + "\n")
        return 1
    lines.append("Result: PASS — 0 errors, state and artifacts consistent")
    wf(Path(a.dir) / "VERIFICATION.md", "\n".join(lines) + "\n")
    return ok("state and artifacts consistent (back=%s, front=%s) — recorded in VERIFICATION.md"
              % (s["tracks"]["back"]["phase"], s["tracks"]["front"]["phase"]))


# --------------------------------------------------------------- demo loop
def cmd_demo_log(a):
    s = load(a.dir)
    if s.get("no_go"):
        return bad("project is NO-GO; see NO-GO.md")
    base = Path(a.dir)
    if not (base / "FIRST-VERSION.md").exists():
        return bad("demo-log needs FIRST-VERSION.md (demo follows the first version)")
    subject = a.subject.strip().upper()
    if not re.fullmatch(r"C-\d+|I-\d+|GENERAL", subject):
        return bad("--subject must be C-xx, I-xx or general")
    subject = "general" if subject == "GENERAL" else subject
    kind = a.kind.strip().lower()
    if kind not in ("used", "unused", "friction", "defect", "new-idea"):
        return bad("--kind must be used|unused|friction|defect|new-idea")
    count = a.count
    if count is not None and not re.fullmatch(r"-?\d+", count.strip()):
        return bad("--count must be an integer")
    red = redaction_labels(a.note)
    if red:
        return bad("demo note looks like %s; redact it" % ", ".join(red))
    f = base / "DEMO-LOG.md"
    n = 0
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^##\s+L-(\d+)\b", line, re.I)
            if m:
                n = max(n, int(m[1]))
    if not f.exists():
        wf(f, "# Demo log — %s\n\n" % s["title"])
    line = "## L-%03d | %s | %s" % (n + 1, subject, kind)
    if count is not None:
        line += " | count: %s" % count.strip()
    line += " | note: %s" % a.note.strip()
    with f.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    event(a.dir, s, "system", "demo log L-%03d added (%s, %s)" % (n + 1, subject, kind))
    save(a.dir, s)
    return ok("DEMO-LOG.md entry L-%03d appended" % (n + 1))


def cmd_demo_review(a):
    s = load(a.dir)
    if s.get("no_go"):
        return bad("project is NO-GO; see NO-GO.md")
    base = Path(a.dir)
    if not (base / "DEMO-LOG.md").exists():
        return bad("demo-review needs DEMO-LOG.md")
    entries, errs = parse_demo_log(base)
    if errs:
        return bad("DEMO-LOG.md malformed: " + "; ".join(errs[:4]))
    if not entries:
        return bad("DEMO-LOG.md has no valid entries")
    used = [e for e in entries if e["kind"] == "used"]
    unused = [e for e in entries if e["kind"] == "unused"]
    friction = [e for e in entries if e["kind"] in ("friction", "defect")]
    ideas = [e for e in entries if e["kind"] == "new-idea"]
    used.sort(key=lambda e: int(e["f"].get("count", "0") or 0), reverse=True)
    lines = ["# Demo review — %s" % s["title"], "", "Date: " + now(), "",
             "## Most used", ""]
    lines += ["- %s: %s uses | %s" % (e["subject"], e["f"].get("count", "0"),
                                      e["f"].get("note", "")) for e in used] or ["- (none)"]
    lines += ["", "## Unused", ""]
    lines += ["- %s: %s" % (e["subject"], e["f"].get("note", "")) for e in unused] or ["- (none)"]
    lines += ["", "## Friction and defects", ""]
    lines += ["- %s (%s): %s" % (e["subject"], e["kind"], e["f"].get("note", ""))
              for e in friction] or ["- (none)"]
    lines += ["", "## New ideas", ""]
    lines += ["- %s: %s" % (e["subject"], e["f"].get("why", e["f"].get("note", "")))
              for e in ideas] or ["- (none)"]
    lines += ["", "## Recommendations", ""]
    lines.append("This review recommends only; it never decides scope.")
    for e in unused:
        lines.append("- Defer %s to a future version via a recorded decision request." % e["subject"])
    for e in friction:
        lines.append("- Record a fix decision for the %s issue on %s." % (e["kind"], e["subject"]))
    for e in ideas:
        lines.append("- Take %s into a fresh BRAIN cycle with `next-version`." % e["subject"])
    if not (unused or friction or ideas):
        lines.append("- No scope change recommended; keep the first version as delivered.")
    wf(base / "DEMO-REVIEW.md", "\n".join(lines) + "\n")
    event(a.dir, s, "system", "demo review written from %d demo log entries" % len(entries))
    save(a.dir, s)
    return ok("DEMO-REVIEW.md written from %d demo entries" % len(entries))


def cmd_next_version(a):
    s = load(a.dir)
    if s.get("no_go"):
        return bad("project is NO-GO; see NO-GO.md")
    why = a.why.strip()
    if not why:
        return bad("next-version needs --why <reason>")
    frm = a.from_demo.strip()
    if not frm:
        return bad("next-version needs --from <demo>")
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", frm).strip("-") or "1"
    base = Path(a.dir)
    if not (base / "FIRST-VERSION.md").exists():
        return bad("next-version needs FIRST-VERSION.md")
    if not (base / "DEMO-REVIEW.md").exists():
        return bad("next-version needs DEMO-REVIEW.md")
    arch = base / "history" / ("demo-" + slug)
    archived = []
    for name in ("DEMO-SCOPE.md", "DEMO-LOG.md", "DEMO-REVIEW.md"):
        src = base / name
        if src.exists():
            arch.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, arch / name)
            archived.append((arch / name).relative_to(base).as_posix())
    s["version"] = int(s.get("version", VERSION)) + 1
    for t in TRACKS:
        tr = s["tracks"][t]
        tr["phase"] = "BRAIN"
        tr["converged"] = False
        tr["cycle"] += 1
        tr["last_delta"] = None
        tr["brain_seen"] = []
        tr["research_seen"] = []
        tr["cycles_completed"] = 0
        tr["tier"] = "T1"
        tr["items"] = {}
        tr["tier_approved"] = {}
    s["build_ready"] = False
    s["front_opened"] = False
    handoff = base / "BUILD-HANDOFF.md"
    if handoff.exists():
        handoff.unlink()
    secs = demo_scope_sections(base)
    future = [l for l in secs.get("future checklist", []) + secs.get("future ideas", []) if l.strip()]
    entries, _ = parse_demo_log(base)
    newideas = ["- %s: %s" % (e["subject"], e["f"].get("why", e["f"].get("note", "")))
                for e in entries if e["kind"] == "new-idea"]
    lines = ["# Next version — %s" % s["title"], "",
             "Version: %d" % s["version"], "",
             "## Source demo", "- %s" % frm, "",
             "## Reason", "- %s" % why, "",
             "## Archived paths"]
    lines += ["- %s" % p for p in archived] or ["- (none)"]
    lines += ["", "## Future checklist and ideas", ""]
    lines += future or ["- (none)"]
    lines += ["", "## New ideas from demo log", ""]
    lines += newideas or ["- (none)"]
    imps, _ = parse_improvements(base)
    openimps = ["- %s: %s" % (x["id"], x["f"].get("text", "")) for x in imps
                if x["status"] == "open"]
    lines += ["", "## Open improvements", ""]
    lines += openimps or ["- (none)"]
    incs, _ = parse_incidents(base)
    openincs = ["- %s: %s" % (x["id"], x["title"]) for x in incs
                if x["f"].get("status", "open") == "open"]
    lines += ["", "## Open incidents", ""]
    lines += openincs or ["- (none)"]
    lines += ["", "## Instructions", "",
              "- Start a fresh BRAIN cycle on both tracks.",
              "- Do not implement until a new `build-ready` produces BUILD-HANDOFF.md.", ""]
    wf(base / "NEXT-VERSION.md", "\n".join(lines) + "\n")
    event(a.dir, s, "system", "next version %d opened from demo %s" % (s["version"], slug))
    save(a.dir, s)
    return ok("next version %d from demo %s; both tracks at BRAIN cycle %d"
              % (s["version"], slug, s["tracks"]["back"]["cycle"]))


# --------------------------------------------------------------- selftest
def selftest():
    checks = 0

    def t(cond, name):
        nonlocal checks
        checks += 1
        if not cond:
            raise AssertionError("FAILED: " + name)

    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "proj"
        a = argparse.Namespace(dir=str(d), title="chatbot")
        cmd_init(a)
        s = load(d)
        t(all(s["tracks"][x]["phase"] == "BRAIN" for x in TRACKS), "init phases")
        t((d / "front/DECISIONS/index.md").exists(), "decision index")
        t((d / "back/impl/src/.keep").exists(), "src dir")
        again = cmd_init(a)
        t(again == 0, "init idempotent")
        t(cmd_brain_done(argparse.Namespace(dir=str(d), track="back")) != 0,
          "brain blocked before intake")
        ch = d / "CHARTER.md"
        ct = ch.read_text(encoding="utf-8")
        for key, val in (("problem", "team forgets decisions"), ("who", "six-person team"),
                         ("workaround", "search chat history"), ("success-metric", "answer under a minute"),
                         ("constraint", "local files, no cloud"), ("fixed-axis", "scope"),
                         ("not-build-if", "it needs a cloud account")):
            ct = ct.replace("- %s: (fill in)" % key, "- %s: %s" % (key, val))
            ct = ct.replace("- %s: (fill in: time / budget / scope)" % key, "- %s: %s" % (key, val))
        ch.write_text(ct, encoding="utf-8")
        t(intake_errors(d) == [], "intake fields parsed")
        t(cmd_intake_done(argparse.Namespace(dir=str(d))) == 0, "intake done")

        # ---- cycle 1: diverge then research kills one idea
        wf(d / "back/IDEAS.md", IDEAS.format(track="back") +
           "## I-001 | sure | memory\n- claim: remembers chat\n- added: cycle 1\n"
           "- source: brainstorm\n- why: stop repeating\n- status: kept\n- target: demo-1\n"
           "## I-002 | like | voice replies\n- claim: speaks back\n- added: cycle 1\n"
           "- source: brainstorm\n- why: hands free\n- status: open\n"
           "## I-003 | dont | ads\n- claim: no ads\n- added: cycle 1\n"
           "- source: brainstorm\n- why: focus\n- status: open\n"
           "## I-004 | unsure | tags\n- claim: tag decisions\n- added: cycle 1\n"
           "- source: brainstorm\n- why: maybe useful\n- status: open\n"
           "## I-005 | unthought | export\n- claim: export decisions\n- added: cycle 1\n"
           "- source: assistant\n- why: unprompted idea\n- status: open\n")
        t(cmd_brain_done(argparse.Namespace(dir=str(d), track="back")) != 0, "brain needs pass marker")
        with (d / "back/IDEAS.md").open("a", encoding="utf-8") as fh:
            fh.write("- brain pass: cycle 1\n")
        t(cmd_brain_done(argparse.Namespace(dir=str(d), track="back")) == 0, "brain 1")
        t(load(d)["tracks"]["back"]["phase"] == "RESEARCH", "after brain 1")
        t(cmd_research_done(argparse.Namespace(dir=str(d), track="back")) != 0, "research needs entry")
        wf(d / "back/RESEARCH.md", RESEARCH.format(track="back") +
           "## R-001 | cycle 1 | voice APIs\n- question: can we do voice\n"
           "- findings: costly\n- sources: none\n- effects:\n"
           "  - I-002 -> killed (license cost)\n"
           "  - I-001 -> kept (memory is core)\n- new:\n")
        t(cmd_research_done(argparse.Namespace(dir=str(d), track="back")) == 0, "research 1")
        t(load(d)["tracks"]["back"]["last_delta"] ==
          {"cycle": 1, "new": 5, "changed": 2, "total": 7}, "delta 1 counts new and effects")
        t(cmd_converge(argparse.Namespace(dir=str(d), track="back")) != 0, "cannot converge with delta")

        # ---- cycle 2: silent cycle -> converge
        with (d / "back/IDEAS.md").open("a", encoding="utf-8") as fh:
            fh.write("- brain pass: cycle 2\n")
        t(cmd_brain_done(argparse.Namespace(dir=str(d), track="back")) == 0, "brain 2")
        with (d / "back/RESEARCH.md").open("a", encoding="utf-8") as fh:
            fh.write("## R-002 | cycle 2 | confirm\n- question: anything new\n"
                     "- findings: no\n- sources: none\n- effects:\n- new:\n")
        t(cmd_research_done(argparse.Namespace(dir=str(d), track="back")) == 0, "research 2")
        t(load(d)["tracks"]["back"]["last_delta"]["total"] == 0, "delta 2 zero")
        t(cmd_converge(argparse.Namespace(dir=str(d), track="back")) == 0, "converge ok")
        t("SUSPICIOUS zero-idea cycle 2" in (d / "EVENTS.md").read_text(encoding="utf-8"),
          "zero-idea cycle logged")
        guard_dir = d / "guard-fixture"; (guard_dir / "back").mkdir(parents=True)
        wf(guard_dir / "back/IDEAS.md", "## I-001 | sure | too few\n- claim: x\n- added: cycle 1\n"
           "- source: user\n- why: x\n- status: kept\n- brain pass: cycle 1\n")
        wf(guard_dir / "back/RESEARCH.md", "## R-001 | cycle 1 | x\n- question: x\n- findings: x\n"
           "- sources: x\n- effects:\n- new:\n")
        ge = convergence_guard(guard_dir, "back")
        t(any("cycle 1 has" in e for e in ge), "cycle-1 minimum enforced")
        t(any("no research effect" in e for e in ge), "kept idea needs effect")

        # ---- force escape hatch: logged, reasoned, and never silent
        fg = Path(td) / "force"
        cmd_init(argparse.Namespace(dir=str(fg), title="force"))
        fch = fg / "CHARTER.md"
        ftext = fch.read_text(encoding="utf-8")
        for key, val in (("problem", "small test"), ("who", "one user"),
                         ("workaround", "manual"), ("success-metric", "fast answer"),
                         ("constraint", "local only"), ("fixed-axis", "scope"),
                         ("not-build-if", "needs cloud")):
            ftext = ftext.replace("- %s: (fill in)" % key, "- %s: %s" % (key, val))
            ftext = ftext.replace("- %s: (fill in: time / budget / scope)" % key,
                                  "- %s: %s" % (key, val))
        fch.write_text(ftext, encoding="utf-8")
        t(cmd_intake_done(argparse.Namespace(dir=str(fg))) == 0, "force fixture intake")
        wf(fg / "back/IDEAS.md", "## I-001 | sure | one idea\n- claim: x\n- added: cycle 1\n"
           "- source: user\n- why: x\n- status: open\n- brain pass: cycle 1\n")
        wf(fg / "back/RESEARCH.md", "## R-001 | cycle 1 | x\n- question: x\n- findings: x\n"
           "- sources: x\n- effects:\n- new:\n")
        t(cmd_brain_done(argparse.Namespace(dir=str(fg), track="back")) == 0, "force fixture brain")
        t(cmd_research_done(argparse.Namespace(dir=str(fg), track="back")) == 0, "force fixture research")
        fa = lambda force, why: argparse.Namespace(dir=str(fg), track="back",
                                                   force=force, why=why)
        t(cmd_converge(fa(False, "")) != 0, "guard blocks normal converge")
        t(cmd_converge(fa(True, "")) != 0, "force needs a reason")
        t(cmd_converge(fa(True, "user accepted a narrow first slice")) == 0, "force converges")
        t("FORCED convergence" in (fg / "EVENTS.md").read_text(encoding="utf-8"),
          "forced convergence recorded")
        t(load(fg)["tracks"]["back"]["converge_forced"]["why"] ==
          "user accepted a narrow first slice", "forced reason in state")

        # ---- cross-chat contract: chat A records decisions before chat B opens
        t(cmd_open_front(argparse.Namespace(dir=str(d))) != 0, "front needs shared record")
        note = lambda tr, kind, text: cmd_note(argparse.Namespace(
            dir=str(d), track=tr, kind=kind, text=text, why="no shared conversation context"))
        t(cmd_note(argparse.Namespace(dir=str(d), track="back", kind="decision",
                                      text="x", why="")) != 0, "note needs why")
        t(note("back", "decision", "local JSON store") == 0, "back decision recorded")
        t(note("back", "handoff", "back brainstorm and research done") == 0, "back handoff")
        t(cmd_open_front(argparse.Namespace(dir=str(d))) != 0, "killed ideas must be handed off")
        t(note("back", "killed", "K: I-002 - license cost") == 0, "back killed recorded")
        t(cmd_open_front(argparse.Namespace(dir=str(d))) == 0, "open front")
        t(load(d)["front_opened"], "front opened flag")
        t(cmd_brief(argparse.Namespace(dir=str(d), role="C")) != 0, "chat C blocked early")
        t(cmd_build_ready(argparse.Namespace(dir=str(d))) != 0, "build blocked before front done")

        # ---- scrutiny -> impl -> tests -> tiers
        t(cmd_scrutiny_done(argparse.Namespace(dir=str(d), track="back")) != 0, "scrutiny needs checklist")
        wf(d / "back/SCRUTINY.md", SCRUTINY.format(track="back").replace(
            "confirmed: pending", "confirmed: Alex"))
        wf(d / "back/CHECKLIST.md", CHECKLIST.format(track="back") +
           "## T1 | foundation\n- C-01 | setup | done_when: app starts | deps: - | tests: T-01 | demo: 1\n"
           "## T2 | must\n- C-02 | memory | done_when: recalls last 5 turns | deps: C-01 | tests: T-01 | demo: later\n")
        wf(d / "back/impl/TESTS.md", TESTS.format(track="back") +
           "\n- T-01 | C-01 | functional-must | app starts\n"
           "- T-02 | C-02 | functional-must | recalls last 5 turns\n")
        des = DESIGN.replace("- (fill in)", "- local-only scope").replace("(fill in)", "local JSON, no cloud")
        des = des.replace("example: local JSON, no cloud", "example: {id: 1, text: hi}")
        des += "\n### ADR-02 | local store | accepted\n- decision: JSON file\n- why: no cloud\n- alternative: sqlite\n"
        wf(d / "back/DESIGN.md", des)
        t(design_errors(d) == [], "full design accepted")
        mini = Path(td) / "mini"; (mini / "back").mkdir(parents=True)
        (mini / "back/DESIGN.md").write_text(
            "# DESIGN — back\n## Mini-design\n- one\n- two\n- three\n- four\n- five\n", encoding="utf-8")
        t(design_errors(mini) == [], "five-line mini-design accepted")
        # deps: cycle and unknown dependency are refused at scrutiny-done.
        badcl = d / "back/CHECKLIST.md"
        original_cl = badcl.read_text(encoding="utf-8")
        badcl.write_text(original_cl.replace("- C-01 | setup | done_when: app starts | deps: - | tests: T-01", "- C-01 | setup | done_when: app starts | deps: C-02 | tests: T-01", 1), encoding="utf-8")
        t(bool(validate_deps(parse_checklist(d, "back"))), "cycle fixture detected")
        t(cmd_scrutiny_done(argparse.Namespace(dir=str(d), track="back")) != 0, "dependency cycle refused")
        badcl.write_text(original_cl.replace("- C-01 | setup | done_when: app starts | deps: - | tests: T-01", "- C-01 | setup | done_when: app starts | deps: C-99 | tests: T-01", 1), encoding="utf-8")
        t(cmd_scrutiny_done(argparse.Namespace(dir=str(d), track="back")) != 0, "unknown dependency refused")
        badcl.write_text(original_cl, encoding="utf-8")
        t(validate_deps(parse_checklist(d, "back")) == [], "valid deps accepted")
        badcl.write_text(original_cl, encoding="utf-8")
        t(cmd_scrutiny_done(argparse.Namespace(dir=str(d), track="back")) == 0, "scrutiny done")
        t(load(d)["tracks"]["back"]["phase"] == "IMPL", "phase impl")
        t(cmd_item_done(argparse.Namespace(dir=str(d), id="C-01")) != 0, "impl blocked before build packet")
        wf(d / "back/impl/LOG.md", LOG + "## C-01 | pass\n- tests: T-01 pass\n")

        # ---- front track, parallel and out of order
        wf(d / "front/IDEAS.md", IDEAS.format(track="front") +
           "## I-101 | sure | dark palette\n- claim: dark by default\n- added: cycle 1\n"
           "- source: user\n- why: easier at night\n- status: open\n"
           "## I-102 | like | icons\n- claim: icons\n- added: cycle 1\n- source: user\n- why: nice\n- status: open\n"
           "## I-103 | dont | gradients\n- claim: no gradients\n- added: cycle 1\n- source: user\n- why: dislike\n- status: open\n"
           "## I-104 | unsure | animation\n- claim: subtle animation\n- added: cycle 1\n- source: user\n- why: unsure\n- status: open\n"
           "## I-105 | unthought | compact density\n- claim: compact layout\n- added: cycle 1\n- source: assistant\n- why: unprompted\n- status: open\n"
           "- brain pass: cycle 1\n")
        t(cmd_brain_done(argparse.Namespace(dir=str(d), track="front")) == 0, "front brain")
        wf(d / "front/RESEARCH.md", RESEARCH.format(track="front") +
           "## R-101 | cycle 1 | palettes\n- question: contrast\n- findings: fine\n"
           "- sources: none\n- effects:\n  - I-101 -> kept (dark is requested)\n- new:\n")
        t(cmd_research_done(argparse.Namespace(dir=str(d), track="front")) == 0, "front research")
        t(cmd_converge(argparse.Namespace(dir=str(d), track="front")) != 0, "front cannot converge yet")
        with (d / "front/IDEAS.md").open("a", encoding="utf-8") as fh:
            fh.write("- brain pass: cycle 2\n")
        t(cmd_brain_done(argparse.Namespace(dir=str(d), track="front")) == 0, "front brain 2")
        with (d / "front/RESEARCH.md").open("a", encoding="utf-8") as fh:
            fh.write("## R-102 | cycle 2 | confirm\n- question: more ideas\n- findings: no\n"
                     "- sources: none\n- effects:\n- new:\n")
        t(cmd_research_done(argparse.Namespace(dir=str(d), track="front")) == 0, "front research 2")
        t(cmd_converge(argparse.Namespace(dir=str(d), track="front")) == 0, "front converge")
        wf(d / "front/SCRUTINY.md", SCRUTINY.format(track="front").replace(
            "confirmed: pending", "confirmed: Alex"))
        wf(d / "front/DECISIONS/index.md", DECISIONS +
           "## D-01 | palette | visual | high | open\n"
           "- file: DECISIONS/01-palette.md\n- previews: PREVIEWS/a.html, PREVIEWS/b.html\n")
        wf(d / "front/CHECKLIST.md", CHECKLIST.format(track="front") +
           "## T1 | foundation\n- C-01 | palette tokens | done_when: tokens in CSS | deps: - | tests: -\n")
        t(cmd_scrutiny_done(argparse.Namespace(dir=str(d), track="front")) == 0, "front scrutiny")
        t(cmd_design_done(argparse.Namespace(dir=str(d))) != 0, "design needs lock")
        f = d / "front/DECISIONS/index.md"
        tx = f.read_text(encoding="utf-8").replace("| high | open", "| high | locked")
        tx += "- chosen: dark\n- confirmed: Alex\n"
        f.write_text(tx, encoding="utf-8")
        t(cmd_design_done(argparse.Namespace(dir=str(d))) == 0, "design done")
        t(cmd_reopen_decision(argparse.Namespace(dir=str(d), id="D-01", why="too dark")) == 0,
          "reopen decision")
        t(parse_decisions(d)[0]["state"] == "open", "decision reopened")
        f.write_text(f.read_text(encoding="utf-8").replace("| high | open", "| high | locked"),
                     encoding="utf-8")
        t(cmd_design_done(argparse.Namespace(dir=str(d))) == 0, "design relocked")
        t(cmd_mockup_done(argparse.Namespace(dir=str(d))) != 0, "mockup needs html")
        wf(d / "front/MOCKUP/index.html", "<html><body>" + ("x" * 300) + "</body></html>")
        t(cmd_mockup_done(argparse.Namespace(dir=str(d))) == 0, "mockup done")

        # ---- chat C handoff: only now can autonomous implementation start
        t(cmd_build_ready(argparse.Namespace(dir=str(d))) != 0, "front has no shared records")
        t(note("front", "decision", "dark palette locked") == 0, "front decision recorded")
        t(note("front", "handoff", "mockup assembled") == 0, "front handoff")
        t(cmd_brief(argparse.Namespace(dir=str(d), role="C")) != 0, "C still blocked")
        # A backend feature that implies a UI control must be recorded for chat B/C.
        clf = d / "back/CHECKLIST.md"
        clf.write_text(clf.read_text(encoding="utf-8").replace(
            "C-01 | setup | done_when: app starts | deps: - | tests: T-01",
            "C-01 | setup | done_when: app starts | deps: - | tests: T-01 | ui: D-01 button"),
            encoding="utf-8")
        t(cmd_build_ready(argparse.Namespace(dir=str(d))) != 0, "UI coupling must be shared")
        t(note("front", "ui", "C-01 needs D-01 button") == 0, "UI coupling recorded")
        t(cmd_build_ready(argparse.Namespace(dir=str(d))) != 0, "contracts/terms/gates/env required")
        t(note("back", "contract", "data: x | example: {x:1}") != 0, "contract must point to DESIGN.md")
        t(note("back", "contract", "data: note{id,text,date} | example: {id:1,text:hi,date:2026-12-21} | see back/DESIGN.md") == 0, "back contract")
        t(note("front", "contract", "api: recall(q) | example: recall('why') -> [note] | see back/DESIGN.md") == 0, "front contract")
        t(note("system", "term", "term: decision2 | avoid: memory2") != 0, "term needs non-empty copy string")
        t(note("system", "term", "term: decision2 | avoid: memory2 | copy:   ") != 0, "term copy must not be blank")
        t(note("system", "term", "term: decision | avoid: memory, entry | copy: Decision") == 0, "term recorded")
        t(note("front", "killed", "K: none - no UI ideas killed") == 0, "front killed none")
        t(note("system", "gate", "gate: T1 | C-01 | UI: D-01 button") == 0, "T1 gate")
        t(note("system", "gate", "gate: T2 | C-02 | UI: none (CLI test)") == 0, "T2 gate")
        for k, v in (("path", "project in <dir>; code back/impl/src"),
                     ("command", "python -S scripts/engine.py <cmd>"),
                     ("version", "Python 3; Windows 11")):
            t(cmd_env(argparse.Namespace(dir=str(d), key=k, text=v)) == 0, "env " + k)
        t(redaction_issues(d) == [], "redaction scan clean")
        t(cmd_build_ready(argparse.Namespace(dir=str(d))) == 0, "build ready")
        t((d / "BUILD-HANDOFF.md").exists(), "handoff packet on disk")
        shutil.copytree(d, Path(td) / "v10-ready")
        t(cmd_brief(argparse.Namespace(dir=str(d), role="C")) == 0, "C brief from disk")
        t(cmd_item_done(argparse.Namespace(dir=str(d), id="C-02")) != 0, "unfinished dependency blocks item")
        t(cmd_item_done(argparse.Namespace(dir=str(d), id="C-01")) != 0, "item needs research note")
        raw = d / "back/impl/tests/output/c01.txt"
        wf(raw, "Ran 1 test in 0.01s\n\nOK\n")
        raw_digest = "sha256:" + hashlib.sha256(raw.read_bytes()).hexdigest()
        wf(d / "back/impl/LOG.md", LOG +
           "## C-01 | pass\n- research: checked local JSON persistence options\n"
           "- tests: T-01 pass\n- test-command: python -m unittest tests/test_c01.py\n"
           "- test-output: back/impl/tests/output/c01.txt\n"
           "- test-digest: " + raw_digest + "\n")
        log_path = d / "back/impl/LOG.md"
        valid_log = log_path.read_text(encoding="utf-8")
        log_path.write_text(valid_log.replace("- test-command: python -m unittest tests/test_c01.py\n", ""),
                            encoding="utf-8")
        t(cmd_item_done(argparse.Namespace(dir=str(d), id="C-01")) != 0, "missing test command refused")
        log_path.write_text(valid_log.replace(raw_digest, "sha256:" + "0" * 64), encoding="utf-8")
        t(cmd_item_done(argparse.Namespace(dir=str(d), id="C-01")) != 0, "digest mismatch refused")
        log_path.write_text(valid_log.replace("back/impl/tests/output/c01.txt", "../outside.txt"),
                            encoding="utf-8")
        t(cmd_item_done(argparse.Namespace(dir=str(d), id="C-01")) != 0, "outside output refused")
        log_path.write_text(valid_log, encoding="utf-8")
        t(cmd_item_done(argparse.Namespace(dir=str(d), id="C-01")) == 0, "item done in chat C")
        t(blocked_items(d, "back", load(d)["tracks"]["back"]["items"]) == [], "no blocked items after C-01")
        t(cmd_tier_approve(argparse.Namespace(dir=str(d), by="")) != 0, "tier needs name")
        t(cmd_tier_approve(argparse.Namespace(dir=str(d), by="Alex")) != 0, "adversarial gate required")
        t(cmd_adversarial(argparse.Namespace(dir=str(d), tier=None)) == 0, "adversarial pass")
        t("Result: PASS" in adversarial_report_path(d, "T1").read_text(encoding="utf-8"),
          "adversarial raw report")
        t(cmd_tier_approve(argparse.Namespace(dir=str(d), by="Alex")) != 0, "VERIFY.md gate required")
        t(cmd_verify(argparse.Namespace(dir=str(d), tier=None, test_command="",
                                        test_output="back/impl/tests/output/c01.txt")) != 0,
          "verify needs test command")
        t(cmd_verify(argparse.Namespace(dir=str(d), tier=None,
                                        test_command="python -m unittest discover -s back/impl/tests",
                                        test_output="missing.txt")) != 0,
          "verify needs real output")
        t(cmd_verify(argparse.Namespace(dir=str(d), tier=None,
                                        test_command="python -m unittest discover -s back/impl/tests",
                                        test_output="back/impl/tests/output/c01.txt")) == 0,
          "verify writes tier VERIFY.md")
        vp = verify_path(d, "T1")
        t(vp.exists() and vp.as_posix().endswith("T1-VERIFY.md"), "tier-scoped verify path")
        t((d / "VERIFY.md").exists(), "latest VERIFY.md copy")
        vt = vp.read_text(encoding="utf-8")
        for section in ("Tier: T1", "Test command:", "Raw output digest:",
                        "## Counterexample attempts", "## Not tested", "Result: PASS"):
            t(section in vt, "VERIFY.md has " + section)
        t(vt.count("| done_when:") >= 1 and "C-01" in vt, "one counterexample per done_when")
        t("static evidence probes" in vt and "probe: recorded digest matches raw output | result: not disproven" in vt,
          "real falsification probes recorded")
        wrong = d / "back/impl/tests/output/wrong.txt"
        wf(wrong, "FAILED 1 test\n")
        t(cmd_verify(argparse.Namespace(dir=str(d), tier=None,
                                        test_command="python -m unittest tests/test_c01.py",
                                        test_output="back/impl/tests/output/wrong.txt")) == 0,
          "verify accepts wrong evidence for grading")
        t("Result: FAIL" in vp.read_text(encoding="utf-8"), "wrong evidence fails verification")
        t(cmd_tier_approve(argparse.Namespace(dir=str(d), by="Alex")) != 0,
          "failed tier verification blocks approval")
        t(cmd_verify(argparse.Namespace(dir=str(d), tier=None,
                                        test_command="python -m unittest discover -s back/impl/tests",
                                        test_output="back/impl/tests/output/c01.txt")) == 0,
          "verify restored with valid evidence")
        t("V" in ROLE_FILES and context_budget(d, "V")[0] > 0, "verify role has byte budget")
        t(cmd_brief(argparse.Namespace(dir=str(d), role="V")) == 0, "brief role V")
        acc_rej = Path(td) / "accept-reject"
        shutil.copytree(d, acc_rej)
        t(cmd_tier_approve(argparse.Namespace(dir=str(acc_rej), by="Alex",
                                              decision="reject")) != 0,
          "demo rejection blocks approval")
        t(load(acc_rej)["tracks"]["back"]["tier"] == "T1", "rejection does not advance tier")
        t("Decision: REJECTED" in (acc_rej / "DEMO-ACCEPTANCE.md").read_text(encoding="utf-8"),
          "rejection record written")
        acc_cond = Path(td) / "accept-conditional"
        shutil.copytree(d, acc_cond)
        t(cmd_tier_approve(argparse.Namespace(dir=str(acc_cond), by="Alex",
                                              decision="conditional")) == 0,
          "conditional demo acceptance advances tier")
        t("Decision: CONDITIONAL" in (acc_cond / "DEMO-ACCEPTANCE.md").read_text(encoding="utf-8"),
          "conditional record written")
        t(cmd_tier_approve(argparse.Namespace(dir=str(d), by="Alex")) == 0, "tier 1 approved")
        t(load(d)["tracks"]["back"]["tier"] == "T2", "tier advanced")
        gr = gate_review_path(d, "T1")
        t(gr.exists(), "gate review written")
        gt = gr.read_text(encoding="utf-8")
        for section in ("## Artifacts reviewed", "## Evidence", "## Risks",
                        "## Decision", "## Conditions", "## Sign-off"):
            t(section in gt, "gate review has " + section)
        acc = d / "DEMO-ACCEPTANCE.md"
        t(acc.exists() and "Decision: ACCEPTED" in acc.read_text(encoding="utf-8"),
          "demo acceptance record written")
        t(cmd_check(argparse.Namespace(dir=str(d), track="both")) == 0,
          "check passes with demo acceptance")

        t(cmd_reopen_brain(argparse.Namespace(dir=str(d), track="front", why="new idea")) == 0,
          "nonlinear reopen")
        t(load(d)["tracks"]["front"]["phase"] == "BRAIN", "reopen phase")
        t(cmd_research_done(argparse.Namespace(dir=str(d), track="front")) != 0,
          "research blocked after reopen")
        t(cmd_finish(argparse.Namespace(dir=str(d))) != 0, "finish blocked while reopened")
        (d / "RISKS.md").write_text("# Risks\n- R-01 | schedule slip | owner: A | status: open\n", encoding="utf-8")
        (d / "DEFECTS.md").write_text("# Defects\n- DF-01 | typo | status: open\n", encoding="utf-8")
        t(len(parse_risks(d)) == 1 and len(parse_defects(d)) == 1, "optional ledgers parsed")
        t(cmd_check(argparse.Namespace(dir=str(d), track="both")) == 0, "check consistent")
        s2 = load(d); s2["tracks"]["back"]["phase"] = "DONE"; s2["tracks"]["front"]["phase"] = "DONE"; save(d, s2)
        t(cmd_finish(argparse.Namespace(dir=str(d))) == 0, "finish writes handover")
        t((d / "HANDOVER.md").exists() and "## How to run" in (d / "HANDOVER.md").read_text(encoding="utf-8")
          and "## What was not built" in (d / "HANDOVER.md").read_text(encoding="utf-8"), "HANDOVER content")
        red = Path(td) / "red"; red.mkdir()
        (red / "SHARED.md").write_text("- S-001 | system | decision | closed | contact a@b.com\n  - why: x\n", encoding="utf-8")
        (red / "CHARTER.md").write_text("# c\n", encoding="utf-8")
        t(bool(redaction_issues(red)), "redaction detects email")

        # ---- v10: the bounded brief and the rules trimmed prose must keep
        # This is the new behavior: role A is measurably smaller, and every
        # rule still has either an engine check or a surviving statement.
        print("V10_BRIEF_BYTES " + " ".join(
            "%s:%d" % (r, context_budget(d, r)[0]) for r in ("A", "B", "C", "V")))
        t(context_budget(d, "A")[0] <= 20500,
          "role A brief within 20500 B budget (%d)" % context_budget(d, "A")[0])
        # v12.5: stricter effective bound; the legacy 20,500 B check above keeps
        # its exact name literal so the v10 check-name set is never renamed.
        t(context_budget(d, "A")[0] <= 18000,
          "role A brief within 18000 B v12.5 target (%d)" % context_budget(d, "A")[0])
        t(all(r in ROLE_FILES for r in ("A", "B", "C", "V")), "all role slices defined")
        t(ROLE_FILES["A"] != ROLE_FILES["B"] and ROLE_FILES["B"] != ROLE_FILES["C"],
          "distinct role slices")
        base = Path(__file__).resolve().parent.parent
        skill_txt = (base / "SKILL.md").read_text(encoding="utf-8")
        for kind in ("ui", "contract", "term", "killed", "gate", "decision",
                     "constraint", "impact", "handoff"):
            t(("`%s`" % kind) in skill_txt, "SKILL.md keeps %s kind" % kind)
        for rule in ("tier-approve --by", "test-first", "build-ready", "open-front",
                     "intake-done", "no-go", "Mini-design", "status <dir>"):
            t(rule in skill_txt, "SKILL.md keeps rule " + rule)
        for rel in ("references/walkthrough.md", "references/parallel.md",
                    "references/brainstorm-research.md", "references/scrutiny.md"):
            f = base / rel
            t(f.exists() and f.stat().st_size > 500, "reference kept: " + rel)

        ng = Path(td) / "nogo"
        cmd_init(argparse.Namespace(dir=str(ng), title="nogo"))
        t(cmd_no_go(argparse.Namespace(dir=str(ng), why="")) != 0, "no-go needs reason")
        t(cmd_no_go(argparse.Namespace(dir=str(ng), why="needs a cloud account")) == 0, "no-go written")
        t((ng / "NO-GO.md").exists() and "Reason: needs a cloud account" in
          (ng / "NO-GO.md").read_text(encoding="utf-8"), "NO-GO.md content")
        t(cmd_brain_done(argparse.Namespace(dir=str(ng), track="back")) != 0,
          "NO-GO blocks further work")
        t(cmd_finish(argparse.Namespace(dir=str(ng))) != 0, "NO-GO blocks finish")

        # ---- v10: one regression check per invariant, plus the two gate
        # hardenings found by the adversarial tester (env placeholders and
        # BUILD-HANDOFF.md presence after build_ready).
        t(len(set(ROLE_FILES["A"])) == len(ROLE_FILES["A"]) and
          ROLE_FILES["A"] != ROLE_FILES["B"] and ROLE_FILES["B"] != ROLE_FILES["C"] and
          ROLE_FILES["C"] != ROLE_FILES["V"],
          "inv1: three bounded chats with distinct file slices")
        t(all(ph in PHASES["back"] and ph in PHASES["front"]
              for ph in ("BRAIN", "RESEARCH", "SCRUTINY")) and
          PHASES["back"].index("SCRUTINY") < PHASES["back"].index("IMPL") and
          PHASES["front"].index("DESIGN") < PHASES["front"].index("MOCKUP") and
          callable(cmd_reopen_brain),
          "inv2: recursive phase graph and reopen")
        t(all(k in SHARED_ITEM.pattern for k in
              ("ui", "contract", "term", "killed", "gate", "decision",
               "constraint", "impact", "handoff")) and
          "path" in ENV_ITEM.pattern and callable(validate_shared_contracts),
          "inv3: shared-folder contract kinds and env block")
        t(callable(require_build) and "BUILD-HANDOFF.md" in
          (base / "SKILL.md").read_text(encoding="utf-8"),
          "inv4: chat C gate documented and enforced")
        t(callable(parse_decisions) and "tier-approve --by" in
          (base / "SKILL.md").read_text(encoding="utf-8") and
          "research:" in LOG and callable(verify_test_evidence),
          "inv5: user involvement, tier approval and test-first evidence")
        t(callable(context_budget) and all(r in ROLE_FILES for r in ("A", "B", "C", "V")) and
          all(context_budget(d, r)[0] > 0 for r in ("A", "B", "C", "V")),
          "inv6: bounded context per role slice")
        t(callable(cmd_note) and "--why" in (base / "SKILL.md").read_text(encoding="utf-8") and
          callable(killed_ideas) and (d / "EVENTS.md").exists(),
          "inv7: on-disk provenance for decisions and killed ideas")

        d10e = Path(td) / "v10-env"
        cmd_init(argparse.Namespace(dir=str(d10e), title="v10 env"))
        env_parsed = dict(parse_env(d10e))
        t(not any(env_parsed.get(k) for k in ("path", "command", "version")),
          "env placeholders are not accepted as values")
        env_errs = " ".join(validate_shared_contracts(d10e, parse_shared(d10e)))
        t("environment missing `path`" in env_errs and
          "environment missing `command`" in env_errs and
          "environment missing `version`" in env_errs,
          "shared contracts reject placeholder-only environment")

        d_term = Path(td) / "v12-term"
        cmd_init(argparse.Namespace(dir=str(d_term), title="term fixture"))
        shf = d_term / "SHARED.md"
        sht = shf.read_text(encoding="utf-8")
        bad_term = "- S-001 | system | term | closed | term: decision | avoid: memory, entry\n  - why: no copy string\n"
        sht = sht.replace("\n## Environment", "\n" + bad_term + "\n## Environment", 1)
        shf.write_text(sht, encoding="utf-8")
        term_errs = " ".join(validate_shared_contracts(d_term, parse_shared(d_term)))
        t("has no non-empty copy string" in term_errs,
          "shared contracts reject term without copy string")
        sht = shf.read_text(encoding="utf-8").replace(
            "- S-001 | system | term | closed | term: decision | avoid: memory, entry",
            "- S-001 | system | term | closed | term: decision | avoid: memory, entry | copy: Decision", 1)
        shf.write_text(sht, encoding="utf-8")
        t("has no non-empty copy string" not in " ".join(
            validate_shared_contracts(d_term, parse_shared(d_term))),
          "shared contracts accept term with copy string")

        d10 = Path(td) / "v10-ready"
        handoff = d10 / "BUILD-HANDOFF.md"
        t(handoff.exists(), "v10 fixture has BUILD-HANDOFF.md")
        handoff.unlink()
        t(cmd_brief(argparse.Namespace(dir=str(d10), role="C")) != 0,
          "BUILD-HANDOFF.md deletion blocks brief --role C")
        t(not require_build(argparse.Namespace(dir=str(d10)), load(str(d10))),
          "BUILD-HANDOFF.md deletion blocks require_build")
        t(cmd_item_done(argparse.Namespace(dir=str(d10), id="C-01")) != 0,
          "BUILD-HANDOFF.md deletion blocks item-done")
        t(cmd_adversarial(argparse.Namespace(dir=str(d10), tier="T1")) != 0,
          "BUILD-HANDOFF.md deletion blocks adversarial")
        t(cmd_tier_approve(argparse.Namespace(dir=str(d10), by="Alex")) != 0,
          "BUILD-HANDOFF.md deletion blocks tier-approve")
        t(cmd_build_ready(argparse.Namespace(dir=str(d10))) == 0 and handoff.exists(),
          "build-ready regenerates a deleted BUILD-HANDOFF.md")
        t(cmd_brief(argparse.Namespace(dir=str(d10), role="C")) == 0,
          "brief --role C works after packet regeneration")

        # ---- v11.2: demo loop — target/demo fields, gates and three commands
        t(demo_tier(d) == "T1", "demo tier from demo: 1 item")
        dsec = demo_scope_sections(d)
        t(set(dsec) >= {"demo 1 checklist", "demo 1 ideas", "future checklist",
                        "future ideas", "rule"}, "demo scope sections parsed")
        dscope = (d / "DEMO-SCOPE.md").read_text(encoding="utf-8")
        t("C-01" in dscope and "C-02" in dscope, "demo scope lists both checklist tiers")
        t("I-001" in dscope, "demo scope lists kept idea target")
        t("Demo: 1" in gate_review_path(d, "T1").read_text(encoding="utf-8"),
          "gate review marks demo sign-off")
        t("DEMO 1 SIGN-OFF" in (d / "EVENTS.md").read_text(encoding="utf-8"),
          "demo sign-off recorded in events")
        chk = Path(td) / "demo-check"; shutil.copytree(d10, chk)
        (chk / "DEMO-SCOPE.md").unlink()
        t(cmd_check(argparse.Namespace(dir=str(chk), track="both")) != 0,
          "check flags missing DEMO-SCOPE.md")
        dl = lambda subject, kind, count=None, note="fine": argparse.Namespace(
            dir=str(d), demo="1", subject=subject, kind=kind, count=count, note=note)
        t(cmd_demo_log(argparse.Namespace(dir=str(d10), demo="1", subject="C-01",
                                          kind="used", count="1", note="x")) != 0,
          "demo-log needs first version")
        t(cmd_demo_log(dl("C-xyz", "used")) != 0, "demo-log rejects bad subject")
        t(cmd_demo_log(dl("C-01", "bogus")) != 0, "demo-log rejects bad kind")
        t(cmd_demo_log(dl("C-01", "used", count="many")) != 0,
          "demo-log rejects non-integer count")
        t(cmd_demo_log(dl("C-01", "used", note="mail a@b.com")) != 0,
          "demo-log redacts PII in note")
        t(cmd_demo_log(dl("C-01", "used", count="12", note="memory recall")) == 0,
          "demo-log appends first entry")
        t(cmd_demo_log(dl("I-001", "new-idea", note="tag decisions")) == 0,
          "demo-log appends second entry")
        ents, derrs = parse_demo_log(d)
        t(len(ents) == 2 and not derrs, "demo log parses two entries")
        t("L-002" in (d / "DEMO-LOG.md").read_text(encoding="utf-8"),
          "demo log numbers entries")
        t(cmd_demo_review(argparse.Namespace(dir=str(d10), demo="1")) != 0,
          "demo-review needs demo log")
        t(cmd_demo_review(argparse.Namespace(dir=str(d), demo="1")) == 0,
          "demo-review writes report")
        rev = (d / "DEMO-REVIEW.md").read_text(encoding="utf-8")
        t(all(x in rev for x in ("## Most used", "## Unused", "## Friction and defects",
                                 "## New ideas", "## Recommendations")),
          "demo review has all sections")
        t("never decides scope" in rev, "demo review is advisory only")
        t(cmd_improve(argparse.Namespace(dir=str(d), from_demo="L-001",
                                         text="keep recall", why="used")) == 0,
          "improve records from demo log")
        t(cmd_improve(argparse.Namespace(dir=str(d), from_demo="L-999",
                                         text="x", why="x")) != 0,
          "improve rejects unknown demo source")
        imps, imp_errs = parse_improvements(d)
        t(len(imps) == 1 and not imp_errs, "improvement parses")
        t(cmd_incident(argparse.Namespace(dir=str(d), title="lost note",
                                          impact="one user", why="after demo")) == 0,
          "incident record written")
        t(cmd_postmortem(argparse.Namespace(dir=str(d), id="INC-999",
                                            cause="x", actions="y")) != 0,
          "postmortem rejects unknown incident")
        nv = Path(td) / "nv-guard"; shutil.copytree(d, nv)
        (nv / "DEMO-REVIEW.md").unlink()
        t(cmd_next_version(argparse.Namespace(dir=str(nv), from_demo="1", why="x")) != 0,
          "next-version needs demo review")
        t(cmd_next_version(argparse.Namespace(dir=str(d), from_demo="", why="x")) != 0,
          "next-version needs --from")
        t(cmd_next_version(argparse.Namespace(dir=str(d), from_demo="1", why="")) != 0,
          "next-version needs --why")
        t(cmd_next_version(argparse.Namespace(dir=str(d), from_demo="1",
                                              why="user wants tags")) == 0,
          "next-version reopens both tracks")
        t(load(d)["version"] == 2, "next-version increments version")
        t(all(load(d)["tracks"][t]["phase"] == "BRAIN" for t in TRACKS),
          "next-version resets both tracks to BRAIN")
        t(not load(d)["build_ready"] and not (d / "BUILD-HANDOFF.md").exists(),
          "next-version clears build packet")
        t((d / "history/demo-1/DEMO-LOG.md").exists(), "next-version archives demo files")
        t("user wants tags" in (d / "NEXT-VERSION.md").read_text(encoding="utf-8"),
          "next-version records reason")
        t("M-001" in (d / "NEXT-VERSION.md").read_text(encoding="utf-8"),
          "next-version lists open improvements")
        t("INC-001" in (d / "NEXT-VERSION.md").read_text(encoding="utf-8"),
          "next-version lists open incidents")
        t(cmd_postmortem(argparse.Namespace(dir=str(d), id="INC-001",
                                            cause="local save race",
                                            actions="serialize writes")) == 0,
          "postmortem written")
        t(postmortem_path(d, "INC-001").exists(), "postmortem file exists")
        t("Status: closed" in incident_path(d, "INC-001").read_text(encoding="utf-8"),
          "postmortem closes incident")
        t(cmd_check(argparse.Namespace(dir=str(d), track="both")) == 0,
          "check passes with incident and postmortem")
        t(cmd_improve_close(argparse.Namespace(dir=str(d), id="M-001",
                                               resolution="kept in next version")) == 0,
          "improve-close closes improvement")
        t(parse_improvements(d)[0][0]["status"] == "closed",
          "improvement status closed")

        # ---- commands listing (pre-established, must cover every subcommand)
        p = build_parser()
        sub = next(x for x in p._actions
                   if isinstance(x, argparse._SubParsersAction))
        listed = set(re.findall(r"(?m)^- `([a-z][a-z-]*)", COMMANDS_TEXT))
        t(set(sub.choices) <= listed, "commands text lists every subcommand")
        t(all(" — " in line for line in COMMANDS_TEXT.splitlines()
              if line.startswith("- `")), "every command line has a description")
        t(cmd_commands(argparse.Namespace()) == 0,
          "commands prints the list without a workspace")

    print("selftest: %d/%d checks passed" % (checks, checks))
    return 0


# --------------------------------------------------------------- dispatch
def build_parser():
    p = argparse.ArgumentParser(prog="engine.py")
    p.add_argument("--version", action="version", version="shipwright %s" % SKILL_VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("init"); q.add_argument("dir"); q.add_argument("--title", default="Untitled project")
    q = sub.add_parser("status"); q.add_argument("dir"); q.add_argument("--track", choices=TRACKS + ("both",), default="both")
    sub.add_parser("commands")
    q = sub.add_parser("note"); q.add_argument("dir"); q.add_argument("--track", choices=TRACKS + ("system",), required=True)
    q.add_argument("--kind", choices=("decision", "constraint", "impact", "ui", "contract", "term", "killed", "gate", "open", "handoff"), default="decision")
    q.add_argument("--text", required=True); q.add_argument("--why", required=True)
    q = sub.add_parser("env"); q.add_argument("dir"); q.add_argument("--key", choices=("path", "command", "version", "tool", "url", "note"), required=True); q.add_argument("--text", required=True)
    q = sub.add_parser("close-note"); q.add_argument("dir"); q.add_argument("--id", required=True); q.add_argument("--track", choices=TRACKS + ("system",), default="system"); q.add_argument("--why", default="")
    q = sub.add_parser("intake-done"); q.add_argument("dir")
    q = sub.add_parser("no-go"); q.add_argument("dir"); q.add_argument("--why", required=True)
    q = sub.add_parser("open-front"); q.add_argument("dir")
    q = sub.add_parser("brief"); q.add_argument("dir"); q.add_argument("--role", choices=("A", "B", "C", "V"), required=True)
    q = sub.add_parser("verify"); q.add_argument("dir"); q.add_argument("--tier", choices=TIERS, default=None)
    q.add_argument("--test-command", required=True); q.add_argument("--test-output", required=True)
    q = sub.add_parser("build-ready"); q.add_argument("dir")
    q = sub.add_parser("brain-done"); q.add_argument("dir"); q.add_argument("--track", choices=TRACKS, required=True)
    q = sub.add_parser("research-done"); q.add_argument("dir"); q.add_argument("--track", choices=TRACKS, required=True)
    q = sub.add_parser("converge"); q.add_argument("dir"); q.add_argument("--track", choices=TRACKS, required=True); q.add_argument("--force", action="store_true"); q.add_argument("--why", default="")
    q = sub.add_parser("scrutiny-done"); q.add_argument("dir"); q.add_argument("--track", choices=TRACKS, required=True)
    q = sub.add_parser("item-done"); q.add_argument("dir"); q.add_argument("--id", required=True)
    q = sub.add_parser("adversarial"); q.add_argument("dir"); q.add_argument("--tier", choices=TIERS, default=None)
    q = sub.add_parser("tier-approve"); q.add_argument("dir"); q.add_argument("--by", required=True)
    q.add_argument("--decision", choices=("accept", "conditional", "reject"), default="accept")
    q = sub.add_parser("design-done"); q.add_argument("dir")
    q = sub.add_parser("mockup-done"); q.add_argument("dir")
    q = sub.add_parser("reopen-brain"); q.add_argument("dir"); q.add_argument("--track", choices=TRACKS, required=True); q.add_argument("--why", required=True)
    q = sub.add_parser("reopen-decision"); q.add_argument("dir"); q.add_argument("--id", required=True); q.add_argument("--why", default="")
    q = sub.add_parser("finish"); q.add_argument("dir")
    q = sub.add_parser("check"); q.add_argument("dir"); q.add_argument("--track", choices=TRACKS + ("both",), default="both")
    q = sub.add_parser("demo-log"); q.add_argument("dir"); q.add_argument("--demo", required=True)
    q.add_argument("--subject", required=True); q.add_argument("--kind", required=True)
    q.add_argument("--count", default=None); q.add_argument("--note", required=True)
    q = sub.add_parser("demo-review"); q.add_argument("dir"); q.add_argument("--demo", required=True)
    q = sub.add_parser("improve"); q.add_argument("dir"); q.add_argument("--from", dest="from_demo", required=True)
    q.add_argument("--text", required=True); q.add_argument("--why", required=True)
    q = sub.add_parser("improve-close"); q.add_argument("dir"); q.add_argument("--id", required=True)
    q.add_argument("--resolution", required=True)
    q = sub.add_parser("incident"); q.add_argument("dir"); q.add_argument("--title", required=True)
    q.add_argument("--impact", required=True); q.add_argument("--why", required=True)
    q = sub.add_parser("postmortem"); q.add_argument("dir"); q.add_argument("--id", required=True)
    q.add_argument("--cause", required=True); q.add_argument("--actions", required=True)
    q = sub.add_parser("next-version"); q.add_argument("dir"); q.add_argument("--from", dest="from_demo", required=True)
    q.add_argument("--why", required=True)
    sub.add_parser("selftest")
    return p


def main():
    a = build_parser().parse_args()
    fns = {
        "init": cmd_init, "status": cmd_status, "commands": cmd_commands, "note": cmd_note, "env": cmd_env,
        "close-note": cmd_close_note, "open-front": cmd_open_front,
        "intake-done": cmd_intake_done, "no-go": cmd_no_go,
        "brief": cmd_brief, "verify": cmd_verify, "build-ready": cmd_build_ready,
        "brain-done": cmd_brain_done,
        "research-done": cmd_research_done, "converge": cmd_converge,
        "scrutiny-done": cmd_scrutiny_done,         "item-done": cmd_item_done,
        "adversarial": cmd_adversarial,
        "tier-approve": cmd_tier_approve, "design-done": cmd_design_done,
        "mockup-done": cmd_mockup_done, "reopen-brain": cmd_reopen_brain,
        "reopen-decision": cmd_reopen_decision, "finish": cmd_finish,
        "check": cmd_check, "selftest": lambda _: selftest(),
        "demo-log": cmd_demo_log, "demo-review": cmd_demo_review,
        "improve": cmd_improve, "improve-close": cmd_improve_close,
        "incident": cmd_incident, "postmortem": cmd_postmortem,
        "next-version": cmd_next_version,
    }
    return fns[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
