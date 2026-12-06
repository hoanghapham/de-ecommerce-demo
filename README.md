# Multi-tenant e-commerce pipeline demo

This is a demo of a locally-run e-commerce pipeline. Data deliveries are checked, ingested into DuckDB, transformed with dbt into business views, and published as Parquet files in versions.

## Repository layout

| Path | Content |
| --- | --- |
| `src/de_ecommerce_demo/` | Dagster definitions and helpers |
| `dbt/` | View models and quality checks |
| `scripts/` | Script to run the pipeline and idempotency proof |
| `tests/` | Pytest suite |
| `docs/` | [Run instructions](docs/running.md), [results on the delivered data](docs/results.md) |
| `ai-journey/` | [How AI was used](ai-journey/README.md), [plan](ai-journey/plan/working_plan.md), [decision log](ai-journey/agent_docs/progress.md) |
| `data/` | `merchants.json` and the deliveries; pipeline output is not committed |


## How to run

To run the pipeline, the idempotency proof and the quality checks: see [docs/running.md](docs/running.md).


## Key decisions and trade-offs

### Layers

Pipeline: `admission -> load -> input checks -> views and view checks -> release`. Each Dagster step is partitioned by merchant.

| Layer | Where | What it does |
| --- | --- | --- |
| Raw | `data/deliveries/` | Source input |
| Admission | `data/staging/`, `data/rejected/` | Checks the manifest, the folder's merchant, the file list, CSV parsing, row counts and digests. Rejected deliveries are copied to `rejected` folder with reasons |
| Load | DuckDB schema per merchant | Append admitted files into one table per file type |
| Input checks | dbt source tests | Completeness against manifests, uniqueness, referential integrity, expected columns, accepted values |
| Resolution | `resolved_order_lines` | Resolve order versions (latest one wins) and flag unknown articles |
| Views | `daily_revenue`, `article_performance`, `stock_on_hand` | Aggregate data to publish as business views |
| View checks | dbt tests | Reconciliation against the loaded inputs, view keys, merchant isolation |
| Release | `data/released/` | Parquet files and `release_manifest.json` |


### Stack
Python, DuckDB, dbt with `dbt-duckdb`, Dagster. Reasons for the choices:
- dbt with `dbt-duckdb`: to make data testing simple with dbt's built-in schema tests, and leverage dbt's model referencing feature to make the transformation steps clearer
- For the bonus, I implemented the pipeline in Dagster as a learning opportunity. The incremental extension can also be added to it later. Dagster gives one partition per merchant, retries on file and database errors, quality checks as asset checks, and a run overview showing which merchant failed at which step and why.


### Typed loading

CSV values are loaded into typed columns, with types chosen from the delivered data. Claude initially used a defensive pattern that loaded the data into all `VARCHAR` columns and then cast later in the SQLs, but I judged this is not necessary for the current task. What this accepts:

- A value that does not convert, such as `abc` as a quantity, fails the merchant's `load` step with the first bad value
- Extra decimals and fractional integers are rounded without an error (`12.345` becomes `12.35`).
- A timestamp without an offset would be read in the machine's time zone.

Nothing in the delivered data does any of these, so it should be dealt with in the future.


### Resent orders and late deliveries

- Resent orders: The latest version of an order for a merchant is the one with the newest `updated_at` (Upload time does not decide which version should win because of potential late-arriving deliveries). Ties on `updated_at` go to the higher `sequence`, then `delivery_id`. Lines come only from the winning delivery.
- Duplicates: Two deliveries are duplicates when `batch_id` and all file digests match, and the earliest is kept.
- Late deliveries: this is not a concern in the current setup because the pipeline processes all of the merchant's deliveries in one go, loads them into DuckDB and sorts them by `updated_at` in the SQL.


### A rejected delivery blocks the release

A rejected delivery or an `error` check failure should block the release, since I believe stale data is better than wrong data. Duplicates are non-blocking as they change nothing. The run fails at admission, after every delivery has been examined: a blocking asset check reports each rejected delivery with its reasons, and no later step runs. The rejected files and their `decision.json` are in `data/rejected/`. Consumers keep reading the previous version, if there is one.

