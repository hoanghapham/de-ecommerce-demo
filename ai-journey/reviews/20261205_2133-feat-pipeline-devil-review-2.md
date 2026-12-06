# Adversarial review: `feat/pipeline` vs `main`, round 2

Scope: local demo only. Likelihood is rated for the local setup only.

The repository changed during the review (commit `59edb4f` at 21:40, then edits to `ai-journey/`, `README.md` and four test docstrings around 21:44). Findings reflect the state at about 21:47. Runs used a scratch copy taken before the 21:44 edits; no file under `src/`, `dbt/` or `scripts/` differs from `HEAD`.

## Summary

The data path is correct on the delivered data, but one policy choice leaves one of three merchants with no views at all, the completeness check cannot see a skipped delivery, and the AI journey is partly uncommitted and partly placeholders.

**1. Does the plan stick to the instruction?** Mostly. One interpretation is unwarranted and serious: any non-duplicate rejection blocks the merchant's whole release (finding 1). There is moderate over-building in checks (finding 6). Smaller gaps: the run time of the proof and tests (5), and no duplicate check on the resolved lines (12).

**2. Does the solution stick to the plan and the instruction?** The code follows the plan closely. The gaps are in the deliverables (2, 3, 7, 8). The completeness check is weaker than the plan's wording (4). Code over-engineering is limited (9).

**Faithful and proportionate, briefly:**

- Admission gives 29 admitted, 3 rejected (1 duplicate), and `m-1002` sequence 7 missing.
- `daily_revenue`, `article_performance` and `stock_on_hand` of `m-1001` and `m-1003` match an independent recomputation from the raw CSVs exactly.
- Atomic release (temp folder, `os.replace`, then `LATEST` swap) is sound for a local filesystem.
- Per-merchant isolation (paths, one DuckDB file per run) is built into the layout.
- The releases of both shuffled proof runs are byte-identical to the baseline.
- Dagster as the single chosen bonus is in scope.

**Broken references:** at the start of the review, `AGENTS.md` and other files pointed at `ai-journey/agent_docs/plan.md`, which did not exist. This was fixed in the working tree during the review. Old paths remain only in the history entries of `progress.md` and in the triage report.

## Evaluation Overview

| # | Title | Severity | Demo likelihood | Verdict |
|---|---|---|---|---|
| 1 | A rejected delivery blocks the merchant's release for good | Critical | Certain | Fix now |
| 2 | Deliverables are not committed | High | Certain (if pushed as is) | Fix now |
| 3 | AI journey links lead to placeholders | High | Certain | Fix now |
| 4 | Completeness check passes when load skips a delivery | High | Unlikely | Fix now |
| 5 | Proof and test suite take over a minute | Medium | Certain | Simplify |
| 6 | Checks beyond the instruction and the data | Medium | Certain | Simplify / remove |
| 7 | README is far over "about half a page" | Low | Certain | Fix now |
| 8 | Triage example has no recorded review of the fix | Low | Certain | Fix now |
| 9 | Dead or ineffective code | Low | Certain | Simplify / remove |
| 10 | Some dbt joins are not scoped by merchant ID | Low | Certain (rule); Not applicable (leak) | Leave as is |
| 11 | A second unknown line would block `m-1003` | Low | Unlikely | Leave as is |
| 12 | No uniqueness test on the resolved lines | Low | Unlikely | Fix now |
| 13 | The proof never compares release files | Low | Unlikely | Fix now |
| 14 | `release_id` does not cover everything in the release manifest | Low | Unlikely | Leave as is |

## A) Plan vs instruction

### [CRITICAL] 1. A rejected delivery blocks the merchant's release for good (confirmed)

Affected: `ai-journey/plan/plan.md:137,237`; `src/de_ecommerce_demo/defs/admission.py:123-143,202`; `README.md:65-67`.

Instruction:

- `takehome_instructions.md:47-48`: "A delivery that fails is kept aside with a reason and contributes nothing downstream."
- `:51-52`: "For each merchant, build three views from the accepted deliveries"
- `:62`: "A pipeline run produces a complete, versioned release per merchant"

Plan:

- `:137`: "A rejection other than a duplicate fails the blocking asset check ... nothing downstream runs"
- `:237`: "Publish nothing while the merchant has a rejected delivery, duplicates excluded"

