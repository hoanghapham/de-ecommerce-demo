# Progress

Decisions and progress notes per phase, newest last. Checkboxes live in `../plan/working_plan.md`.

## 2026-12-03: dbt dependencies

Added `dbt-duckdb` (1.11.1, with `dbt-core` 1.12.8) and `dagster-dbt` (0.29.31, matches `dagster` 1.13.31). Definitions load. No dbt project exists yet.

## 2026-12-03: plan review decisions

Replaced the input ledger with a derived `release_id`, moved DuckDB work files to `data/work/`, added orchestration and proof phases, and removed the jaffle-shop placeholder assets (`defs/assets.py`). Per-phase "Done when" criteria in `plan.md` are proposed, awaiting approval.

## 2026-12-04: admission and quality check decisions

Admission outcome is only admit or reject. Among passing deliveries with the same `batch_id` and identical file digests, the earliest `delivery_id` is admitted and the others are rejected as duplicates. Added the `manifest.json` and manifest-against-files check steps, a completeness check to Quality check 1, and the unknown article share check (error above 1%) to Quality check 2. No code changed.

Rejected deliveries raise an alert (error log, repeated at the end of the pipeline command output) so they can be triaged and fixed later; duplicates only warn. `m-1002-B007` and the log of its rejection are to be kept in `ai-journey/triage/m-1002-B007/` as the triage example. Planned, not implemented.

Review follow-up: release manifests list rejected deliveries and missing sequences, and both enter `release_id`. Quality checks are Dagster asset checks. `dbt_utils` is approved. Concurrent releases are prevented with a Dagster pool: on a scratch asset, a pool with limit 1 blocked a second command-line run, while a `dagster/partition` run tag limit did not.

The next release version is the highest existing version folder + 1, so a folder left behind by a crashed run cannot block publishing.

Reconciliation tests compute expected figures from the source tables independently of the views. Hand-checkable expected values are verified in the Transformation verification script. No late-batch value check: in the current data, upload order never conflicts with sequence for any order.

Instruction cleanup: the precedence order is stated only in `AGENTS.md` (user, `AGENTS.md`, policies, plan, skills). Policies apply as written, with a review stop after each phase. Not-null checks cover ID fields only. Each run cleans only its own work folder. The alert block moved to Wrap up, which now has checkboxes, a "Done when" and run instructions in `docs/running.md`. The user writes the README and reflection.

Precedence changed: `docs/plan.md` now ranks above the policies. The review stop after each phase still applies. Not-null checks stay on ID fields only; the user accepted that blanks in other fields are not caught by that check.

## 2026-12-04: Admission implemented

Awaiting review. `uv run python scripts/verify_admission.py` passes all 12 checks over the 32 deliveries (29 admitted, 3 rejected, 1 duplicate).

Decisions:
- `DeliveryDecision.delivery_id` is the delivery folder name, as in the plan. The merchant folder is a separate `merchant_id` field. Added `sequence` and `duplicate_of`.
- `delivery_check_files` returns the list of mismatches instead of a boolean, so rejection reasons name the files.
- A manifest is also unusable when a field has the wrong type or a file name is not a plain name, which keeps a manifest from reading outside its delivery folder.
- Both `data/staging/<merchant_id>/` and `data/rejected/<merchant_id>/` are rebuilt on every run, so a delivery that is no longer rejected leaves no stale record.
- Only `OSError` is retried (3 retries, 2 s apart); after that the run fails with merchant, step, check and path as metadata. A rejection never fails the run.
- The data root is a Dagster resource (`data_root`), so checks and the proof can use a temporary copy. The merchant partitions are read from the repo's `data/merchants.json`.
- The triage log holds the `merchant=m-1002 step=admission` lines of a `dg launch` run, filtered with `grep`. It is named `run_log.txt` because `.gitignore` ignores `*.log`.

## 2026-12-04: manifest validation with Pydantic

Added `pydantic` as a direct dependency (approved by the user; it was already installed through Dagster). `manifest.json` is validated by the strict `Manifest` model in `utils.py`. Manifest rejection reasons now come from Pydantic and name the field, so a Pydantic upgrade can change their wording and therefore `release_id`.

## 2026-12-04: pre-commit hooks

