# Clean Code review: whole project (detailed)

Scope: `src/`, `scripts/`, `tests/` and `dbt/` at commit `2dbc08a`. `README.md` and vendored skills are out of scope. No code was changed. The snippets are proposals and have not been run. Lint was not run. The tests were last run earlier on 2026-12-05: 47 passed.

## Summary

Each file reads well on its own: docstrings, naming and log messages are consistent. The costs are in how the files connect. Several contracts between modules are plain strings, admission is split across two modules, every step repeats the same error handling, and a few expressions do too much at once.

| Category | Items |
|---|---|
| 1. Code that needs several files to understand | 1.1 to 1.8 |
| 2. Convoluted one-liners | 2.1 to 2.11 |
| 3. Abstractions and duplication | 3.1 to 3.6 |
| 4. Optimizations and tricks | 4.1 to 4.6 |
| 5. General code findings | 5.1 to 5.11 |
| 6. Tests | 6.1 to 6.13 |

## Constraints for any refactor

- `release_id` hashes the rejected deliveries with their reason texts. Keep reason wording and order unchanged, or raise `PIPELINE_VERSION`.
- The release manifest records each accepted delivery's original manifest, including fields the Pydantic model does not declare, such as `created_at`.
- `decision.json` is `asdict(DeliveryDecision)`, so adding a field to that class changes the file.

---

## 1. Code that needs several files to understand

### 1.1 Admission is split between `utils.py` and the asset module
- **Rules:** G13, G17
- **Where:** `utils.py:27-75`, `utils.py:90-230`, `defs/admission.py:41-55`
- **Problem:** `decide_delivery_admission` takes `earlier_admitted`, but the loop that builds that map is in `admission.py`. The docstring at `utils.py:155` says "The map is built gradually in admission.py". To follow one admission decision, the reader moves between both files. `utils.py` also mixes generic helpers (`read_json`, `file_digest`) with domain rules.
- **Suggested fix:** Create an admission module outside `defs/` for the models, the checks, the decision and the loop `generate_merchant_delivery_decicions`. Keep `read_json`, `file_digest` and the manifest model (also used by load) in a shared module. Update the layout line in `AGENTS.md`.

### 1.2 An accepted delivery's manifest is read four times
- **Rules:** G5, G31
- **Where:** `utils.py:167`, `admission.py:53`, `admission.py:156`, `load.py:45`
- **Problem:** It is parsed for the decision, parsed again for the duplicate map, read as raw JSON from staging for the release record, and parsed again in load. The second read depends on the first having succeeded, which nothing states.
- **Suggested fix:** Have `decide_delivery_admission` return the decision together with the parsed manifest, and drop the read at `admission.py:53`. Do not add the manifest to `DeliveryDecision` (see constraints). Keep the raw read at `admission.py:156`, because the model would drop undeclared fields; add a comment saying so. The read in load is a separate step and can stay.

### 1.3 The run overview depends on strings set in other modules
- **Rules:** G22, G27
- **Where:** `scripts/run_pipeline.py:20,41,58-61,67,72-74`; set in `input_checks.py:88,97`, `release.py:84-89`, `release.py:171-177`
- **Problem:** `report_run` reads `metadata["step"]`, `"offending_keys"`, `"failing_rows"`, `"published"` and `"version"`, and `STEPS` repeats the asset and op names. Renaming any of them in `defs/` breaks the overview with no link between the two places. `STEP` is a constant in three modules, while `admission` and `load` write the literal.
- **Suggested fix:** One small module with the step names and metadata keys, imported by the steps and the script.

### 1.4 The alert prefix is written three times
- **Rules:** G5, G25
- **Where:** `admission.py:118`, `run_pipeline.py:21`, `tests/test_admission.py:71`
- **Problem:** `"[ALERT] "` decides what appears in the final alert block, yet it is three independent literals.
- **Suggested fix:** Define `ALERT_PREFIX` in the admission module and import it in the other two.

### 1.5 The delivery schema is listed in several places
- **Rules:** G5, G22
- **Where:** `load.py:15-20`, `dbt/tests/expected_columns_present.sql:1-25`, `utils.py:15-17`, `dbt/tests/completeness_against_manifests.sql:2-17`, `dbt/models/sources.yml`
- **Problem:** The same 22 columns appear in Python and in SQL, and the four file names in at least four places. A new column or file means finding each by search.
- **Suggested fix:** Pass `TABLE_COLUMNS` to dbt as a var and generate `required_columns` from it. The cheaper option is a comment in each place naming the others.

