---
name: devil-review
description: Invoke devils-architect agent for adversarial code review and save results to temp folder
---

# Devil Review

Execute an adversarial code review using the devils-architect agent and save results to the project.

## Workflow

### 1. Gather Context
- Get current branch: `git rev-parse --abbrev-ref HEAD`
- Determine the main/base branch (usually `develop` or `main`): `git symbolic-ref refs/remotes/origin/HEAD 2>/dev/null | sed 's|.*/||'` or fall back to `develop`
- Collect **all changes** — committed on this branch AND any staged/unstaged local edits:
  - Committed changes vs base: `git diff <base-branch>...HEAD`
  - Staged changes: `git diff --cached`
  - Unstaged changes: `git diff`
  - Full changed-file list (all of the above combined): union of `git diff --name-only <base-branch>...HEAD`, `git diff --cached --name-only`, `git diff --name-only`
- If staged/unstaged changes exist, note them separately so the review can flag "not yet committed" items

### 2. Check for Required Infrastructure Changes (if applicable)

This step only applies if the project provisions infrastructure as code (Terraform, Pulumi, CloudFormation, Kubernetes manifests, etc.) in a companion repo or directory. Skip this step entirely if there's no such infrastructure layer — don't force it.

**2a. Detect infra signals in the code diff**

Scan the code diff for anything that implies infrastructure must exist or be updated, e.g.:
- New queue/topic names (message brokers, pub/sub systems)
- New database tables, datasets, or schema references
- New storage bucket paths or managed-service names
- New environment variables, secrets, or config keys read at runtime with no existing default
- New permissions implied by new API/SDK calls to a cloud provider

**2b. Locate and check the infrastructure repo's status**

Determine where infrastructure is defined — check `CLAUDE.md`/project docs for a documented path, infer it from existing config, or ask the user if it isn't obvious. Then check its state:
```bash
git -C <infra-repo-path> status --short
git -C <infra-repo-path> diff HEAD --name-only
git -C <infra-repo-path> status --short | grep "^??"
```
Read any modified infra-as-code files to understand what's already been wired up.

**2c. Cross-reference: code vs infra**

For each infra signal found in 2a:
- Does a matching resource definition exist in the infra repo?
- If yes — is it committed, or only present as an unstaged/untracked change?
- If no — flag it as a **missing infrastructure requirement**.

