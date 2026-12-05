# Running the pipeline

All commands are run from the repository root. Everything runs locally.

## Install

You need [uv](https://docs.astral.sh/uv/) and Python 3.12 (tested; `pyproject.toml` allows up to 3.14). The first install downloads the Python packages and the `dbt_utils` package.

```sh
uv sync
uv run dbt deps --project-dir dbt --profiles-dir dbt
```

## Run all merchants

```sh
uv run python scripts/run_pipeline.py
```

The merchants run one after another, in about 30 seconds in total on a 10-core laptop. A failed merchant does not stop the others, and the command exits non-zero if any merchant failed.

The output ends with two blocks:

- **Run overview:** per merchant, the status of each step (`ok`, `FAILED` or `not run`), the release version (`published vN`, or `unchanged vN` when the inputs did not change), and the step and reason of every failure, followed by the total run time.
- **Rejection alerts:** every rejected delivery except duplicates. Such a rejection blocks the merchant's release and fails its run. On the delivered data there are two, both of `m-1002`, so `m-1002` publishes nothing and the command exits non-zero.

## Output

| Folder | Content |
| --- | --- |
| `data/released/<merchant_id>/` | Version folders `v1`, `v2`, ... with three Parquet files and `release_manifest.json`. `LATEST` names the version to read: read it once, then only that folder |
| `data/rejected/<merchant_id>/` | Rejected deliveries, each with the reasons in `decision.json` |
| `data/exceptions/<merchant_id>/` | `unknown_article_lines.csv`, the order lines to review |
| `data/staging/<merchant_id>/` | Copies of the accepted deliveries |
| `data/work/<merchant_id>/<run_id>/` | DuckDB database and dbt files of a run. Removed after success, kept after a failure |

The pipeline never writes to `data/deliveries/`.

A new version is published when the accepted deliveries, the missing sequences or `PIPELINE_VERSION` change, and no delivery is rejected (duplicates aside). **After changing pipeline code, raise `PIPELINE_VERSION` in `src/de_ecommerce_demo/defs/release.py`**, or unchanged inputs publish nothing.

## Run one merchant, and the UI

Set `DAGSTER_HOME` so that runs are kept and releases run one at a time:

```sh
export DAGSTER_HOME=$PWD/dagster_home
uv run dg launch --assets '*' --partition m-1001
uv run dg dev
```

`dg dev` prints the address of the UI, usually <http://localhost:3000>. Its **Runs** page lists the runs, including those of `run_pipeline.py`, which uses `dagster_home/` unless `DAGSTER_HOME` is set.

Always run all assets of a merchant together: the later steps read the database that `load` writes in the same run.

## Quality checks

The checks run as part of every pipeline run, as dbt tests shown as Dagster asset checks:

- on the accepted inputs, after `load` (`dbt/models/sources.yml`, `dbt/tests/`)
- on the views, in the `views` step (`dbt/models/views.yml`, `dbt/tests/views/`)

A failed `error` check stops that merchant before the release. A `warn` check is logged and the run continues. Every failure is logged with the merchant, the check and the offending rows. On the delivered data the only warnings are for the unknown article `SKU-9999` of `m-1003`.

To check the pipeline code and that the checks catch defects, run the tests. They work on temporary copies of the data and take a few minutes:

```sh
uv run pytest
```

## Idempotency proof

```sh
uv run python scripts/prove_idempotency.py
```

It prints a `PASS` or `FAIL` line per proof and exits non-zero if any fails. It works only under `data/work/proof/`, runs the pipeline many times in parallel and takes under 2 minutes on a 10-core laptop.

## Troubleshooting

**A release waits and never starts.** A run that was killed during its release leaves the `release` pool slot taken. Make sure no run is active, then free the slots:

```sh
DAGSTER_HOME=$PWD/dagster_home uv run python -c "
import dagster as dg
with dg.DagsterInstance.get() as instance:
    storage = instance.event_log_storage
    for run_id in storage.get_concurrency_run_ids():
        storage.free_concurrency_slots_for_run(run_id)
"
```

**Finding the log of a run.** Use the UI, or search the plain-text step logs of the runs kept in `dagster_home/`:

```sh
grep -h "merchant=m-1002" dagster_home/storage/*/compute_logs/*.err
```

**Starting over.** Delete `data/released/`, `data/staging/`, `data/rejected/`, `data/exceptions/` and `data/work/`. This removes every published version.
