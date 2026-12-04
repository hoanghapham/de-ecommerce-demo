# Plan: Ecommerce pipeline

## Goal
Implement a daily pipeline to process data in `data/deliveries/`, and version-release the cleaned data into `data/releases`. Faulty and rejected batches should be in `data/rejected/`.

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

## Context
Relevant files, existing code to reuse, source of truth if documents conflict.

This is a Dagster repo for a demo e-commerce pipeline. The full pipeline can be run run locally with no access to cloud services, but can be easily extended into a cloud setup.

### Source data

The [`data/`](./data) folder holds three merchants and ten nights of deliveries each.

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

The agent must abide to autonomy policies described here: `docs/docs_agent/policies.md`

## Implementation guideline

- Use `dagster-expert` skill to write pipeline with Dagster's best practices
- Use the clean code skills bundle to ensure code and comments are human-readable
- Even when there are duplicate codes, except for the ones that are defined in `utils.py`, DO NOT refactor or create abstractions in the first attempt. Classes and functions should be self-explanatory without requiring the user to jump to another place for context.

Overall pipeline:


## Tech stack

Use only the mentioned tech to implement this pipeline

- Core Python for utils, tests
- For orchestrating the pipeline: Dagster
- Local database: DuckDB
- Transformation: DuckDB's friendly SQL
- Output file format: Parquet

## Assumptions
- net revenue for a day: The order open at day 1, latest status is either paid or shipped, not cancelled

## Phases

Implement the phases in order, except for phase 5 (checks)

### General instructions
- Across all phases, remember to partition data by merchant ID
- For tasks that deal with maintaining whole-delivery input hash and per-file input hash, maintain a persistent db in `.duckdb` folder in data
- For tasks that check deliveries, initiated duckdb sessions should write data to a `.duckdb` folder inside the working delivery folder. The data should be cleared at the end of the task.
- For tasks relating to view creation, initiated duckdb sessions write data to a `.duckdb` folder inside the `data/released/<merchant_id>` folder, to ensure tenant isolation. The data should be cleared at the end of the task.

### 0. Preparation
- [ ] Maintain a `merchant_input_ledger` for each tenant. At the beginning of each run, check the deliveries and calculate the input hash, compare the calculated hash with saved ones. Only continue with the next steps when the new hash is different. In this case, this warrant a new release version.
-

### 1. Admission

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
    - [x] Raise an alert for every rejected delivery except duplicates: log it with `context.log.error`, naming the merchant, delivery, `batch_id`, every failure reason and the path of its record in `data/rejected`. A rejection does not fail the run or block the release. Duplicates are logged as warnings. Sending alerts to Slack or another external service is not implemented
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


### 2. Transformation

- [ ] Implement the queries in `src/de_ecommerce_demo/queries`
- Dagster: for each tenant partition
    - [ ] Load the accepted files to a staging schema, each file is appended to a corresponding table, with extra column `delivery_id` (merchant_id/delivery_dir), `delivered_at` (parse the timestamp in the delivery dir)
    - [ ] Execute the queries, write to duckdb tables with corresponding names


### 3. Atomic, versioned release

Write dagster code to:

- [ ] Release the three views as parquet files in `data/released/<merchant_id>/<version number>`
- [ ] maintain a LATEST file noting the latest version of the view of the merchant
- [ ] Code to atomically update LATEST after finishing copying the files


### 4. Idempotency proof
- [ ] Script to run the pipeline over the same deliveries and prove that the version do not change
- [ ] Script to run the pipeline with one delivery excluded, and prove that a new version is released
- [ ] Script to exclude one delivery per tenant, then run the pipeline where one merchant is failed intentionally, and prove that other tenants got new release while the failed tenant still retain the same version


## Quality check

In phase 1 and 2, assuming the accepted files are loaded into duckdb, model those tables as sources and add these tests.


- Duplicate rows
- Referential integrity
- Implement expected schema checks, valid `status` value, check not null...
- Check unit price net and unit cost net in order lines against corresponding articles snapshot

Check for views:
- Sum of views matched the accepted input

