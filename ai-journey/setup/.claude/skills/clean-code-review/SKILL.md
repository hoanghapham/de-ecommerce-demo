---
name: "clean-code-review"
description: "Review existing Python code against the full python-clean-code catalog (naming, functions, comments, DRY, boundary conditions) and produce a categorized findings report. Complements /devil-review — use this for code-quality/maintainability audits, not adversarial bug/security/architecture review."
---


# Clean Code Review

Audit **existing Python code** against the complete Clean Code catalog from `python-clean-code`
(Comments, Functions, General, Names, Tests, Python-specific) and produce a structured,
rule-referenced findings report.

## Relationship to `/devil-review`

This skill and `/devil-review` are **complementary, not interchangeable**. Run both when you want
full coverage before a merge; run this one alone for a lighter style/maintainability pass.

| | `/clean-code-review` (this skill) | `/devil-review` |
|---|---|---|
| Focus | Code hygiene: naming, structure, DRY, comments, boundary handling | Bugs, security, performance, architecture, breaking changes |
| Question it answers | "Is this code well-crafted and maintainable?" | "Is this code correct, safe, and going to survive contact with reality?" |
| Method | Deterministic rule catalog (C, F, G, N, P, T IDs) | Adversarial reasoning via the `devils-architect` agent |
| Typical input | Any existing file/module, not just a diff | A diff (committed + staged + unstaged) |

**Do not** use this skill to hunt for logic bugs, security holes, or race conditions — that's
`/devil-review`'s job. **Do not** skip `/devil-review` because this skill passed — a file can be
immaculately clean and still be wrong. If the user asks for a full pre-merge review, run both and
say so explicitly rather than silently picking one.

## Workflow

### 1. Determine Scope
Ask (or infer from context) what to review:
- Specific file(s)/module the user named, or
- The current diff (`git diff <base>...HEAD`, staged, and unstaged combined) if the user says
  "review my changes", or
- A whole directory/package if the user says "audit this codebase" / "how clean is this module"

Unlike `/devil-review`, this skill is **not** limited to diffs — reviewing existing, unchanged
code for accumulated debt is a first-class use case.

### 2. Load the Rule Catalog
Load the `python-clean-code` skill's full catalog as the checklist: **C1-C5** (Comments),
**F1-F4** (Functions), **G1-G36** (General), **P1-P3** (Python-specific), **N1-N7** (Names),
**T1-T9** (Tests, if reviewing test files).

### 3. Walk the Code Rule-by-Rule
For each file in scope, check systematically rather than reading once and hoping violations jump
out. Prioritize the rules that catch the most real problems:
- **Names (N1-N7):** cryptic/single-letter identifiers, Hungarian notation, misleading names
- **Functions (F1-F4):** >3 args, output/flag arguments, dead functions
- **Comments (C1-C5):** metadata, obsolete/redundant comments, commented-out code
- **General (G1-G36):** especially G5 (DRY), G9 (dead code), G16 (obscured intent), G23
  (if/else vs polymorphism), G25 (magic numbers), G30 (single responsibility), G36 (Law of Demeter)
- **Python-specific (P1-P3):** wildcard imports, magic constants vs enums, missing type hints on
  public interfaces
- **Tests (T1-T9):** only when test files are in scope

### 4. Classify Each Finding
For every violation, note:
- Rule ID (e.g., `G25`) and one-line rule name
- File and line number
- What's wrong, concretely (quote the offending code)
- Suggested fix, described but **not applied** — this is a review, not a refactor. If the user
  then asks you to fix findings, delegate to `boy-scout`/`clean-*` skills for the actual edit.

Split findings into:
- **Quick wins** — mechanical, low-risk (rename, extract constant, delete dead code)
- **Deeper issues** — need judgment or restructuring (split a function, remove duplication,
  rethink an abstraction)

### 5. Output
Produce a Markdown report:
- **Summary** — one-liner on overall code health
- **Findings by Category** — grouped under Names / Functions / Comments / General / Python-specific
  / Tests, each with rule ID, file:line, and description
- **Quick Wins vs Deeper Issues**
- **Affected Files**
- **Not Covered** — explicit note that this review does not check for bugs, security, or
  performance issues, and recommend `/devil-review` for that

If the calling context saves reviews to `temp/code-review/` (as `/devil-review` does), save this
report there too, using a filename that won't collide:
`YYYYMMDD_HHMM-clean-code-SLUG.md` (e.g., `20260704_1530-clean-code-example-module.md`).
Otherwise, just present the report inline.

## AI Behavior

- Cite every finding by rule ID — "G5 violation: duplicated retry logic in `fetch.py:42` and
  `poll.py:17`" — not vague prose.
- Never silently expand scope into bug-hunting or security analysis; if you spot something that
  looks like a real bug while reviewing for cleanliness, flag it separately under "Not Covered /
  Worth a `/devil-review` look" rather than folding it into a clean-code finding.
- Keep suggested fixes proportional — this skill reports, it doesn't rewrite. Only edit code if
  the user explicitly asks you to apply the findings.
