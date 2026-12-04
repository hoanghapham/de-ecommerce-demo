"""Views: build the merchant's tables with dbt, and export the lines with an unknown article."""

import json
from pathlib import Path

import dagster as dg
import duckdb
from dagster_dbt import DagsterDbtTranslator, DagsterDbtTranslatorSettings, dbt_assets
from dagster_dbt.errors import DagsterDbtCliRuntimeError

from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.project import (
    DUCKDB_FILE,
    dbt,
    merchant_work_dir,
    merchants_partitions,
    parse_dbt_project,
    staging_schema,
)

STEP = "views"
EXCEPTIONS_FILE = "unknown_article_lines.csv"
MAX_RETRIES = 3
SECONDS_BETWEEN_RETRIES = 2


def write_unknown_article_lines(context: dg.AssetExecutionContext, database: Path, path: Path) -> int:
    """Replace the merchant's exceptions file with the lines whose article is unknown, and return their number"""
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_name(f".{path.name}.{context.run.run_id}")
    with duckdb.connect(database, read_only=True) as connection:
        [(total, unknown)] = connection.execute(
            "SELECT count(*), count(*) FILTER (NOT is_known_article) FROM resolved_order_lines"
        ).fetchall()
        connection.sql(
            "SELECT delivery_id, order_id, line_no, sku, qty, unit_price_net, unit_cost_net, status, order_date "
            "FROM resolved_order_lines WHERE NOT is_known_article ORDER BY delivery_id, order_id, line_no"
        ).write_csv(str(unfinished), header=True)
    unfinished.replace(path)

    if unknown:
        context.log.warning(
            f"merchant={context.partition_key} step={STEP} check=unknown_article_lines "
            f"lines={unknown} share={unknown / total:.2%} file={path}"
        )
    return unknown


def build_views(context: dg.AssetExecutionContext, data_root: Path) -> list:
    """Run the dbt models against the run's database and return their Dagster events"""
    merchant_id = context.partition_key
    work_dir = merchant_work_dir(data_root, merchant_id, context.run.run_id)
    database = work_dir / DUCKDB_FILE
    if not database.is_file():
        failure = f"merchant={merchant_id} step={STEP} has no database: run load and views in the same run"
        context.log.error(failure)
        raise dg.Failure(description=failure, metadata={"merchant_id": merchant_id, "step": STEP})

    dbt_vars = {"merchant_schema": staging_schema(merchant_id), "duckdb_path": str(database)}
    invocation = dbt.cli(["run", "--vars", json.dumps(dbt_vars)], context=context, target_path=work_dir / "dbt_target")
    events = list(invocation.stream())

    exceptions_path = data_root / "exceptions" / merchant_id / EXCEPTIONS_FILE
    unknown_lines = write_unknown_article_lines(context, database, exceptions_path)

    with duckdb.connect(database, read_only=True) as connection:
        row_counts = {
            name: connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
            for name in sorted(key.path[-1] for key in context.selected_asset_keys)
        }
    context.log.info(f"merchant={merchant_id} step={STEP} rows={row_counts} unknown_article_lines={unknown_lines}")
    return events


@dbt_assets(
    manifest=parse_dbt_project(),
    partitions_def=merchants_partitions,
    name=STEP,
    # all sources of the dbt project map to the load asset
    dagster_dbt_translator=DagsterDbtTranslator(
        settings=DagsterDbtTranslatorSettings(enable_duplicate_source_asset_keys=True)
    ),
)
def views(context: dg.AssetExecutionContext, data_root: DataRoot):
    """The merchant's resolved order lines and result tables in the DuckDB database of this run"""
    try:
        events = build_views(context, Path(data_root.path))
    except (OSError, duckdb.IOException) as error:
        failure = f"merchant={context.partition_key} step={STEP} failed: {error}"
        context.log.error(failure)
        if context.retry_number < MAX_RETRIES:
            raise dg.RetryRequested(max_retries=MAX_RETRIES, seconds_to_wait=SECONDS_BETWEEN_RETRIES) from error
        raise dg.Failure(
            description=failure,
            metadata={"merchant_id": context.partition_key, "step": STEP, "check": "file_or_database_access"},
        ) from error
    except (DagsterDbtCliRuntimeError, duckdb.Error) as error:
        failure = f"merchant={context.partition_key} step={STEP} failed: {error}"
        context.log.error(failure)
        raise dg.Failure(
            description=failure,
            metadata={"merchant_id": context.partition_key, "step": STEP, "check": "build_views"},
        ) from error

    yield from events
