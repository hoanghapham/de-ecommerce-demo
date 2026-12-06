# Plan: Ecommerce pipeline

## Goal
Implement a daily pipeline to process data in `data/deliveries/`, and version-release the cleaned data into `data/released`. Faulty and rejected batches should be in `data/rejected/`.

Key requirements:
- Locally run: The pipeline can run locally on a regular laptop with just one command
- Idempotency: Repeated pipeline runs with the same parameters (same tenant, same delivery batch) should produce the same result.
- Tenant isolation: The pipeline is partitioned by tenant (merchant) so that the run of one tenant does not affect another tenant's run


## Out of scope

Do not implement the following features:

- Cloud deployment or object storage. The local filesystem is the storage.
- Serving API or dashboard. The release files are the product.
- Exhaustive test coverage beyond what the user planned (only idempotency proof and some basic quality checks are necessary)
- Exhaustive performance optimization (Resource config, async...)
- The README and the reflection: the user owns these. Agents draft or edit them only when the user asks

## Context
Relevant files, existing code to reuse, source of truth if documents conflict.

This is a Dagster repo for a demo e-commerce pipeline. The full pipeline can be run run locally with no access to cloud services, but can be easily extended into a cloud setup.

### Source data

The [`data/`](../../data) folder holds three merchants and ten nights of deliveries each.

- `merchants.json`: the three merchants. In this project, "merchants" and "tenants" are used interchangeably.
- `deliveries/<merchant_id>/<delivery_id>/`: one folder per delivery, named by its upload time. Each holds a `manifest.json` (merchant, batch id, sequence, and the `sha256` and row count of every file) and four CSV files:

| File | Content | Shape |
| --- | --- | --- |
| `orders.csv` | New orders of the day, plus earlier orders whose status changed | Same `order_id` can appear in several deliveries; the newest `updated_at` is the current state |
| `order_lines.csv` | The lines of every order in `orders.csv` | Resent in full whenever the order is resent |
| `articles.csv` | Full snapshot of the merchant's articles | Prices can change between deliveries |
| `stock_movements.csv` | Append-only stock movements of the day | Sales, cancellations, goods receipts |

Diagram representing the tables and their relationships: docs/ecommerce.dbml



### Potential issues with the source data

The pipeline must expect these issues and resolve them, or fail loudly where necessary.

- Duplicate delivery: a batch can be re-delivered with byte-identical data
- Late arrival data: A data batch generated two days ago may arrive today, after yesterday's data arrived
- File - digest mismatch
- Faulty deliveries:
    - A manifest can claims a different merchant than its folder
    - An order line that references an unknown article


## Autonomy policies

The agent must abide to autonomy policies described here: `ai-journey/agent_docs/policies.md`

## Implementation guideline

- Use `dagster-expert` skill to write pipeline with Dagster's best practices
- Use the clean code skills bundle to ensure code and  comments are human-readable
- Use the dbt skills (`using-dbt-for-analytics-engineering`, `running-dbt-commands`) for dbt work. The `dbt_utils` package is approved for dbt tests
- Use the dbt CLI. Do not set up or use the dbt MCP server
- The load step creates schemas and tables in DuckDB directly; this is an exception to the dbt skills' rule against DDL outside dbt
- The `working-with-dbt-mesh` skill that the dbt skills refer to is not installed; skip it
- DO NOT prematurely refactor or create abstractions in the first attempt. Classes and functions should be self-explanatory without requiring the user to jump to another place for context.


## Tech stack

Use only the mentioned tech to implement this pipeline

- Core Python for utils, tests
- For orchestrating the pipeline: Dagster, with `dagster-dbt` to run dbt
- Local database: DuckDB
- Transformation: DuckDB's friendly SQL
- Quality checks: dbt with `dbt-duckdb` and the `dbt_utils` package, run against the data loaded into DuckDB
- Output file format: Parquet


## Decisions

### Order lines with an unknown article

- Ingest the line. It counts in `daily_revenue` and `article_performance`, because the user may want complete revenue and margin.
- `article_performance` keeps the SKU and flags it with `is_known_article = false`. Joins to articles must not drop the line.
- The check on `order_lines.sku > articles.sku` warns on any unknown line, and errors when unknown lines exceed **1%** of a merchant's order lines. This is measured per merchant, on the resolved order lines of all accepted deliveries (not per delivery).
- An error blocks that merchant's new release; its `LATEST` stays unchanged and other merchants are unaffected.