Added `.pre-commit-config.yaml` and the ruff settings in `pyproject.toml`, following the `airflow-dags` repository without its cassette secret check, pytest or pyrefly settings. `data/`, `ai-journey/triage/` and `.claude/skills/` are excluded so hooks cannot rewrite source deliveries, their copies or vendored skills. `pre-commit` is the locally installed tool, not a project dependency.

## 2026-12-04: admission row counts removed

At the user's request, admission no longer logs or records rows per file. It logs delivery counts only; the plan's "row counts per step" is not covered for this step.

## 2026-12-04: admission check as pytest

Added `pytest` to the dev dependencies (approved by the user). `uv run pytest tests/test_admission.py` replaces `scripts/verify_admission.py` as the encoded "Done when" criteria. It runs against a temporary copy of the deliveries, so the check that deliveries stay unmodified covers that copy.

## 2026-12-04: quality check on accepted inputs implemented

Awaiting review. `uv run pytest` passes. On the delivered data all three merchants have no errors and one warning, `order_lines_known_sku` for `SKU-9999` in `m-1003`.

The branch `feat/pipeline` lacked commit `c057108`. At the user's choice, `docs/plan.md`, `AGENTS.md`, `docs/docs_agent/policies.md`, `docs/ecommerce.dbml` and the two dbt skills were restored from `main`; the Admission boxes were re-ticked. `data/work/`, `data/exceptions/`, `*.duckdb` and the dbt output folders were added to `.gitignore`.

Decisions:
- The dbt project is in `dbt/`; `dbt_utils` 1.4.2 is pinned by `package-lock.yml`.
- The tests are Dagster asset checks built from the dbt manifest in a `multi_asset_check` that runs `dbt test` through `DbtCliResource`. `@dbt_assets` yields no source test checks while the project has no model. Revisit with the view models.
- `error` tests are blocking checks. Partitioned check specs are a preview feature of Dagster 1.13.31.
- The load keeps every column as text, so type errors are reported by tests. Integers and decimals must also match a pattern, because a cast would round them. Columns not in the schema are ignored.
- `only_values` replaces `accepted_values`, and `store_failures` is on, so that failures report whole rows. Up to 20 offending rows are logged and stored as check metadata.
- The unknown-article share for stock movements is two tests: a warning on any unknown SKU and an error above 1%.
- The manifest is parsed at definition time only when the dbt project changed.
- Load and its checks must run in the same run, because the database is in that run's work folder.
- Work folders are not yet removed after a successful run; the release step has to do that.

## 2026-12-04: referential checks as schema tests

At the user's choice, the four referential checks scoped to one delivery are declared in `sources.yml` with the custom generic test `exists_in_same_delivery`, replacing their singular SQL files. The built-in `relationships` test compares one column, which would need a combined key and would report only that string. `stock_movements_unknown_sku_share` stays a singular test.

## 2026-12-04: transformation implemented

Reviewed and accepted by the user, including the decisions below. `uv run pytest` passes (34 tests) and every expected value of the plan matches on the full data.

Decisions:
- At the user's request, the models were moved from `src/de_ecommerce_demo/queries/` to `dbt/models/`. They are tables in the `main` schema of the run's DuckDB database.
- The `views` step is one `@dbt_assets` op with one asset per model. All dbt sources map to the `load` asset, so a failed input check blocks it.
- At the user's request, order resolution, the unknown-article flag and the line revenue and margin are in a fourth model, `resolved_order_lines`. `daily_revenue`, `article_performance` and the exceptions file read from it.
- If two versions of an order have the same `updated_at` and `sequence`, the later `delivery_id` wins.
- `stock_on_hand` does not deduplicate movements; the input checks guarantee unique `movement_id`s.
- The exceptions file is always written, with only a header when there are no unknown lines.
- Parsing the dbt project moved to `project.py`, shared by the input checks and the views.

## 2026-12-04: quality check on views implemented

In review; the user approved the skipped checks of models that dbt skips and the SQL repeated in the reconciliation tests. `uv run pytest` passes (44 tests). On the delivered data every `error` test passes for all three merchants, and the only warnings are `unknown_article_lines` and `lines_match_sale_movements` for `SKU-9999` in `m-1003`.

Open from the plan's "Done when": an altered view fails the run before the step that follows the views, but "leaves `LATEST` unchanged" can only be checked once the release exists.