- **Risk:** `m-1002` never gets a view or a release.
- **Mechanism:** the two intentional defects stay in the read-only `data/deliveries/`, so the check fails on every run. A corrected re-delivery would not clear it, because the old folder is still rejected (the triage report shows this with a made-up re-delivery). The instruction says the bad delivery contributes nothing; the plan lets it remove the contribution of the 9 good ones. "Stale data is better than wrong data" does not apply: there is no earlier release, and the accepted data is not wrong.
- **Blast radius:** one of three merchants. No views, no reconciliation and no idempotency evidence for it. Defects in its accepted deliveries stay hidden behind admission. `rejected_deliveries` in the release manifest (`release.py:105`) and its part of `release_id` (`release.py:47`) are always empty in a full run, so they are dead.
- **Likelihood:** Certain. Both pipeline runs showed `m-1002 FAILED / not run / none`.
- **Mitigation:** keep the alert and the failed ERROR check, but do not block.

  ```python
  check_specs=[dg.AssetCheckSpec(REJECTION_CHECK, asset="admission", blocking=False)],
  ```

  `m-1002` then publishes from its accepted deliveries, and the manifest records the two rejections and the gap at sequence 7. The existing views tests already show all three merchants passing every check on that accepted set. Decide the exit code: the overview still marks `admission` as FAILED (`run_pipeline.py:68-73`), but a non-blocking check leaves the run successful, so derive the exit code from the alerts if it should stay non-zero. Update `plan.md:137,237`, `README.md:65-67`, `docs/results.md`, `docs/running.md`, the blocked-merchant assertions in `tests/` and `prove_idempotency.py:45,173-178`.
- **Verdict:** Fix now. This is a deliberate override of the agent (`ai-journey/README.md`, "Where I overrode it"). If it is kept, state in the README that one delivered merchant gets no output, why that still meets `:62`, and how an operator would ever unblock it.

### [MEDIUM] 5. Proof and test suite take over a minute (confirmed timing, interpretive requirement)

Affected: `scripts/prove_idempotency.py:47,299-305`; `docs/running.md:56-68`; `plan.md:257`.

`takehome_instructions.md:109-110`: "Everything runs locally with one or two commands and finishes in well under a minute on a laptop." The plan applies this only to the pipeline (`:257`, "The full run must finish in well under a minute").

- **Risk:** a reviewer runs the three documented commands and two of them miss the limit.
- **Mechanism:** measured here: pipeline 21 s (empty output) and 14 s (rerun); proof 72 s and 76 s; `pytest` 161 s (50 passed). `plan.md:18` and instruction `:166` both argue against a large suite.
- **Blast radius:** reviewer experience and a stated technical requirement. No data impact.
- **Likelihood:** Certain.
- **Mitigation:** cut to `SEEDS = (7,)`, and submit the independent proofs' runs to the pool together instead of proof by proof (saving not measured). Trim tests that repeat the proof (`test_release.py:112-129`: second run publishes nothing, identical files). `pytest` is not needed to run the quality checks, which run inside the pipeline; say so in `running.md:49-60`.
- **Verdict:** Simplify.

### [MEDIUM] 6. Checks beyond the instruction and the data (confirmed)

Affected: `plan.md:173,176,178,213`; `dbt/tests/order_lines_price_and_cost_known.sql`; `dbt/tests/stock_movements_unknown_sku_share.sql`; `dbt/tests/views/unknown_article_lines.sql`; `dbt/models/sources.yml:22-29,48-55,87-94,108-115`.

Instruction `:70-73` asks for completeness, duplicates, referential integrity and reconciliation. `AGENTS.md` says "Describe and build only for cases the delivered data shows."

- **Risk:** more SQL to read and defend, and one odd line reported several times.
- **Mechanism:**
  - Price and cost against article history: not asked, and passes on all delivered data.
  - Stock movement unknown-SKU share (error above 1%): the data has zero unknown movements.
  - `unknown_article_lines`: repeats the source warning `order_lines_known_sku`; the same line is also in the exceptions log and CSV and in `lines_match_sale_movements`.
  - `not_null` on source `merchant_id` and `delivery_id` (8 tests): `load.py:95-97` writes both from the folder path, so they cannot fail.
- **Blast radius:** readability, run time, and the evaluator's "small and testable" criterion (`:148`).
- **Likelihood:** Certain (present on every run).
- **Mitigation:** delete the three SQL tests and the 8 `not_null` entries; keep `order_lines_known_sku`, `stock_movements_known_sku`, `unknown_article_share`, and `not_null` on the CSV ID columns. Update `plan.md:173,176,178` and the expected warning set in `tests/test_views.py:177`. The exceptions CSV and `lines_match_sale_movements` are also extras, but they are small and support the unknown-article reflection: leave them.
- **Verdict:** Simplify / remove.

### [LOW] 11. A second unknown line would block `m-1003` (confirmed arithmetic)