Also check for untracked schema/config files that should be committed, and modified infra files that are uncommitted (code is live but infra isn't deployed yet).

**2d. Include `Infrastructure Requirements` section in the review**

Always include this section in the output when this step applies (omit it entirely if the project has no infra-as-code layer — don't include an empty/not-applicable placeholder). Format:

```
## Infrastructure Requirements

| Resource | Type | Code reference | Infra status |
|---|---|---|---|
| <resource-name> | <e.g. queue + table> | <file:line> | ⚠️ infra modified but uncommitted |
| <schema-file> | <e.g. schema definition> | <path/in/infra/repo> | ⚠️ untracked — not yet committed |
```

Status values:
- ✅ committed and deployed
- ⚠️ present but uncommitted in infra repo
- ❌ missing — no infra resource found

Highlight any `⚠️` or `❌` rows prominently in the **Summary** so they are not missed before merge.

---

### 3. Check Downstream Consumer Impact (if applicable)

This step only applies if the code under review is a shared library/package that other repos or services depend on. Skip it if the project is a standalone application with no known external consumers.

- Identify the package/module name(s) being changed from the diff.
- Identify known consumer repos — check `CLAUDE.md`/project docs for a documented list, or ask the user which repos depend on this package if it isn't obvious.
- For each consumer repo found, search for usages of the changed package:
  ```
  grep -r "<package_name>" <consumer-repo-path> --include="*.py" -l
  ```
  (adjust the search pattern and file extension to the consumer's language)
- For each usage site found, note:
  - Which functions/classes/entry points from the changed package are used
  - Any field names, attributes, or response keys referenced (these break silently if renamed)
  - Whether the consumer has tests covering this usage, or just imports it
- Include a **Downstream Impact** section in the review findings.
- Keep this strictly separate from the main **Findings** section: bugs, edge cases, or migration mistakes that live in the downstream repo (not in the repo being reviewed) belong in **Downstream Impact**, not in **Findings** — even if discovered while investigating downstream impact (e.g. by running the downstream test suite against a local editable link). **Findings** covers only the diff in the repo actually being reviewed.

### 4. Invoke Devils-Architect Agent
- Use the @devils-architect agent from `./ai-journey/setup/.claude/agents/devils-architect.md`
- Provide:
  - Current code changes (diffs)
  - List of modified files
  - Branch name for context
  - Downstream consumer usage findings (if any, from step 3)
- Provide the combined diff (committed + staged + unstaged) so the review covers everything in flight, not just what's been committed
- Provide the infrastructure cross-reference findings from step 2 (if applicable)
- Request adversarial review focusing on:
  - Potential bugs and edge cases
  - Security vulnerabilities and exploits
  - Performance problems and bottlenecks
  - Code quality and maintainability issues
  - Design flaws and architectural problems
  - Assumption violations
  - Error handling gaps
- Request a likelihood evaluation for every finding, as defined in the agent's **Likelihood Evaluation** section: how likely it is in the current one-machine demo and in a potential production setup, the trigger for each, and a fix-now or defer verdict
  - **Breaking changes for downstream consumers** (renamed fields, changed signatures, removed models, altered return shapes)

### 5. Determine Review Round Number
- List existing files in `temp/code-review/` matching `*BRANCH_SLUG-devil-review-*.md` (see step 6 for how `BRANCH_SLUG` is built; the leading `*` covers the timestamp prefix)
- Round number `N` = count of existing matching files + 1 (first review on this branch is round 1, the next is round 2, etc.)

### 6. Output & Save Review
- Create folder: `mkdir -p temp/code-review`
- Build `BRANCH_SLUG`:
  - `TICKET_ID`: Ticket/issue ID extracted from the branch name, if the project uses one (e.g. `PROJ-4426`). If no ticket ID found, omit this segment.
  - `TICKET_SLUG`: The human-readable slug portion of the branch name after the ticket ID (e.g. `auth-refactor`). If no ticket ID found, use the full branch name sanitized.
  - `BRANCH_SLUG` = `TICKET_ID-TICKET_SLUG` (or just the sanitized branch name if no ticket ID)
- Build `TIMESTAMP` from the local time when the report is written: `date +%Y%m%d_%H%M`
- Generate filename: `TIMESTAMP-BRANCH_SLUG-devil-review-N.md`, where `N` is the round number from step 5. The timestamp prefix is required
- Example: `20261205_1205-PROJ-4426-auth-refactor-devil-review-1.md`
- Save full review to file:
  - Include review findings, each with its concrete recommended fix written inline immediately after the problem is described
  - Include severity levels
  - Include for each finding the demo likelihood, the production likelihood, their triggers, and the verdict
  - Include affected files
  - Include a condensed Fix Summary as the final section, recapping every fix already detailed inline above
- Display review file path and summary to user

## Example Output Location
```
temp/code-review/20261205_1205-PROJ-4426-auth-refactor-devil-review-1.md
temp/code-review/20261206_0930-PROJ-4426-auth-refactor-devil-review-2.md
temp/code-review/20261206_1415-no-ticket-main-devil-review-1.md
```

## Output Format
- Markdown file with clear sections, **in this order**:
  - Summary (one-liner)
  - **Evaluation Overview** — one table row per finding: number, title, severity, demo likelihood, production likelihood, verdict (fix now / defer). Order by severity, then demo likelihood
  - **Infrastructure Requirements** (only if step 2 applies to this project — table of resources, types, code refs, and infra status; call out ⚠️/❌ rows in the summary)
  - **Findings** (categorized by severity) — bugs, edge cases, design flaws, and process gaps found in the **current repo's own diff only**. Never fold in bugs discovered in a downstream consumer repo, even if they were more severe or more interesting than what's in the current diff. **Each finding must include its concrete recommended fix inline**, right where the problem is described — what the code should look like, not just "fix this." Don't defer the fix to a later section.
  - **Downstream Impact** (only if step 3 applies to this project — a separate, later section; omit entirely if no consumers found) — affected consumer files, what breaks, and any bugs/findings specific to the downstream repo itself (e.g. a mistaken migration, stale fixtures, or issues only visible by running the downstream test suite). This section may have its own severity-tagged findings list, but it must stay visually and structurally separate from the main **Findings** section above — a reader should be able to stop after **Findings** and have the complete picture of what's wrong with the repo under review, with downstream fallout as an additional, clearly-labeled concern. Same rule applies: findings here also carry their fix inline.
  - Affected Files
  - **Fix Summary** — a condensed checklist recapping every fix already detailed inline above, one line per finding (e.g. "1. Add null-check before dereferencing `result` in `fetch_user`"). This is a scannable recap for triage, not new detail — don't re-explain the problem, just the action.
  - Questions for Author