Decisions:
- The `views` step runs `dbt build`, so the tests on the models are Dagster asset checks of that step. `select="resource_type:model"` keeps the input checks out of it, and the input checks run with `--indirect-selection cautious` to keep the view tests out of theirs.
- A failed error test on a model makes dbt skip the models that read it. The step then fails.
- The check results of dagster-dbt are replaced by ones with the merchant and offending keys, using `evaluate_test` of the input checks.
- The unknown-article share is two tests, like the stock movement share: a warning on any unknown line and an error above 1%.
- Reconciliation tests resolve the latest order with `arg_max` from the sources. The resolution is repeated in three tests instead of a shared macro.
- Keys, measures and merchant isolation are schema tests in `dbt/models/views.yml`. The partition's merchant is passed as the dbt var `merchant_id`.
- The altered-view tests run against a temporary copy of the dbt project.
- The tests of the views and of their checks are in one file, `tests/test_views.py`, and share one run over the delivered data.
- To meet the run time requirement, the all-merchants command of the wrap-up will run the merchants one after another in one process (agreed with the user).

## 2026-12-04: atomic, versioned release implemented

Awaiting review. With `DAGSTER_HOME=$PWD/dagster_home`, a real run published `v1` for each merchant, and a second run of `m-1003` published nothing. This also covers the open point of the views quality check: an altered view total leaves `LATEST` and the released files unchanged.

Decisions:
- Version folders are `v<number>`, and `LATEST` holds that name.
- `admission` passes an `AdmissionResult` (accepted deliveries with their manifests, rejections without duplicates, missing sequences) to `load` and `release`.
- `release_id` hashes what the plan lists. Delivery ids of accepted deliveries are not part of it.
- The pipeline code version is `PIPELINE_VERSION` in `release.py`, raised by hand. A better way to bump it is left for later.
- At the user's request a version folder that was never published is not reused. If the `LATEST` swap fails, the release removes the folder it just renamed. A process killed between the two steps still leaves that folder, and the next run writes a new version. Inputs that return to an earlier state also get a new version, so `LATEST` never moves back.
- At the user's request the release manifest lists the Parquet files like a delivery manifest (`name`, `rows`, `sha256` of the file), records accepted deliveries as their original manifests, and holds no check results.
- The written files are compared with the views by row count and column totals.
- A successful run removes its work folder.
- The pool limit is in `dagster_home/dagster.yaml`. It only applies to runs that use that `DAGSTER_HOME`.

Known limitation: a run that is killed while it holds the `release` pool leaves the slot claimed, and later releases wait for it. Verified with a probe; `instance.event_log_storage.free_concurrency_slots_for_run(run_id)` frees it.

## 2026-12-04: release tests reduced

At the user's request, `tests/test_release.py` keeps only likely scenarios: the first release, a second run, changed inputs, recorded rejections and gaps, and identical files from identical inputs. Removed: failure before the `LATEST` swap, failure while writing, altered view total, new pipeline version, decimal money and the format of accepted deliveries.

With them, the user removed two "Done when" points from the plan: that a failure before the swap leaves readers on the previous version, and that an altered view total leaves `LATEST` unchanged. The idempotency proof still has to fail a merchant in the middle of its release.

## 2026-12-04: idempotency proof implemented

Awaiting review. `uv run python scripts/prove_idempotency.py` exits 0 with a PASS line for each proof, in about 2.5 minutes on a 10-core laptop. It ran the pipeline 84 times under `data/work/proof/`.

Decisions:
- The script runs the pipeline in worker processes, up to six at a time, each run with a throwaway Dagster instance. Their output goes to log files in the proof folder.
- The seeds are 7 and 42. Each is used for a run from empty output with shuffled folder listing and load order, and for adding the deliveries one at a time.
- Admission sorts the deliveries it finds, so the shuffled listing shows that discovery order has no effect.
- A run while deliveries are still missing may only be blocked by the `unknown_article_share` check; any other failure fails the proof. This happened in 4 runs, all of `m-1003`.
- The excluded accepted delivery is the one with the highest sequence that has no duplicate.
- The failed release is injected into `m-1002` after the first Parquet file, as a file error that persists through the retries.
- The proof folder is kept after a run and rebuilt by the next one.

## 2026-12-04: wrap-up implemented