### 1.6 `views` imports check logic from a sibling asset module
- **Rules:** G13, G17
- **Where:** `defs/views.py:11,98-109`, `defs/input_checks.py:51-56,77-108`
- **Problem:** `evaluate_test` lives in `input_checks.py` but serves both steps. Its `step` parameter exists only for the second caller, and a reader of `views.py` has to open another asset to learn what a check result contains.
- **Suggested fix:** Move `read_offending_rows` and `evaluate_test` into a shared checks module outside `defs/`.

### 1.7 Which dbt test runs in which step is decided in four places
- **Rules:** G16, G31
- **Where:** `input_checks.py:27-35`, `input_checks.py:63-64`, `views.py:125-130`, `config(meta=...)` in `dbt/tests/views/*.sql`
- **Problem:** A parent filter on the dbt manifest, `--indirect-selection cautious`, `select="resource_type:model"` and `meta.dagster.ref` together split the tests. Each has at most a short local comment, and the `ref` meta has none.
- **Suggested fix:** Write the rule once, as a comment above `load_input_tests`: tests that read only sources are input checks, everything else runs in `views`. Point to it from the other places, and say what `ref` does (attaches a singular test to one model's asset).

### 1.8 The unknown-article warning is logged twice
- **Rules:** G5
- **Where:** `views.py:43-47`, `dbt/tests/views/unknown_article_lines.sql`
- **Problem:** The dbt test logs `check=unknown_article_lines warn` with the offending rows, and the CSV export logs the same check name with count, share and file path. A reader of the log cannot tell why there are two.
- **Suggested fix:** Keep both, rename the export's message to something like `exported=unknown_article_lines`, and comment that it adds share and path. Update `tests/test_views.py:138`, which asserts the current text.

---

## 2. Convoluted one-liners and dense expressions

### 2.1 A comprehension with hidden side effects
- **Rules:** G16, N7
- **Where:** `views.py:98-109`
- **Problem:** It rebuilds `events` with a conditional expression whose first branch calls `evaluate_test`, which queries DuckDB and writes logs. It looks like a pure transformation. This is the hardest expression in the project.
- **Suggested fix:**
  ```python
  checked_events = []
  for event in events:
      if isinstance(event, dg.AssetCheckResult):
          key = dg.AssetCheckKey(event.asset_key, event.check_name)
          event = evaluate_test(context, STEP, key, database, results_by_name[event.check_name])
      checked_events.append(event)
  ```

### 2.2 Row counts of the views
- **Rules:** G16
- **Where:** `views.py:111-116`
- **Problem:** A filtered, sorted dict comprehension with a query and `fetchall()[0][0]` inside.
- **Suggested fix:** Build `built = sorted(...)` for the successful models first, then count with `fetchone()[0]`, as `load.py:95` does.

### 2.3 Three comprehensions added together
- **Rules:** G16
- **Where:** `utils.py:132-142`
- **Problem:** Three kinds of mismatch are joined with `+` inside one parenthesised return.
- **Suggested fix:** Start `reasons` with the first comprehension and `reasons.extend(...)` the other two, in the same order.

### 2.4 Missing sequence numbers
- **Rules:** G16, G19
- **Where:** `utils.py:230`
- **Problem:** `sorted(set(range(1, max(admitted, default=0) + 1)) - admitted)` has four nested operations.
- **Suggested fix:**
  ```python
  highest = max(admitted, default=0)
  expected = set(range(1, highest + 1))
  return sorted(expected - admitted)
  ```

### 2.5 The release identity
- **Rules:** G19
- **Where:** `release.py:42-49`
- **Problem:** A two-level generator inside `sorted` inside a dict literal builds the input of `release_id`, the value that decides whether to publish.
- **Suggested fix:** Assign `accepted_files = sorted(...)` before the dict, with a comment that delivery ids are left out on purpose.

### 2.6 The load insert statement
- **Rules:** G16
- **Where:** `load.py:53-79`
- **Problem:** `selected` carries its own leading comma and is spliced into three f-strings with mixed quoting. The CSV options are written twice, under different names (`delimiter`/`delim`, `quotechar`/`quote`).
- **Suggested fix:** Join the present columns into a list, write the statement as one triple-quoted f-string, and comment that the two sets of CSV options must match.

### 2.7 Dense expressions in the run script
- **Rules:** G16, G19
- **Where:** `run_pipeline.py:77,103,106,117-119,140`
- **Problem:** `list(dict.fromkeys(...))` removes duplicates without saying why they occur. Row building, column padding and the alert banner are each packed into one expression.
- **Suggested fix:** Comment the deduplication. Extract `format_row(row, widths)` or use named intermediates, and name the banner line.

### 2.8 Dense expressions in the proof
- **Rules:** G16
- **Where:** `prove_idempotency.py:70,134-138,235-240`
- **Problem:** A boolean chain with metadata indexing; `path.relative_to(folder)` computed twice inside a filtered comprehension; a conditional expression as the function argument of `pool.submit`.
- **Suggested fix:** Name each value: `published`, `relative = path.relative_to(folder)`, `run = ... if ... else ...`.

### 2.9 Inputs of the parse cache
- **Rules:** G16
- **Where:** `project.py:39`
- **Problem:** A list literal splices `folders` and also iterates over it in a nested comprehension.
- **Suggested fix:** Build `nested_files` on its own line first. Not needed if 4.1 removes the cache.

### 2.10 The revenue reconciliation test
- **Rules:** G16
- **Where:** `dbt/tests/views/revenue_and_margin_match_deliveries.sql:43-66`
- **Problem:** The recomputed totals are cross joined with a `values` list of view names so that one `full join` can check two views.
- **Suggested fix:** Two comparisons joined with `union all`, each a `full join` between one view's totals and `recomputed` on `merchant_id`. Each must keep its own full join, so that an empty view is still reported.

### 2.11 Dense expressions in tests
- **Rules:** G16
- **Where:** `tests/test_admission.py:132-137`, `tests/test_input_checks.py:77,148-150`
- **Problem:** A nested comprehension matches alerts to deliveries by substring; columns are dropped with an `enumerate` filter; a test id is found by a one-element unpacking comprehension.
- **Suggested fix:** Parse `(merchant, delivery)` from each alert and compare lists; see 6.4 for the column; extract `test_id(name)`.

---

## 3. Abstractions and duplication

### 3.1 Two file checks that are one comparison each
- **Rules:** G12
- **Where:** `utils.py:90-97`, used at `utils.py:192,197`
- **Problem:** Each has one caller, which then recomputes the same value to build the message.
- **Suggested fix:** Inline both: compute `rows` and `digest` once, compare, and use the same variable in the unchanged message text.

### 3.2 The merchant check
- **Rules:** G12
- **Where:** `utils.py:111-113`, used at `utils.py:175`
- **Problem:** A function for `manifest.merchant_id == delivery_dir.parent.name`.
- **Suggested fix:** Inline it; the comment above the call already explains it.

### 3.3 Small readers in `release.py`
- **Rules:** G12
- **Where:** `release.py:53-67`
- **Problem:** `read_latest_version`, `read_release_id` and `list_version_numbers` have one caller each.
- **Suggested fix:** Replace the first two with one `read_published(merchant_dir)` returning version and release id, or `None`. Move the third into `move_to_next_version`. Keep `move_to_next_version` and `point_latest_at`, which name the two atomic steps.

### 3.4 Single-use helpers in the proof
- **Rules:** G12
- **Where:** `prove_idempotency.py:141-144,161-163`
- **Problem:** `latest_dir` has one caller; `remove_delivery` is one `rmtree` with two.
- **Suggested fix:** Inline both.

### 3.5 Single-use helpers in the release tests
- **Rules:** G12
- **Where:** `tests/test_release.py:24,32-35,53-56`
- **Problem:** `release_metadata` and `remove_last_delivery` serve one test each. `LAST_DELIVERY_NUMBER = -1` is a list index with a misleading name.
- **Suggested fix:** Inline all three; use `deliveries[-1]`.

### 3.6 The retry-or-fail block is copied in all five steps
- **Rules:** G5
- **Where:** `admission.py:180-195`, `load.py:116-133`, `input_checks.py:130-140`, `views.py:134-151`, `release.py:192-212`
- **Problem:** The same log, retry and `dg.Failure` sequence appears five times, and `MAX_RETRIES` and `SECONDS_BETWEEN_RETRIES` are defined five times. This is the opposite of 3.1 to 3.5: an abstraction is missing.
- **Suggested fix:** A shared module with the two constants and one function, roughly `retry_or_fail(context, step, error, **metadata)`, that always raises. Each step keeps its own `except` clauses, because the caught exceptions and the check names differ. `AGENTS.md` discourages new abstractions only in a first implementation.

Not recommended for inlining: `admit_merchant`, `load_merchant`, `check_merchant_inputs`, `build_views` and `publish_merchant` have one production caller each, but they separate the work from the retry handling, and the proof patches `load_merchant` and `export_view`.

---

## 4. Optimizations and tricks

### 4.1 Hand-written cache for `dbt parse`
- **Rules:** G12, G16
- **Where:** `project.py:32-43`; called at `input_checks.py:29`, `views.py:83,122`, `tests/test_views.py:32`
- **Assessment:** The reason is recorded: every process loads the definitions and a parse takes seconds. The cost is a staleness rule based on file times that readers must trust.
- **Suggested fix:** First measure a run that always parses, and check with the `dagster-expert` skill whether `dagster-dbt`'s project preparation covers command-line runs. Whatever the outcome, read the manifest nodes once at module level in `views.py`.

### 4.2 Six workers, three used
- **Rules:** G25, G9
- **Where:** `prove_idempotency.py:39,299`
- **Assessment:** At most one run per merchant is submitted before the results are awaited, so no more than three workers are ever busy. `docs/progress.md` still says up to six.
- **Suggested fix:** `max_workers=len(MERCHANTS)` and remove `WORKERS`.

### 4.3 The process pool in the proof
- **Rules:** G12
- **Where:** `prove_idempotency.py:109-112,286-290,299`
- **Assessment:** Parallelism brings `run_all`, futures, a `pool` parameter on every proof and `os.dup2` redirection. The script now does 17 pipeline runs.
- **Suggested fix:** Run them in sequence if about 3 minutes instead of under 2 is acceptable (my estimate, not measured). Output still needs redirecting. Update `docs/running.md`.

### 4.4 `batch_tests: true`
- **Rules:** C4
- **Where:** `dbt/dbt_project.yml:27`, added in `6f7f565`
- **Assessment:** It has no comment, and I found no reason in `docs/plan.md` or `docs/progress.md`.
- **Suggested fix:** Remove it and compare the test results and run time. If it stays, comment the reason.

### 4.5 Patching `Path.iterdir` and `load_merchant`
- **Rules:** G4, G16
- **Where:** `prove_idempotency.py:73-91`
- **Assessment:** This is how the proof shuffles discovery and load order, so keep it. Patching `Path.iterdir` affects every caller in that process, and `load_shuffled` depends on the asset looking up `load_merchant` at call time.
- **Suggested fix:** Add a comment stating both.

### 4.6 All merchants in one process
- **Where:** `scripts/run_pipeline.py:129-135`
- **Assessment:** Justified. The plan requires a full run well under a minute and records 28 s this way against 72 s with one `dg launch` per merchant.
- **Suggested fix:** None.

---

## 5. General code findings

| # | Rule | Where | Problem | Suggested fix |
|---|------|-------|---------|---------------|
| 5.1 | G9 | `tests/test_admission.py:24` | `TRIAGE_DIR` is unused, and so is the `PROJECT_ROOT` import it needs. | Delete both. |
| 5.2 | N1 | `admission.py:41`, `utils.py:121` | Typos: `generate_merchant_delivery_decicions`, "mssing". | `generate_merchant_delivery_decisions`, "missing". |
| 5.3 | N5 | `run_pipeline.py:103,108`, `input_checks.py:145`, `admission.py:130-132,156-168` | Single-letter `r` and `d`. | `report`, `result`, `decision`. |
| 5.4 | G30, G34 | `views.py:51-118` | `build_views` runs dbt, collects failures, exports a CSV, rewrites events and counts rows. | Extract running dbt (returns events and results) and the event rewrite from 2.1. |
| 5.5 | G30 | `utils.py:145-224` | The decision mixes manifest, file and duplicate checks, three levels deep. | Extract `check_files(...)` and `find_duplicate(...)`. |
| 5.6 | F1 | `input_checks.py:77-83` | `evaluate_test` takes five arguments. | Build the check key inside it from `result` and an asset key, or bundle `step` and `database`. |
| 5.7 | G22 | `release.py:73` | `export_view` derives `merchant_id` from `folder.parent.name`. | Pass `merchant_id` in. |
| 5.8 | P2 | `input_checks.py:90-106,145`, `views.py:88` | dbt statuses are repeated literals; `("pass", "warn", "fail")` appears twice. | Name the status sets once. |
| 5.9 | P3 | `input_checks.py:128`, `views.py:51,132`, `prove_idempotency.py:82,87,100` | Missing or bare type hints. | Add return and parameter types. |
| 5.10 | C3 | `utils.py:150-159`, `admission.py:61-66,83-88`, headers in `dbt/models/*.sql` | Parameter blocks that repeat the signature; model headers that restate the select list. | Keep what adds meaning, such as grain and rules. |
| 5.11 | G9, G24 | `revenue_and_margin_...sql:18`, `quantity_sold_...sql:18`; `utils.py:15-17,67-69,116-118` | An unused `order_date` column; wrapping that looks like an 88-column limit although the project sets 120. | Drop the column; run the format hook. |

The `arg_max` resolution repeated in three dbt tests is a recorded and approved decision, so it is not raised.

---

## 6. Tests

| # | Rule | Where | Problem | Suggested fix |
|---|------|-------|---------|---------------|
| 6.1 | G5 | `test_run_pipeline.py:31`, `test_input_checks.py:68-70` | Seeding a bad status is written twice, and `FIRST_DELIVERY` is defined in both files. | Move both to `helpers.py`. |
| 6.2 | G5 | `test_views.py:29` | `VIEW_NAMES` restates `VIEWS` from `release.py`. | Import `VIEWS`. |
| 6.3 | G5 | `test_views.py:100,109` | The order id `m-1002-O00061` is repeated. | Name it `CANCELLED_ORDER`. |
| 6.4 | G25 | `test_input_checks.py:77` | `i != 3` means the `customer_ref` column. | Find the index from the header line. |
| 6.5 | N5 | `test_views.py:138`, `test_release.py:97`, `test_input_checks.py:77` | `m`, `r`, `i`. | `message`, `rejection`, `index`. |
| 6.6 | G3 | `helpers.py:63`, `test_views.py:218` | A replacement does nothing if the text is absent, and the test fails later for an unclear reason. | Assert the text is present, as `test_views.py:201` does. |
| 6.7 | C3 | for example `test_views.py:136`, `test_input_checks.py:34` | Docstrings repeat the function name. | Keep only those that add information. |
| 6.8 | G16 | `test_views.py:72,85,137,158,170`, `test_release.py:71,120` | `pipeline[1][merchant_id][0]` and `first_releases[0]`. | Return a named result type, as `Outcome` does in `test_admission.py`. |
| 6.9 | N7, G30 | `helpers.py:40-45` | `run_every_merchant` also asserts that deliveries are unchanged. | Say so in the name, or assert in a test. |
| 6.10 | G5 | `test_admission.py:59-66`, `test_input_checks.py:132-138` | Both repeat the setup of `run_assets`. | Reuse it and assert `result.success`. |
| 6.11 | G5 | `helpers.py:15-23`, `prove_idempotency.py:120-138` | Delivery copying and folder digests exist twice. | Optional. Keeping the proof independent of the tests is reasonable. |
| 6.12 | G11, P3 | `test_views.py:42,63,69`, `test_input_checks.py:30`, `test_release.py:27` | `run_pipeline` takes two forms; some fixtures are untyped. | Pick one form; types follow from 6.8. |
| 6.13 | G31 | `test_views.py:156-162` | A rerun writes into the module-scoped data root that other tests read. | Run it on a copy. |

T9: the suite takes about 3.4 minutes, mostly in four shared setups. These are integration tests and separate runs per file are a recorded decision, so no change is proposed.

---

## Suggested order

| Step | Items | Effort and risk |
|---|---|---|
| 1 | 2.1 to 2.5, 3.1, 3.2, 3.4, 3.5, 4.2, 5.1 to 5.3, 5.11, 6.1 to 6.6 | Small, mechanical |
| 2 | 1.1, 1.2, 5.5 | Medium; check `release_id` and `decision.json` |
| 3 | 3.6, 1.6, 5.4, 5.6 | Medium; touches every step |
| 4 | 1.3, 1.4, 1.5, 1.7, 1.8 | Medium; mostly contracts and comments |
| 5 | 4.1, 4.3, 4.4 | Measure first, then decide |

## Not covered: worth a `/devil-review` look

Bugs, security and performance were not reviewed. Seen in passing:

1. `project.py:38-40` watches only `models/`, `tests/` and `dbt_project.yml`, so a change to installed packages or `profiles.yml` would not trigger a new parse.
2. `views.py:93` indexes `results_by_name["resolved_order_lines"]` directly and would raise `KeyError` if the run results lacked that node.