There should be a process to handle rejections and clear the block. The current pipeline implements no mechanism for it, and there is no operations playbook. For example, `m-1002-B007` is rejected because its `orders.csv` does not match the manifest digest ([triage](ai-journey/triage/reports/main.md)). The rejected delivery should be reviewed, marked as to-be-replaced, and the engineer should confirm that the producer can send a correct replacement.


### Atomic, versioned releases

How the release happens:

1. Files are written to `released/<merchant_id>/.tmp-<run_id>/` and compared with the views (row counts and column totals).
2. The folder is then renamed to the next version, `v<n>`, with `os.replace` (atomic operation).
3. The latest version is written to `LATEST.tmp`, then it replaces the `LATEST` pointer file with `os.replace`.

A consumer only gets the right version to read from the `LATEST` file. Published version folders are never modified, and a pipeline failure does not modify `LATEST`. If a run fails before `LATEST` is replaced, consumers keep reading the previous version.

Limits of this design:

- The business views can be changed if we modify the pipeline code and the SQL, in other words, new code = new release. Currently `PIPELINE_VERSION` is raised by hand. If it is forgotten after a logic change, unchanged inputs with new code release nothing.
- Old versions are not automatically cleaned up.


### Tenant isolation

- The merchant is taken from the folder, never from the manifest's claim
- Every path is scoped by merchant: staging, rejected, exceptions, work and release folders.
- Each run has its own DuckDB file holding one merchant's schema. Other merchants' rows are not there to be filtered out.
- When loading into staging DuckDB, rows are labelled with the `merchant_id` of their delivery folder. View check fails the run if the SQL produces any other merchant ID.


### What would change for thousands of merchants

**Cost**
- Currently, every run re-processes all deliveries and builds all views, and an unchanged input only skips the publish, so it's time and resource consuming. I would first stop the run after admission when `release_id` is unchanged.
- Later: Make the pipeline incremental so that old data are not re-processed.
- As a rough extrapolation from about 10 s per merchant on a laptop, one full run for 1,000 merchants would take about 3 compute hours, and it grows as each merchant's history grows.

**Scheduling**
- Replace static partitions with dynamic partitions, so that a new merchant partition is created when a new merchant joins.
- Start a run when a delivery lands (sensor) to minimize the tenant's time waiting for new data.
- Replace the one-process-per-merchant script with a run queue and workers, with a global concurrency limit, and enforce one run at a time per merchant.

**Blast radius**
- A failure or bad input of one merchant affects only that one merchant, but a code or SQL change reaches all of them. I would collect merchants into groups and release the new code version to them gradually.
- Group alerts by cause, so that one alert lists the affected merchants instead of raising one alert per merchant.


**Storage layout**
- Assuming we are using a storage like GCS or S3, instead of maintaining thousands of buckets (one bucket - one tenant), I would store data of all tenants in separate folders within one bucket.
- The release can still use the `LATEST` pointer file mechanism, updated with conditional writes (AWS) or request precondition (GCS)
- With one shared bucket, tenant isolation depends on access rules: each consumer gets read access to its own merchant's prefix only, and pipeline runs get credentials scoped the same way.


## Reflection

### Handling the unknown article

The line (`SKU-9999`, 1 unit, 10.00 revenue, 5.00 margin) is **kept** in revenue and margin. It belongs to a paid order and carries its own price and cost, so dropping it would understate the merchant's margin without them knowing.

It is flagged and surfaced in several places:
- Flagged `is_known_article = false` in `article_performance`
- Listed in `data/exceptions/m-1003/unknown_article_lines.csv`
- Raised as a warning in log.

`SKU-9999` has no stock movement, so `stock_on_hand` does not reflect that unit.

For the current setup, I set the error threshold to 1% (the check fails if the share of unknown lines exceeds 1% of a merchant's resolved lines). However `daily_revenue` and the release itself do not mark the amount as questionable, so the merchant only sees it through `article_performance`. Probably we can add extra columns to show the revenue of only "known" articles.


### Operations

- **Morning check:** read the run overview (can be sent as a Slack message), or check Dagster UI for failed runs, then check the rejection or error alerts to find the rejected data, if any. If no error, confirm that every merchant delivered last night.
- **First three alerts:**
    1. A merchant's run failed so they are reading old numbers
    2. A particular delivery was rejected, and the reasons why
    3. A merchant having no delivery after a certain time period


## AI journey

The plan, prompts, toolchain, workflow and the places where I overrode the AI are in [ai-journey/](ai-journey/README.md).