Awaiting review. `uv run python scripts/run_pipeline.py` ran all merchants in 31 s on a 10-core laptop. A copy of the working tree without any output or virtual environment was installed and run by following `docs/running.md`, and published `v1` for each merchant. With a seeded defect in `m-1002`, the command showed the failed step and reason, finished the other merchants, listed the two rejection alerts and exited non-zero (`tests/test_run_pipeline.py`).

Decisions:
- The script runs the implicit asset job of the definitions in its own process, so runs look like those of `dg launch` in the UI.
- It uses `dagster_home/` unless `DAGSTER_HOME` is set.
- `--data-root` points it at another data folder, which the test uses.
- A step with a failed error check is shown as `FAILED`, with the check and its first offending row as the reason.
- A stuck `release` pool slot is not freed automatically; `docs/running.md` explains how to free it.
- The optional trimming of the test suite's run time is not done.

## 2026-12-05: one-at-a-time arrival removed from the idempotency proof

At the user's request, the proof no longer adds deliveries one at a time, and the plan no longer asks for it. Order independence is shown by shuffled folder listing and load order from empty output, with seeds 7 and 42. This does not show that deliveries arriving over several runs, in any order, end in the same release.

The injected release failure had stopped failing the same way in every retry, which failed that proof; it now fails on every view after the first.

`uv run python scripts/prove_idempotency.py` passes all proofs in about 85 s on a 10-core laptop.

At the user's request, the accepted delivery that each merchant loses in the proof is hard-coded, so a change to the delivered data may require updating it.

At the user's request, the proof that excluding an accepted delivery publishes a new release was removed from the script and the plan, because the takehome instructions do not ask for it. The failed release proof still removes an accepted delivery per merchant.

At the user's request, the proof that excluding a rejected delivery keeps the view contents was also removed from the script and the plan. The duplicate delivery proof stays.

At the user's request, the failure proof was simplified: a second run over unchanged deliveries throws an error in the release of `m-1002`, and no file under `released/` may change. It replaces the proof that failed a release halfway while every merchant had new inputs. The project no longer shows that a half-written release stays invisible, or that other merchants publish new releases while one fails.

At the user's request, the failure proof was replaced by two. One runs all merchants from empty output with the release of `m-1002` failing: it publishes nothing and the others publish. The other fails a new release of `m-1002` halfway and checks that `LATEST` and the published files are unchanged, which shows the half-written release is invisible again. The injection is in `run_pipeline_with_failing_release`, used by both.

At the user's request, the idempotency proof no longer compares the digests of `data/deliveries/` before and after its run, although the plan asks this of each verification script.

The half-written release proof now compares the published files of all merchants, which shows that a failure in one merchant's run leaves the existing releases of the others untouched.

At the user's request, a late delivery proof was added. Each merchant's delivery of sequence 2 is held back for a first run and added for a second one; it both updates earlier orders and is updated by later ones.

The late delivery proof was removed again at the user's request. The instructions ask for no such proof, and as every run rebuilds from the deliveries present, the shuffled order proof covers results in any order.

## 2026-12-05: test changes

At the user's request, removed the admission test that the deliveries are not modified (the input check, view and release tests still compare digests) and the seeded defects for a fractional line number, a movement of a missing order and a line of an order from another delivery. No test seeds a referential integrity defect any more. Added seeded duplicate order and duplicate order line defects.

At the user's request, overlapping tests were reduced: removed the view test of a failed input check (the seeded bad status covers it), kept two of the five altered views (revenue total and merchant isolation), and merged the two per-merchant view tests. The order count, quantity sold and stock reconciliation tests are no longer shown to catch an altered view.

At the user's request, the test files each make their own runs; only their duplicated code is shared, in `tests/helpers.py`.

## 2026-12-05: README draft

At the user's request, the agent drafted `README.md` for the user to revise, without the half-page limit. This replaces the plan's statement that the user writes the README and reflection. `uv run pytest` passed (47 tests) and `uv run python scripts/prove_idempotency.py` passed all proofs before writing it.

## 2026-12-05: typed load

At the user's request, the load creates typed columns (`DATE`, `TIMESTAMPTZ`, `INTEGER`, `DECIMAL(10, 2)`, otherwise `VARCHAR`) and passes the types to `read_csv`. This replaces the decision to load every column as text. The types were chosen from the delivered CSVs. The `parses_as` tests and the casts in the models and tests were removed. `PIPELINE_VERSION` is now `2`.