### Release identity

- Each run derives `release_id` from the accepted set: a hash of the sorted (`batch_id`, file `sha256`) pairs plus a pipeline code version. It also covers the rejected deliveries (id and reasons, duplicates excluded) and the missing sequences, so that a change in either gives a new release. It does not cover everything the release manifest records, such as the `delivery_id`, sequence and creation time of the accepted deliveries, so these can go stale.
- `release_id` is metadata in `release_manifest.json` and in Dagster. Release folders keep sequential version numbers.

### No incremental processing

- Incremental processing is not implemented. A run rebuilds a merchant's views from all of its accepted deliveries, and publishes nothing when `release_id` is unchanged.

### Quality check tooling

- Use dbt with `dbt-duckdb`, run from Dagster through `dagster-dbt`, because dbt's pre-built test templates make data checks easier to add.


## Phases

Implement the phases in order. STOP after done implementing each phase and ask the user for review. Only continue to the next phase when the user says so.

### General instructions (apply to all phases)

- Across all phases, remember to partition data by merchant ID
- Across all phases, log through Dagster's `context.log`. Each entry names the merchant, the step and, where relevant, the delivery, check and offending keys. Log admit and reject decisions with reasons (including duplicates), row counts per step (except admission, which logs delivery counts), every check result, and the release published or skipped. A failure must be logged with its reason before it is raised.
- Never write into `data/deliveries/`. The input check, view and release tests compare the digests of its files before and after the run
- DuckDB working files go in `data/work/<merchant_id>/<run_id>/`, never inside a delivery or release folder. Each run cleans only its own folder, at the start and after success, and never another run's; keep it after a failure for triage
- Partition every asset by merchant, one asset per step (admission, load, views, release). Input checks and view checks are Dagster asset checks, following the `dagster-dbt` paradigm; an `error` failure must stop the downstream assets
- Add a retry policy for transient errors such as file I/O or a locked database. Do not retry failed quality checks or rejected deliveries
- Record the failure reason as Dagster metadata and in the log, with merchant, step, check and offending keys


### Admission

Check deliveries if they can be admitted

- [x] Implement the helper functions in `src/de_ecommerce_demo/utils.py`. Modify the function docs and comments as necessary
- [x] The admission outcome is only `True` (admit) or `False` (reject). Run these checks per delivery and collect every failure reason in the decision, without raising on the first one:
    1. `manifest.json` check: it exists, parses as JSON, and has `merchant_id`, `batch_id`, `sequence` and `files` (each with `name`, `rows` and `sha256`). If it fails, reject and skip the checks below
    2. Merchant: the manifest's `merchant_id` matches the delivery's merchant folder
    3. Manifest against files: the manifest lists `orders.csv`, `order_lines.csv`, `articles.csv` and `stock_movements.csv`; every listed file exists; no unlisted file is present (ignore `manifest.json` and hidden files)
    4. Each listed file that exists: it parses as CSV, its row count matches `rows`, and its digest matches `sha256`
- [x] Duplicates, per merchant, after the checks above: among passing deliveries with the same `batch_id` and identical file digests, the earliest `delivery_id` is admitted. The others are rejected with a duplicate reason
- Dagster:
    - [x] Write code wrapping the checks. For each merchant, output the delivery_ids that pass the checks. Log the rejected deliveries with reasons
    - [x] Write accepted deliveries to `data/staging` using the same child path. Rebuild the merchant's staging folder on every run, and pass the accepted list to the load step so a stale copy is never read
    - [x] Write the rejected delivery to `data/rejected`, add a new json file dumping the DeliveryDecision object's data. Place it by the folder's merchant, never the manifest's claim, and overwrite on rerun
    - [x] Raise an alert for every rejected delivery except duplicates: log it with `context.log.error`, naming the merchant, delivery, `batch_id`, every failure reason and the path of its record in `data/rejected`. A rejection other than a duplicate fails the blocking asset check `no_rejected_deliveries` on `admission`, after every delivery has been examined: nothing downstream runs, and the check reports every rejection with its reasons. Duplicates are logged as warnings. Sending alerts to Slack or another external service is not implemented
