---
name: "write-research-output"
description: "Write research findings to a dated markdown file in temp/research/. Invoked after any research task — repo analysis, provider comparisons, technical investigations, ad-hoc deep-dives."
---


# Write Research Output

Persist research findings to a markdown file. Three steps: name the file, write it, report the path.

---

## Step 1 — Determine the filename

Get the current time:

```bash
date +%H%M
```

Format: `YYYYMMDD_HHMM_<slug>.md`

- **Date**: from the `currentDate` context variable (strip hyphens: `2026-06-26` → `20260626`)
- **Time**: HHMM from the command above
- **Slug**: lowercase, hyphen-separated, 2–4 words that name the topic
  - Ticket present: `{TICKET-ID}-{short-title}` → `ABC-123-example-auth-flow`
  - No ticket: topic only → `example-topic`, `proxy-provider-comparison`, `rate-limit-architecture`

---

## Step 2 — Write the file

Target directory: `temp/research/` relative to the current working directory. Create it if it doesn't exist.

### Document structure

```markdown
# [Research Title]

**Date:** YYYY-MM-DD
**Repo:** (if applicable)
**Focus:** one-line description of what was researched

---

## Quick Summary

- [what the thing is / what was investigated]
- [the key constraint or threat or context]
- [the main finding or recommendation]

---

## 1. [First topic]

**Files:** `path/to/file.py:line-range`  (include for code research)

Lead sentence: the key fact or decision.

Supporting detail — bullets, code block, or table as the material calls for.

---

## 2. [Second topic]

...

---

## Key Files        ← code/repo research

| Feature | File | Lines |
|---------|------|-------|

---

## Open Questions

1. First unresolved question?
2. Second?
```

Sections adapt to the material. A provider comparison might replace "Key Files" with "Integration Options" and "Setup Steps". A deep-dive on a bug might have "Root Cause" and "Affected Paths". Keep the metadata header, Quick Summary, and Open Questions in all cases.

---

## Writing style

The goal is notes from a capable colleague, not a formal report. Direct, specific, readable — not flowery, not terse to the point of being cryptic.

**Lead with the key fact.** Every section opens with its most important sentence — the finding, the constraint, the recommendation. Context and detail follow.

**Be specific.** Exact function names, exact line numbers, exact dollar amounts. "~$2.40/month (0.3 GB × $8/GB)" beats "very cheap". "`proxy_pool.remove_proxy()` at `client.py:375`" beats "it removes the proxy".

**State recommendations plainly.** Lead with the conclusion, follow with the reason in the same sentence:
> "Use Bright Data — cheapest at this volume and the only provider with confirmed Chinese residential IPs."

Not:
> "Bright Data could be considered a strong candidate given its competitive pricing and coverage characteristics."

**Keep paragraphs short.** 1–3 sentences. If it runs longer, split it or move to a bullet list.

**Use tables for comparisons.** If you're comparing ≥3 things across ≥2 dimensions, put it in a table.

**Code references inline.** `core/client.py:313–428` as inline code, or as a standalone bold line `**Files:** ...` at the top of a section. Don't bury references in prose.

**Avoid:**
- Opening a section with "In this section, we will…" or "It's worth noting that…"
- Passive voice where active works: "The API returns 432" not "A 432 is returned"
- Hedges: "one might consider", "it could be argued", "potentially"
- Closing summaries that restate what was just written
- More than two levels of bullet nesting

---

## Step 3 — Output the path

After writing, print the path on its own line so it's easy to spot:

```
→ temp/research/20260626_1430_example-topic.md
```