Affected: `plan.md:90-91`; `dbt/dbt_project.yml` (`unknown_sku_error_share: 0.01`); `dbt/tests/views/unknown_article_share.sql`.

- **Risk:** the 1% threshold turns one more odd line into a blocked merchant.
- **Mechanism:** `m-1003` has 185 resolved lines; 1 unknown is 0.54%, 2 would be 1.08%. The instruction asks for no threshold.
- **Blast radius:** `m-1003` keeps its old release.
- **Likelihood:** Unlikely. Needs a new delivery; the data is fixed.
- **Mitigation:** question for the author: what makes 1% right when it means "two lines" at this volume? Say that in the reflection.
- **Verdict:** Leave as is.

### [LOW] 12. No uniqueness test on the resolved lines (confirmed gap)

Affected: `plan.md:219`; `dbt/models/views.yml:5-12`.

- **Risk:** instruction `:70-71` asks for "no duplicate orders or lines", but only the per-delivery source rows are tested. The layer that removes resends has no grain test.
- **Mechanism:** `resolved_order_lines` declares the grain "one row per order_id and line_no" (`resolved_order_lines.sql:9`) and nothing asserts it. Totals reconciliation would catch most fan-outs, only indirectly.
- **Blast radius:** a regression in resolution would be reported as a revenue mismatch instead of the duplicated keys.
- **Likelihood:** Unlikely. Needs a model change.
- **Mitigation:**

  ```yaml
  - name: resolved_order_lines
    data_tests:
      - dbt_utils.unique_combination_of_columns:
          name: resolved_order_lines_one_row_per_line
          arguments:
            combination_of_columns: [order_id, line_no]
  ```
- **Verdict:** Fix now (small, and named in the instruction).

## B) Solution vs plan and instruction

### [HIGH] 2. Deliverables are not committed (confirmed from `git status`)

Affected: `ai-journey/` (untracked), `docs/results.md` (untracked), `.claude/commands/` (untracked), `README.md`, `AGENTS.md`, `.claude/`, `tests/` (modified), `docs/agent_docs/*` (deleted, not staged).

- **Risk:** the pushed repository has no `ai-journey/` folder, which instruction `:127-130` and `:170-174` require and weigh "on par with the code itself".
- **Mechanism:** `HEAD` still holds the old `docs/agent_docs/` layout and none of the new folder. The committed README links to files that are untracked.
- **Blast radius:** the required deliverable and its links.
- **Likelihood:** Certain if the branch is pushed or merged as it stands.
- **Mitigation:** after fixing finding 3, commit the move, `ai-journey/`, `docs/results.md`, `.claude/commands/` and the modified files; confirm with a clean `git status` and a link check on a fresh clone. Check the triage logs for local home paths before publishing.
- **Verdict:** Fix now.

### [HIGH] 3. AI journey links lead to placeholders (confirmed)

Affected: `ai-journey/reviews/feat-pipeline-devil-review-1.md`, `ai-journey/reviews/20261205_1230-clean-code-whole-project.md`, `ai-journey/setup/AGENTS.md`, `ai-journey/setup/agent_docs/README.md`, `ai-journey/README.md:82-114`; cited from `closed-loop.md:44`, `workflow.md:21-22`, `prompts.md`.

- **Risk:** the strongest evidence of checking agent output cannot be opened.
- **Mechanism:** both reports say "Placeholder: the report is not in this folder yet." `closed-loop.md:44` cites "finding 2" of one. `ai-journey/README.md:82-114` describes an untried "Planned layout" with placeholder files.
- **Blast radius:** instruction `:93-95` and `:157-159`.
- **Likelihood:** Certain.
- **Mitigation:** copy the two real reports in. Either do the setup move or delete the placeholders and the whole "Planned layout" section; the instruction asks for the setup "as ... used".
- **Verdict:** Fix now.

### [LOW] 7. README is far over "about half a page" (confirmed)

Affected: `README.md`.

- **Risk:** the key decisions get buried. Instruction `:115`: "A short README (about half a page)"; `:122`: reflections of "2 to 3 sentences or bullet points each".
- **Mechanism:** 144 lines, about 1,470 words. `progress.md:193` records that the limit was dropped for the draft. It also never says in the README body that `m-1002` gets no release on the delivered data (see finding 1).
- **Blast radius:** the "Judgment" criterion (`:152-154`).
- **Likelihood:** Certain.
- **Mitigation:** drop the repository layout and layer tables (move to `docs/`), keep the five required decisions, the thousands-of-merchants bullets and two short reflections. In the unknown-article reflection, replace "Probably we can add extra columns" with a decision.
- **Verdict:** Fix now.