Accepted by the user: a value that does not convert fails the `load` step instead of a named check, and extra decimals or a fractional integer are rounded without an error. Nothing in the delivered data does either. Added this to the key decisions in `README.md`.

## 2026-12-05: counted order statuses

At the user's request, `daily_revenue`, `article_performance` and the view checks count orders whose latest status is `open`, `paid` or `shipped`, listed explicitly. This follows the instructions, which exclude only cancelled orders. `PIPELINE_VERSION` is now `3`.

Compared with `v2`, `v3` counts 38 more orders and 10,503.59 more net revenue over the three merchants; `stock_on_hand` is unchanged. Because of the rule change, the expected values for `m-1003` on 2026-10-01 in the plan and the view test changed from 6 orders, 1828.27 revenue and 1084.07 margin to 7, 2216.63 and 1280.43, checked against the delivered CSVs.

## 2026-12-05: triage command

At the user's request, added the `/triage-issue` command in `.claude/commands/triage-issue.md`. A fresh subagent investigates one issue, stops for the user's opinion on its hypotheses, then tests them, proposes a fix and stops for review. It changes no code and no data. The command has not been run yet.

The `m-1002-B007` evidence was only in the gitignored `temp/triage/`, so it was copied to `ai-journey/triage/m-1002-B007/`; `diff -r` showed the copies identical.

## 2026-12-05: rejected deliveries block the release

At the user's request, a merchant with a rejected delivery now fails at the release step and publishes nothing; the reason lists every rejected delivery. This replaces the earlier decision that a rejection does not block. Duplicates stay exempt, as a duplicate must change nothing. Warnings still do not block. Admission, load, checks and views run as before.

On the delivered data `m-1002` publishes nothing, and `scripts/run_pipeline.py` exits non-zero. It stays blocked as long as its rejected deliveries are in `data/deliveries/`. The idempotency proof and the tests expect this; the failure injection proofs moved from `m-1002` to `m-1001`. `PIPELINE_VERSION` was not raised, as the content of a publishable release does not change.

## 2026-12-05: merchants release in parallel

At the user's request, the `release` pool was removed, so that writes of different merchants run in parallel. `dagster_home/dagster.yaml` instead limits queued runs to one per merchant. This replaces the pool decisions above, including the stuck pool slot limitation. `run_pipeline.py` still runs the merchants one after another. Runs that bypass the queue (`run_pipeline.py`, `dg launch`, `execute_in_process`) are not limited. `PIPELINE_VERSION` was not raised, as releases do not change.

## 2026-12-05: the all-merchants command runs in parallel

At the user's request, `scripts/run_pipeline.py` runs one process per merchant instead of one merchant after another. This replaces the earlier sequential decision, including the note about `run_pipeline.py` above. The parent process parses the dbt project and opens the Dagster instance once before starting the workers. A run that raises, or whose process dies, is reported in the overview; a dead process also fails the runs still pending in the pool. Log lines of the merchants are interleaved.

A run from empty output with an empty `DAGSTER_HOME` took 15.2 s on a 10-core laptop (previously about 31 s). It published `m-1001` and `m-1003` and exited non-zero because `m-1002` is blocked. `uv run pytest` passed (47 tests) and definitions load. The idempotency proof was not rerun; it does not use this script.

## 2026-12-05: AI journey folder

At the user's request, the agent drafted `ai-journey/` (index, judgment, plan, prompts, setup, workflow, closed loop, catch and code reviews) for the user to revise. The user chose the invented-data-cases episode as the catch and will do the triage example. The rule on claims grounded in the data was added to `AGENTS.md`.

## 2026-12-05: clean-code quick wins

At the user's request, applied the quick wins of a clean-code review: renamed `generate_merchant_delivery_decicions` to `decide_merchant_deliveries` and `parse_dbt_project` to `ensure_dbt_manifest`; shared `ALERT_PREFIX`, `UNFINISHED_PREFIX`, `STEP`, `DUCKDB_FILE` and `MANIFEST_NAME`; fixed comments and added type hints; removed the unused `registry_modules` entry and the `F401` and `D400` ignores from `pyproject.toml`. The column descriptions of `resolved_order_lines` moved from the model header to `views.yml`. `PIPELINE_VERSION` was not raised, as releases do not change. At the user's request, `reproduce.py` and `redelivery.py` under `ai-journey/triage/m-1002-B007/work/` use the new name too.

