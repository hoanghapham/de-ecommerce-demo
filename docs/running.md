# Running the pipeline

All commands are run from the repository root. Everything runs locally.

## Install

You need [uv](https://docs.astral.sh/uv/) and Python 3.12. The first install downloads the Python packages and the `dbt_utils` package.

```sh
uv sync
uv run dbt deps --project-dir dbt --profiles-dir dbt
```

## Run all merchants

```sh
uv run python scripts/run_pipeline.py
```

The merchants run in parallel, one process each, in about 15 seconds in total on a 10-core laptop.

A failed merchant does not stop the others, and the command exits non-zero if any merchant failed. In the closing overview, `unchanged v<n>` in the version column means the run released nothing new ; `none` means the merchant has no release at all.

On the delivered data the command is expected to exit 1: `m-1002` fails at admission because of two rejected deliveries and gets no release, while `m-1001` and `m-1003` publish (see [results](results.md)).


## Output

| Folder | Content |
| --- | --- |
| `data/released/<merchant_id>/` | Version folders `v1`, `v2`, ... with three Parquet files and `release_manifest.json`. `LATEST` names the version to read: read it once, then only that folder |
| `data/rejected/<merchant_id>/` | Rejected deliveries, each with the reasons in `decision.json` |
| `data/exceptions/<merchant_id>/` | `unknown_article_lines.csv`, the order lines to review |
| `data/staging/<merchant_id>/` | Copies of the accepted deliveries |
| `data/work/<merchant_id>/<run_id>/` | DuckDB database and dbt files of a run. Removed after success, kept after a failure |

The pipeline never writes to `data/deliveries/`.

## Run one merchant, and the UI

Set `DAGSTER_HOME` so that runs are kept and the UI runs each merchant at most once at a time:

```sh
export DAGSTER_HOME=$PWD/dagster_home
uv run dg launch --assets '*' --partition m-1001
uv run dg dev
```

Always run all assets of a merchant together. A run that leaves `admission` out reuses its saved result, even from a run that failed.

The UI can be accessed at <http://localhost:3000>.

## Quality checks

The checks run as part of every pipeline run, as dbt tests shown as Dagster asset checks:

- on the accepted inputs, after `load` (`dbt/models/sources.yml`, `dbt/tests/`)
- on the views, in the `views` step (`dbt/models/views.yml`, `dbt/tests/views/`)

To check the pipeline code and that the checks catch defects, run the test suite.

```sh
uv run pytest
```

## Idempotency proof

```sh
uv run python scripts/prove_idempotency.py
```

It prints a `PASS` or `FAIL` line per proof and exits non-zero if any fails. It works only under `data/work/proof/`, runs the pipeline many times in parallel and takes under 2 minutes on a 10-core laptop.

## Starting over

Delete `data/released/`, `data/staging/`, `data/rejected/`, `data/exceptions/` and `data/work/`. This removes every published version.