- [x] Per merchant, log a warning for sequence gaps: numbers missing between 1 and the highest admitted `sequence`. Expected on the current data: sequence 7 of `m-1002`
- [x] Keep `m-1002/d-20261007T234200Z` as the triage example for the agentic bonus: copy the delivery files, its decision JSON and the log lines of the run that rejected it into `ai-journey/triage/m-1002-B007/`. Copy from a real run, do not write the log by hand. Later runs must not overwrite this folder, and `data/deliveries/` stays unchanged

Done when: Implementation for Admission is done when running it over the 32 deliveries gives these results: 29 admitted and 3 rejected, one of them as a duplicate. These criteria should be encoded in a script to be run after you implement the code. The two non-duplicate rejections each raise an alert, and the triage example folder exists.

| Case | Delivery | Expected outcome |
| --- | --- | --- |
| `orders.csv` digest mismatch | `m-1002/d-20261007T234200Z` | Rejected |
| Manifest claims `m-1003` (`batch_id` `m-1002-B011`) inside the `m-1002` folder | `m-1002/d-20261010T024200Z` | Rejected |
| Re-delivery of `m-1001-B005`: CSVs identical, `manifest.json` differs in `created_at` | `m-1001/d-20261006T013100Z` | Rejected as a duplicate, no effect downstream |
| Late batch: sequence 4 uploaded after sequence 5 | `m-1003/d-20261007T005300Z` | Accepted, ordered by `sequence` |
| Unknown article `SKU-9999`: one line of order `m-1003-O00064`, no stock movement for that SKU | `m-1003/d-20261008T234200Z` | Delivery accepted, line ingested, referential check warns (see Decisions) |
| Line price 113.05 differs from article snapshot 101.75 (`m-1002-O00061`) | `m-1002/d-20261006T235300Z` | Accepted, valid data |
| Negative summed stock on 7 merchant/SKU pairs (no opening balance) | all merchants | Accepted, must not fail a check |
| Same SKUs used by all three merchants | all | Every key and join stays within one merchant |


### Quality check: accepted inputs

Runs after admission and before transformation, per merchant. Write the checks as dbt tests against the data loaded into DuckDB. An `error` blocks that merchant's transformation and release; a `warn` is logged and the run continues. Every failure reports the merchant, the check and the offending keys.

- [x] Set up the dbt project and run its tests from Dagster through `dagster-dbt`; a failing `error` test must block the later steps
- [x] Load the accepted files to a staging schema in duckdb, one schema - one tenant, with typed columns (a value that does not convert fails the load). Each file is appended to a corresponding table, with  `merchant_id`, `delivery_id`, `delivered_at` (parse the timestamp in the delivery dir), and the manifest's `sequence`
- [x] Load each admitted delivery's expected row counts from its manifest (`delivery_id`, file name, `rows`) into the same schema, for the completeness check
- [x] Declare the loaded tables as dbt sources
- [x] Pass the merchant's schema, DuckDB path and dbt target path to dbt per partition. Each run uses its own target path
- [x] Implement the tests below. (Referential checks are scoped within one delivery)

| Check | Rule | Severity |
| --- | --- | --- |
| Completeness against manifests | For every delivery and file that `load` processed, the loaded row count equals the manifest's `rows`, and no other rows are loaded. The loaded `delivery_id`s are not compared with the admitted list, so a delivery that `load` skipped is not detected | error |
| Duplicates within a delivery | Unique `order_id` in orders, (`order_id`, `line_no`) in lines, `sku` in articles, `movement_id` in movements | error |
| Duplicates across deliveries | `movement_id` is unique across accepted deliveries (movements are append-only). Repeated orders, lines and articles are expected here | error |
| `order_lines.order_id > orders.order_id` | Every line has its order in the same delivery | error |
| `order_lines.sku > articles.sku` | The article is in the same delivery's snapshot. The 1% error threshold is applied in the views quality check, on resolved lines | warn |
| `stock_movements.sku > articles.sku` | The article is in the same delivery's snapshot | warn |
| `stock_movements.order_id > orders.order_id` | When filled, the order is in the same delivery | error |
| Schema | Expected columns present | error |
| Not null | ID fields from the CSV files: `order_id`, `line_no`, `sku`, `movement_id`. `stock_movements.order_id` may be null | error |
| Accepted values | `status`: `open`, `paid`, `shipped`, `cancelled`. `reason`: `sale`, `cancellation`, `goods_receipt` | error |