`uv run pytest` passed (47 tests), definitions load and the five idempotency proofs passed.

## 2026-12-05: rejected deliveries fail the run at admission

At the user's request, so that a run fails at the step where the problem is found, `admission` has a blocking asset check, `no_rejected_deliveries`. It fails after every delivery has been examined, copied and logged, and no later step runs. This replaces the decision above that the earlier steps still run. Duplicates and missing sequences do not fail it.

The condition in `release` was removed. A failed admission still stores its output, so a run of the later steps without `admission` could publish a merchant with rejected deliveries. At the user's request, no safeguard is kept for this unlikely manual run; `docs/running.md` says to run all assets together.

A merchant with a rejection gets no load, input checks or views, so other problems in its accepted deliveries show only after the rejections are resolved. Tests of the later steps use a copy of the data without the two rejected deliveries of `m-1002`. `PIPELINE_VERSION` was not raised, as releases do not change.

`uv run pytest` passed (50 tests), definitions load and the five idempotency proofs passed. `scripts/run_pipeline.py` showed `m-1002` failed at `admission` and `m-1001` and `m-1003` unchanged.

## 2026-12-05: shared error handling

At the user's request, the repeated `try`/`except` blocks of the five steps were replaced by one context manager, `reporting_errors`, in `src/de_ecommerce_demo/errors.py`, which also holds the retry settings. Which file and database errors are retried, how often and with what delay is unchanged. Changed: `admission` reports the check `file_or_database_access` instead of `file_access`, without the file name in `offending_keys`; other DuckDB errors in the input checks now give the same formatted failure as elsewhere. `PIPELINE_VERSION` was not raised, as releases do not change.

At the user's request, `docs/agent_docs/` was moved to `ai-journey/agent_docs/` and the references to it were updated. Earlier entries and the triage report keep the old paths.

## 2026-12-05: AI journey consistency pass

The `/triage-issue` command has since been run on `m-1002-B007`; its hypotheses and report are in `ai-journey/triage/m-1002-B007/`. The user moved the plan to `ai-journey/plan/plan.md`; references were updated, and statements in the plan and the AI journey documents that no longer matched the work were corrected.

The two review reports linked from the AI journey documents are placeholders until the user adds them. The instruction files, agent docs and `.claude/` are to move into `ai-journey/setup/`; at the user's request only placeholders were created, and `ai-journey/README.md` notes how Claude Code would load them.

## 2026-12-05: fixes from the devil review

At the user's request, findings 9, 10, 12 and 13 of `ai-journey/reviews/20261205_2133-feat-pipeline-devil-review-2.md` were fixed. The release no longer removes the version folder if the `LATEST` swap fails; this replaces the earlier decision, and the next run still skips that version number. The proof no longer shuffles the folder listing, which had no effect, and compares the release files of the shuffled runs with the baseline. A test now checks that the triage example is kept. The three dbt joins named in finding 10 are scoped by `merchant_id`. `resolved_order_lines` has a uniqueness test. `PIPELINE_VERSION` was not raised, as releases do not change.

The user kept findings 1 (a rejected delivery blocks the release) and 2 (what is committed) as decisions, and set aside findings 3, 4, 5, 7 and 11.

`uv run pytest` passed (51 tests), definitions load and the five idempotency proofs passed.

## 2026-12-05: further verdicts on the devil review

At the user's request, findings 6 and 14 were applied. Removed: the price and cost check against article history, the stock movement unknown-SKU share check, the `unknown_article_lines` view test, and the `not_null` tests on the `merchant_id` and `delivery_id` that the load step fills. The unknown line is still reported by `order_lines_known_sku`, `lines_match_sale_movements`, the log warning and the exceptions file; `unknown_article_share` still fails above 1%. The plan was updated, including its claim that the release manifest never goes stale. Of the three joins scoped under finding 10, only the one in `exists_in_same_delivery` remains.

For finding 8, `ai-journey/triage/m-1002-B007/review.md` was written from the user's answers. The user asked to note there and in the README that a process to review rejections and clear blocks is needed, and that neither a mechanism nor a playbook exists yet.

## 2026-12-05: Claude Code folder moved into the AI journey