### [LOW] 8. Triage example has no recorded review of the fix (confirmed)

Affected: `ai-journey/triage/m-1002-B007/`; `.claude/commands/triage-issue.md:70`.

- **Risk:** instruction `:100-102` asks for the triage "with its reasoning and your review visible".
- **Mechanism:** your opinion on the hypotheses is recorded, but there is no `review.md`, and the report's "decision needed" (superseding a rejected delivery) has no answer. The report also describes the older block at `release`; `ai-journey/README.md:61` says so, but its step 9 command no longer finds anything.
- **Blast radius:** the agentic bonus.
- **Likelihood:** Certain.
- **Mitigation:** add a short `review.md`: cause accepted or not; fix 1 and fix 2 accepted or rejected, and why. Finding 1 answers fix 2.
- **Verdict:** Fix now.

### [LOW] 9. Dead or ineffective code (confirmed)

Affected: `tests/test_admission.py:24`; `scripts/prove_idempotency.py:82-99`; `src/de_ecommerce_demo/defs/release.py:157-164`.

- **Risk:** code that looks like it proves or protects something and does not, or guards a rare case.
- **Mechanism:** `TRIAGE_DIR` is defined and never used, so the "triage example folder exists" criterion (`plan.md:141`) is not encoded. The `Path.iterdir` shuffle has no effect because `admission.py:46` sorts immediately; only the load-order shuffle reaches anything. The `try/except OSError` that deletes a version after a failed `LATEST` swap guards a very unlikely event, against your stated preference; an unreferenced version folder is harmless, since the next number skips it.
- **Blast radius:** readability.
- **Likelihood:** Certain (present).
- **Mitigation:** delete `TRIAGE_DIR` (or assert the folder exists); delete the `iterdir` patch and its docstring line; reduce the release block to the following, unless you asked for the rollback.

  ```python
  version = move_to_next_version(merchant_dir, unfinished)
  point_latest_at(merchant_dir, version)
  ```

  The Parquet re-check (`release.py:77-90`) and the queued-run limit (`dagster.yaml`, UI runs only) are planned and small: leave them.
- **Verdict:** Simplify / remove.

### [LOW] 10. Some dbt joins are not scoped by merchant ID (confirmed)

Affected: `dbt/tests/order_lines_price_and_cost_known.sql:16-17`; `dbt/tests/generic/exists_in_same_delivery.sql:7`; `dbt/tests/stock_movements_unknown_sku_share.sql:5`.

- **Risk:** breaks the `AGENTS.md` rule "Scope every path, key and join by merchant ID".
- **Mechanism:** joins use `sku` or `(delivery_id, column)` only.
- **Blast radius:** none today: each database holds one merchant.
- **Likelihood:** rule broken: Certain. Cross-merchant leak: Not applicable.
- **Mitigation:** finding 6 removes two of the three. If you want the rule literal, use `using (merchant_id, delivery_id, {{ column_name }})` in the generic test.
- **Verdict:** Leave as is.

## C) Bugs and correctness

### [HIGH] 4. Completeness check passes when load skips a delivery (confirmed by mutation)

Affected: `src/de_ecommerce_demo/defs/load.py:83-86,120-121`; `dbt/tests/completeness_against_manifests.sql`; `plan.md:168`.

`plan.md:168`: "The loaded `delivery_id`s are exactly the admitted list". Instruction `:70-71`: "at least completeness against the manifests".

- **Risk:** an accepted delivery is lost and the release is published with every check green.
- **Mechanism:** `expected_row_counts` is filled by the same loop that loads the rows. The admitted list never reaches the check. A delivery that is not iterated is missing from both sides, and the view reconciliations compare against the same loaded tables.
- **Reproduced:** in a scratch copy, changing `load.py:120` to `for delivery_id in delivery_ids[:-1]` published `v1` for `m-1001` and `m-1003` (loaded orders dropped from 79 to 70 and from 103 to 94), completeness passed, and all 50 tests passed. The log still said `deliveries=10`. Only the shuffled-order proof failed, because which delivery was dropped then depended on the load order. With the order-independent variant `sorted(delivery_ids)[:-1]`, all 50 tests and all 5 proofs passed.
- **Blast radius:** silently wrong revenue, margin and stock: the "nothing lost" promise.
- **Likelihood:** Unlikely. Needs a regression in the load step; current code loads every delivery.
- **Mitigation:** write the expectations from the admission result, outside the load loop, and remove `load.py:83-86`.

  ```python
  # load_merchant(context, data_root, admitted: AdmissionResult), after create_tables
  connection.executemany(
      f"INSERT INTO {schema}.expected_row_counts VALUES (?, ?, ?)",
      [
          [delivery["delivery_id"], file["name"], file["rows"]]
          for delivery in admitted.accepted
          for file in delivery["files"]
          if file["name"] in REQUIRED_FILES
      ],
  )
  ```

  Adjust the `load_merchant` patch in `prove_idempotency.py:96-99`. Rerun the mutation: completeness must fail. (Suggested code, not run.)