Expected on the current data: no errors, and one warning for the unknown article `SKU-9999` in `m-1003`.

Done when: the tests give that result for all three merchants on a copy of the data without the two rejected `m-1002` deliveries (on the delivered data `m-1002` stops at admission), and a seeded defect in a temporary data root fails with the merchant, check and offending keys, and blocks only that merchant.


### Transformation

- [x] Implement the queries as dbt models in `dbt/models`
- [x] Resolve the loaded order rows once in the `resolved_order_lines` model, which the order views read. Resolution rules:
    - Latest order: one row per `order_id`, the version with the newest `updated_at`, then the highest `sequence`
    - Order lines: all lines from the delivery that won the order
    - Stock movements: one row per `movement_id` over all accepted deliveries (probably no need CTE, this uniqueness is ensured in the quality check)
    - Unknown article: `is_known_article` is false when the article is missing from the snapshot of the line's own delivery
- [x] explicit `ORDER BY [key]` in the views
- Dagster: for each tenant partition
    - [x] Execute the queries, write to duckdb tables with corresponding names
- [x] Write unknown-article lines to `data/exceptions/<merchant_id>/unknown_article_lines.csv` for manual review
    - Columns: `delivery_id`, `order_id`, `line_no`, `sku`, `qty`, `unit_price_net`, `unit_cost_net`, order `status`, `order_date`
    - Write it before the views quality check can block the run; replace it atomically on each run, with sorted rows and no run timestamps
    - Log a warning with the merchant, the line count, the share of lines and the file path

Done when: the three views build for all three merchants on a copy of the data without the two rejected `m-1002` deliveries (on the delivered data `m-1002` stops at admission); `m-1002-O00061` (cancelled) contributes no revenue; `m-1003` `article_performance` shows `SKU-9999` with quantity 1, net revenue 10.00, net margin 5.00 and `is_known_article = false`; the exceptions file lists that one line; the resent order `m-1003-O00007` (`paid`, then `shipped`, net revenue 538.90) is counted once, so `m-1003` `daily_revenue` for 2026-10-01 shows 7 orders, net revenue 2216.63 and net margin 1280.43. Check these expected values in the phase's verification script on that copy, not in the pipeline's quality checks. If a result differs, report it; do not change the expected value to match


### Quality check: views

Runs after transformation and before release, per merchant, as dbt tests. Any `error` stops the release, and `LATEST` stays unchanged. Money is compared as exact decimals. "Counted orders" are resolved orders with latest status `open`, `paid` or `shipped`. Negative stock and negative margin are not failures.

- [x] Implement the tests below
- [x] Keep the reconciliation tests independent of the views: compute the expected figures from the loaded source tables, never from a view's SQL or intermediate results, and resolve the latest order a different way (for example `arg_max` where the views use a window function). The duplicated logic is intentional

| Check | Rule | Severity |
| --- | --- | --- |
| Unknown article share | Resolved order lines with `is_known_article = false`, as a share of all resolved order lines of the merchant. Expected: below the limit; the unknown line of `m-1003` is warned about by the input check and in the log | error above 1% |
| Lines against sale movements | Per order and SKU, resolved line `qty` equals the quantity of `sale` movements. Expected: one warning, for `SKU-9999` | warn |
| Sum of views matches accepted deliveries | Net revenue and net margin of `daily_revenue`, of `article_performance`, and recomputed from the resolved lines of counted orders are equal | error |
| Order count | Sum of orders in `daily_revenue` equals the number of counted orders, and matches per `order_date` | error |
| Quantity sold | Sum of quantity in `article_performance` equals the line `qty` of counted orders, per SKU | error |
| Stock position | `stock_on_hand` per SKU equals the sum of `qty_delta` over distinct accepted movements, with no SKU missing or extra | error |
| View keys | One row per `order_date` in `daily_revenue`, and per `sku` in `article_performance` and `stock_on_hand`; keys and measures are not null | error |
| Merchant isolation | Views contain only rows built from the partition's merchant | error |

Done when: every `error` test passes for all three merchants on a copy of the data without the two rejected `m-1002` deliveries (on the delivered data `m-1002` stops at admission), the only view warning is for `SKU-9999` (lines against sale movements), and a deliberately altered view total fails the run.