At the user's request, `.claude/` was moved to `ai-journey/setup/.claude/`, with the two user-level skill copies in its `skills/`. A session now needs `--add-dir` and `--settings` to load it, as described in `ai-journey/README.md`; without them the rule that denies edits under `data/deliveries/` does not apply. References to the renamed plan files and broken Markdown links were fixed. The 12:30 clean-code report was rebuilt from the session transcript, and links to the earlier adversarial review were replaced by the 21:33 one.

## 2026-12-05: first adversarial review restored

At the user's request, `ai-journey/reviews/20261205_1218-feat-pipeline-devil-review-1.md` was rebuilt by replaying the writes and edits of the reviewing agent's session log, and `ai-journey/closed-loop.md` now describes that review and the evening one in order.

## 2026-12-05: triage documents merged

At the user's request, `issue.md`, `hypotheses.md` and `review.md` of the `m-1002-B007` triage were merged into its `report.md`. The text is kept apart from headings, file cross-references and the results summary of the hypotheses file, which repeated the report's table. Earlier entries keep the old file names.

## 2026-12-05: old triage work set aside

At the user's request, the earlier triage work was moved to `temp/old-triage/` before a new triage run; the collected evidence in `ai-journey/triage/m-1002-B007/data/` was moved back.

## 2026-12-06: AGENTS.md moved, triage copies rebuildable

At the user's request, `AGENTS.md` was moved to `ai-journey/AGENTS.md` and the placeholders in `ai-journey/setup/` were removed. `ai-journey/triage/work/rebuild.py` rebuilds the triage's scratch copies and reruns its scripts; the copies and run databases are ignored by `ai-journey/triage/work/.gitignore`. Rebuilt from empty folders, the copies matched the originals and the six saved outputs were the same.

At the user's request, the user name in the home folder paths of the collected `run_51f62cc8.err` was replaced with `<user>`. Commit `30690b2` still holds the original.

At the user's request, the references in the AI journey documents were pointed at the new triage report, `ai-journey/triage/reports/main.md`, and the note about the earlier report was removed.

## 2026-12-06: run overview shows the version still served

At the user's request, finding M1 of `ai-journey/reviews/20261206_0118-feat-pipeline-devil-review-3.md` was fixed. When a run releases nothing, the overview of `scripts/run_pipeline.py` now shows `unchanged v<n>` from the merchant's `LATEST` instead of `none`.

## 2026-12-06: plan brought in line with the solution

At the user's request, finding M4 of `ai-journey/reviews/20261206_0118-feat-pipeline-devil-review-3.md` was fixed in `working_plan.md`. The "Done when" criteria now say which results need a copy of the data without the two rejected `m-1002` deliveries, and what a first release run publishes on the delivered data. The completeness row now says that a delivery skipped by `load` is not detected, and the shuffle proof covers load order only. No code changed.

## 2026-12-06: expected exit code documented

At the user's request, finding L3 of `ai-journey/reviews/20261206_0118-feat-pipeline-devil-review-3.md` was fixed. `docs/running.md` says that the all-merchants command is expected to exit 1 on the delivered data.

## 2026-12-06: triage report scripts removed

At the user's request, finding L4 of `ai-journey/reviews/20261206_0118-feat-pipeline-devil-review-3.md` was fixed. `build_report.py`, its input `report_template.md` and `combine_reports.py` were removed from `ai-journey/triage/work/`, as the triage report is already built.

## 2026-12-06: isolation check wording

At the user's request, finding L2 of `ai-journey/reviews/20261206_0118-feat-pipeline-devil-review-3.md` was fixed: the README now says what the view check on the merchant ID covers and what it does not. No code changed.

## 2026-12-06: unneeded tests removed

At the user's request, these tests were removed. `tests/test_views.py`: `test_cancelled_order_is_not_counted`, and the loop over the view rows and merchant IDs in `test_the_three_views_build_and_pass_every_check`; the reconciliation and `only_this_merchant` dbt tests cover them on every run. `tests/test_admission.py`: the tests of the digest mismatch and wrong merchant reasons, of the admitted late, unknown-article and changed-price deliveries, of the staging folders and of the kept triage example. `tests/test_release.py`: `test_manifest_holds_no_local_paths`. `tests/test_run_pipeline.py` was removed as a whole.