- **Verdict:** Fix now.

### [LOW] 13. The proof never compares release files (confirmed from code)

Affected: `scripts/prove_idempotency.py:191-207,229-232`.

- **Risk:** instruction `:66` asks for "identical releases"; the proof shows identical `release_id` and view rows.
- **Mechanism:** the second-run proof re-reads the files that were not rewritten, so its content comparison cannot differ. The shuffled runs ignore the Parquet bytes and `release_manifest.json`.
- **Blast radius:** a non-deterministic manifest or export would pass the proof. Today the shuffled releases are byte-identical (checked on the proof output).
- **Likelihood:** Unlikely.
- **Mitigation:** in `prove_order_does_not_matter`:

  ```python
  assert digest_files(latest_dir(data_root, merchant)) == digest_files(latest_dir(baseline, merchant)), (
      f"{subject}: Shuffled run changed the release files"
  )
  ```
- **Verdict:** Fix now.

### [LOW] 14. `release_id` does not cover everything in the release manifest (confirmed, made-up scenario)

Affected: `src/de_ecommerce_demo/defs/release.py:40-50,104`; `plan.md:95`.

- **Risk:** the published manifest goes stale, although `plan.md:95` says it "never goes stale".
- **Mechanism:** the hash holds `(batch_id, sha256)` pairs; the manifest also records `delivery_id` and the original manifests (`sequence`, `created_at`). Made-up scenario on scratch: with the original B005 folder of `m-1001` removed, the re-delivery is admitted instead and `release_id` is unchanged, so the release would still name the removed folder.
- **Blast radius:** provenance in the manifest; view values unchanged in this scenario.
- **Likelihood:** Unlikely. The delivered folders are fixed.
- **Mitigation:** none needed; correct the claim in `plan.md:95`.
- **Verdict:** Leave as is.

**Not raised:** blank non-ID values (for example a null `status`) would pass the checks, and silently rounded decimals pass the load. Neither occurs in the data and both are recorded as accepted (`progress.md:27`, `README.md:49-55`). Running downstream assets without `admission` is likewise a recorded choice (`progress.md`, 2026-12-05).

## Affected Files

- `src/de_ecommerce_demo/defs/{admission,load,release}.py`
- `scripts/prove_idempotency.py`
- `dbt/models/{sources.yml,views.yml}`, `dbt/dbt_project.yml`, `dbt/tests/`
- `tests/{test_admission,test_release,test_views}.py`
- `README.md`, `docs/{running,results}.md`
- `ai-journey/{README,closed-loop,workflow,prompts}.md`, `ai-journey/plan/plan.md`, `ai-journey/reviews/`, `ai-journey/setup/`, `ai-journey/triage/m-1002-B007/`

## Fix Summary

1. Make the rejection check non-blocking, so `m-1002` publishes from its accepted deliveries.
2. Commit `ai-journey/`, `docs/results.md`, `.claude/commands/` and the pending moves and edits.
3. Add the two real review reports; do the setup move or delete its placeholders and plan.
4. Fill `expected_row_counts` from the admission result, outside the load loop.
5. Shorten the proof and trim overlapping tests.
6. Remove three redundant or data-absent tests and the 8 `not_null` tests on constant columns.
7. Cut the README towards the requested length.
8. Add `review.md` to the triage case.
9. Delete `TRIAGE_DIR`, the ineffective `iterdir` shuffle and the `LATEST` rollback.
10. Leave join scoping as is (finding 6 removes most of it).
11. Keep the 1% threshold; justify it in the reflection.
12. Add a uniqueness test on `resolved_order_lines`.
13. Compare release file digests in the shuffled proof.
14. Correct the "never goes stale" claim.

## Questions for Author

1. Is it acceptable to submit with no views for one of three merchants? If so, what would an operator do to unblock `m-1002`, given that a re-delivery does not?
2. Do you read "well under a minute" as covering the proof and tests, or only the pipeline run?
3. Was the removal of a version after a failed `LATEST` swap something you asked for?
4. Will the two earlier review reports be added before submission?