### Atomic, versioned release

Publish steps, per merchant, only after both quality checks pass:
- [x] Derive `release_id` after admission: a hash of the sorted (`batch_id`, file `sha256`) pairs of the accepted deliveries, the rejected deliveries (id and reasons, duplicates excluded), the missing sequences and a pipeline code version. Rejection reasons contain no absolute paths or timestamps
- [x] If the version in `LATEST` has the same `release_id`, publish nothing. A change in inputs or code version gives a new release
- [x] Write the three Parquet files and a `release_manifest.json` (`release_id`, `pipeline_version`, `files` with the `name`, `rows` and `sha256` of each Parquet file, `accepted_deliveries` as their id and original manifest, `rejected_deliveries` (id and reasons, duplicates excluded), `missing_sequences`) into `data/released/<merchant_id>/.tmp-<run_id>/`
- [x] Make the output deterministic: explicit `ORDER BY` in every export, decimals for money, no run ids or timestamps in the view files or the manifest
- [x] Verify the written Parquet files against the checked views (row counts and totals) before publishing
- [x] Rename the temporary folder to the next version number (highest existing version folder + 1, not `LATEST` + 1) with `os.replace` (same filesystem). The version folder must not already exist
- [x] Write `LATEST.tmp`, then `os.replace` it onto `LATEST`
- [x] Never modify or overwrite a published version. Consumers read `LATEST` once, then only that folder
- [x] Publish nothing while the merchant has a rejected delivery, duplicates excluded: the check on `admission` stops the run, and `LATEST` stays unchanged. A failed `error` check blocks as before; warnings do not block
- [x] Stop two runs of a merchant racing on its folders, the version number or `LATEST`: limit queued runs to one per partition (`concurrency.runs.tag_concurrency_limits` on `dagster/partition`) in the `dagster.yaml` used through `DAGSTER_HOME`. Merchants release in parallel. Runs that bypass the queue are not covered. Keep temporary folder cleanup, version numbering and the `LATEST` swap inside the release asset
- [x] On failure, leave `LATEST` untouched. At the start of the next run, remove that merchant's leftover `.tmp-*` folders

Done when: on the delivered data, a first run publishes version 1 for `m-1001` and `m-1003` with `LATEST` pointing to version 1, and `m-1002` publishes nothing because of its rejected deliveries. A second run publishes nothing.


### Idempotency proof
- [x] One entry-point script runs all the proofs below against a temporary data root under `data/work/proof/`, never the real output
- [x] Run the pipeline twice over the same deliveries: identical `release_id` and view contents, and no new version
- [x] Shuffle the order in which the accepted deliveries are loaded, starting from an empty output folder: `release_id` and view contents are identical to an unshuffled run. Use a fixed list of random seeds. Compare view contents, not version numbers
- [x] Excluding a duplicate delivery publishes nothing
- [x] Run all merchants from an empty output folder and fail one by injecting an error into its release: it publishes nothing, and the other merchants publish
- [x] Fail a release halfway through writing a new version: `LATEST` and the published files are byte-for-byte unchanged, and the half-written folder is not visible as a release

Done when: the single script exits 0 and prints a pass or fail line for each proof.

### Wrap up
- [x] Add one command that runs the pipeline for all merchants and continues past a failed merchant, exiting non-zero if any failed
    - A short script that runs the merchants in parallel, one process per merchant. `dg launch` stays the way to run a single merchant
    - The full run must finish in well under a minute on a laptop. Measured from empty output: about 15 s
    - Do not merge the input checks and views dbt calls
- [x] The pipeline command repeats all rejection alerts in a clearly marked block at the end of its output
- [x] Optional: trim the test suite's run time by removing overlapping tests
- [x] Provide a run overview showing, per merchant, each step's status and, for a failure, the step and reason. Keep run history between runs (set `DAGSTER_HOME`) so command-line runs appear in the UI
- [x] Write install instructions to `docs/running.md`, including `uv sync` and `dbt deps`
- [x] Add pipeline run instructions to `docs/running.md`: running the pipeline, the idempotency proof and the quality checks

Done when: following `docs/running.md` on a fresh checkout installs the project and runs the pipeline for all merchants; the two non-duplicate rejections appear in the alert block; a failure injected into one merchant shows its step and reason in the overview, the other merchants finish, and the command exits non-zero.
