# Adversarial review: `feat/pipeline` vs `main`, round 3, 6 Dec

Written by Claude (Sonnet 5.5): a `devils-architect` review agent, with its main findings spot-checked by the Claude Code session that ran it. Head reviewed: `f47bd88`. No tracked file was changed by the review; runs used scratch copies.

## Summary

The solution matches the requirements and the plan in its data path. There is no new Critical or High finding. The largest gaps against the requirements are known and were kept by earlier decisions: `m-1002` gets no output, the completeness check cannot see a skipped delivery, and the README, proof and test suite exceed their size or time targets. New or reopened: 4 Medium and 5 Low.

## What was run

| Check | Result |
| --- | --- |
| `uv sync` and `dbt deps` on a fresh clone | OK |
| `scripts/run_pipeline.py`, empty output, then rerun | `m-1001` and `m-1003` publish `v1`, then unchanged; `m-1002` fails at admission; exit 1; 2 alerts. 19.6 s reported (32 s wall), then 13.5 s |
| `scripts/prove_idempotency.py` | 5 of 5 pass, 72 s |
| `uv run pytest` | 51 passed, 157 s |
| `dg check defs`, `dg launch` for `m-1001` and `m-1002` | Definitions load; `m-1001` succeeds, `m-1002` fails at admission |
| Independent recomputation of the three views from the raw CSVs | Exact match for `m-1001` and `m-1003`; also for `m-1002` on a copy without its two rejected deliveries |
| Replay in upload order, 11 rounds | Final release manifests of `m-1001` and `m-1003` equal the one-shot run. `m-1002` publishes `v1` to `v6`, then is blocked |
| Claims in the documents: 29 of 32 admitted, sequence 7 missing, `SKU-9999` without a stock movement, 7 negative-stock pairs, 38 `open` orders worth 10,503.59 | Hold |

## Findings

### Medium

#### M1. The run overview shows `version none` for a blocked merchant that still has a release

- **Where:** `scripts/run_pipeline.py`: `report_run` sets the version only from a `release` materialization, and `format_overview` prints `r.release or "none"`.
- **Evidence:** in the replay in upload order, the last round prints `m-1002  FAILED  not run ... none` while `released/m-1002/LATEST` is `v6`.
- **Impact:** an operator reading the overview would think consumers have nothing, when they are reading old numbers. A one-shot run from empty output does not show this.
- **Fix:** when a run materializes no release, read the merchant's `LATEST` and show, for example, `still v6`.

#### M2. The triage records no review of the proposed fix

- **Where:** `ai-journey/triage/reports/main.md`, "Review": the conclusion was accepted, and "The proposed fix is not covered by this acceptance." `ai-journey/closed-loop.md`, row 8 of the second loop, points to this section as the handling of the earlier finding.
- **Requirement:** `docs/takehome_instructions.md:100-102`: "propose the fix, with its reasoning and your review visible".
- **Fix:** accept, reject or defer each of the three proposed fixes, with a reason. This is the author's text to write.

#### M3. The "thousands of merchants" section does not say what replaces the atomic release on object storage

- **Where:** `README.md`, "Storage layout" proposes GCS or S3; "Atomic, versioned releases" relies on renaming a folder with `os.replace`.
- **Mechanism (inferred, not run):** object stores generally have no atomic rename of a prefix (GCS buckets with hierarchical namespace are an exception). The pointer would also need a conditional write, as the one-run-per-merchant limit covers queued runs only.
- **Fix:** one bullet: write to an immutable version prefix, then publish with one conditional write of `LATEST` (generation or ETag precondition).

#### M4. The plan keeps ticked items and "Done when" criteria that the solution does not meet as written

| `working_plan.md` | Says | Actual |
| --- | --- | --- |
| Line 240 | A first run publishes version 1 for each merchant | `m-1002` publishes nothing (run) |
| Lines 181, 200, 221 | Results for all three merchants | `m-1002` stops at admission; the tests of later steps use a copy without its two rejected deliveries |
| Line 169, under a ticked item | The loaded `delivery_id`s are exactly the admitted list | `completeness_against_manifests.sql` compares loaded rows with `expected_row_counts`, which the same load loop fills, so a skipped delivery is on neither side. Raised before; the verdict was "ignore" |
| Line 246 | Shuffle the order in which deliveries are discovered and processed | `progress.md` records that admission sorts what it finds, and later changes to the proof |

The decisions behind most of these are recorded. The plan text was not brought in line, although `policies.md` asks to stop when acceptance criteria change.

- **Fix:** amend the four rows, for example "on the data without the two rejected `m-1002` deliveries".

### Low

#### L1. No test or proof fails if upload time decides which order version wins

- **Evidence:** in a scratch copy, `resolved_order_lines.sql` was changed to order by `delivered_at desc, delivery_id desc`. Result: 51 tests passed and 5 of 5 proofs passed.
- **Context:** the code is correct. Skipping a late-batch check is a recorded decision, because upload order never conflicts with sequence for any order in the delivered data, and the late delivery proof was removed on request. The mutation shows what that decision leaves unshown. The `arg_max` reconciliations resolve by `updated_at` on their own, so on conflicting data they should block the release (inferred).
- **Fix:** none required. Optionally say in the README that the delivered data never exercises the conflict.

#### L2. The isolation check is narrower than the README suggests

`load.py` stamps `merchant_id` from the folder name, and the `only_values` tests in `views.yml` test that column. They catch SQL that rewrites it, not foreign rows inside a delivery's files. No such rows were found to be in the delivered data: only the manifest claim of B011 is wrong. Fix the wording; no new safeguard is needed. (Inferred.)

#### L3. The run instructions do not say that exit code 1 is expected on the delivered data

`docs/results.md` says that `m-1002` gets no release; `docs/running.md` only says a failed merchant makes the command exit non-zero. One sentence there would stop a reader from taking it for a broken setup.

#### L4. A committed triage script no longer runs

`ai-journey/triage/work/combine_reports.py` reads `work/originals/`, which is not in the repository (`FileNotFoundError`). The output of `build_report.py` matches neither `main.md` nor `appendix.md`. Remove them or mark them as historical.

#### L5. Text clean-up

- `README.md`, "A rejected delivery blocks the release", ends with a broken sentence: "The rejected should be removed after marked as fixed or can be safely ignored."
- `ai-journey/agent_docs/progress.md:48` names another repository of the author's. Check that this is fine to submit.

## Requirements

| Requirement | Status | Note |
| --- | --- | --- |
| Admission: checks, reason kept, duplicate harmless | Met | |
| A rejected delivery contributes nothing | Met | The block also removes the merchant's other deliveries from the output |
| Three views per merchant | Partly | 2 of 3 merchants on the delivered data (kept decision). View logic matches for all three |
| Latest state wins, cancelled excluded, order independence | Met | See L1 |
| No cross-merchant rows | Met | By layout; see L2 |
| Versioned, complete, atomic releases | Met | On the local filesystem |
| Proof of idempotency | Met for 2 merchants | `m-1002` never releases from the delivered data |
| A failure in one merchant leaves others untouched | Met | |
| Quality check: completeness | Partly | See M4, line 169 |
| Quality checks: duplicates, referential integrity, reconciliation, loud failure | Met | |
| Dagster bonus: partitions, retries, run overview | Met | See M1 |
| Agentic bonus: setup, workflow, closed loop, catch | Met | |
| Agentic bonus: triage with reasoning and review | Partly | See M2 |
| Python, SQL, DuckDB, reason for the stack | Met | |
| One or two commands, well under a minute | Met for the pipeline | Proof 72 s, tests 157 s (set aside earlier) |
| README of about half a page | Not met | About 1,560 words (set aside earlier) |
| README topics and run instructions | Met | See M3 |
| Reflection, 2 to 3 sentences or bullets each | Partly | The unknown-article part is longer and ends on an open idea |
| AI journey: plan, prompts, toolchain, judgment | Met | |

## Earlier reviews

- 5 Dec 21:33: the fixes for findings 6, 9, 10, 12, 13 and 14 are present. Finding 3 (placeholders) is resolved. Findings 1 and 2 are kept decisions; 4, 5 and 7 were set aside and still apply; 11 was set aside and not re-run. Finding 8 is open again, see M2.
- 5 Dec 12:18: the `open` orders fix is present. No recorded verdict was found for findings 14 and 19; they were not re-run. Finding 18 overlaps L1.

## Downstream DAG impact

Not applicable.

## Affected files

`scripts/run_pipeline.py`, `README.md`, `docs/running.md`, `ai-journey/plan/working_plan.md`, `ai-journey/triage/reports/main.md`, `ai-journey/triage/work/`, `ai-journey/closed-loop.md`, `ai-journey/agent_docs/progress.md`, `dbt/models/views.yml`, `dbt/tests/completeness_against_manifests.sql`, `dbt/models/resolved_order_lines.sql`

## Recommended order

1. M2: write the verdict on the proposed triage fixes.
2. M4: bring the plan in line with the decisions.
3. M3, L3, L5: a few sentences in the README and `running.md`.
4. M1: show the version still being served.
5. L4: remove or label the old scripts.

## Questions for the author

1. Do you accept proposed triage fix 2 (an intact re-send supersedes the rejected delivery)? If not, how would an operator unblock `m-1002`?
2. Should the overview show the version still being served when a run fails?
3. On GCS or S3, what replaces the folder rename?
4. Were findings 14 and 19 of the first 5 Dec review rejected on purpose?

## Not checked

The Dagster UI, the run limit with two queued runs, the instructions for loading the Claude Code setup, the session transcript claims in `ai-journey/`, and the git hooks.
