"""Load: append the admitted files of one merchant to its DuckDB staging schema."""

import shutil
from datetime import UTC, datetime
from pathlib import Path

import dagster as dg
import duckdb

from de_ecommerce_demo.defs.admission import AdmissionResult, admission
from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.project import DUCKDB_FILE, merchant_work_dir, merchants_partitions, staging_schema
from de_ecommerce_demo.utils import read_manifest

TABLE_COLUMNS = {
    "orders": {
        "order_id": "VARCHAR",
        "order_date": "DATE",
        "status": "VARCHAR",
        "customer_ref": "VARCHAR",
        "updated_at": "TIMESTAMPTZ",
    },
    "order_lines": {
        "order_id": "VARCHAR",
        "line_no": "INTEGER",
        "sku": "VARCHAR",
        "qty": "INTEGER",
        "unit_price_net": "DECIMAL(10, 2)",
        "unit_cost_net": "DECIMAL(10, 2)",
    },
    "articles": {
        "sku": "VARCHAR",
        "name": "VARCHAR",
        "category": "VARCHAR",
        "list_price_net": "DECIMAL(10, 2)",
        "purchase_price_net": "DECIMAL(10, 2)",
    },
    "stock_movements": {
        "movement_id": "VARCHAR",
        "sku": "VARCHAR",
        "moved_at": "TIMESTAMPTZ",
        "qty_delta": "INTEGER",
        "reason": "VARCHAR",
        "order_id": "VARCHAR",
    },
}
STEP = "load"
DELIVERY_FOLDER_FORMAT = "d-%Y%m%dT%H%M%SZ"
MAX_RETRIES = 3
SECONDS_BETWEEN_RETRIES = 2


def create_tables(connection: duckdb.DuckDBPyConnection, schema: str) -> None:
    """Create the empty staging tables, so they exist even without any delivery"""
    connection.execute(f"CREATE SCHEMA {schema}")
    for table, columns in TABLE_COLUMNS.items():
        typed_columns = ", ".join(f"{column} {data_type}" for column, data_type in columns.items())
        connection.execute(
            f"CREATE TABLE {schema}.{table} "
            f"(merchant_id VARCHAR, delivery_id VARCHAR, delivered_at TIMESTAMPTZ, sequence INTEGER, {typed_columns})"
        )
    connection.execute(
        f"CREATE TABLE {schema}.expected_row_counts (delivery_id VARCHAR, file_name VARCHAR, row_count BIGINT)"
    )
    connection.execute(
        f"CREATE TABLE {schema}.loaded_columns (delivery_id VARCHAR, file_name VARCHAR, column_name VARCHAR)"
    )


def load_delivery(connection: duckdb.DuckDBPyConnection, schema: str, delivery_dir: Path) -> None:
    """Append one delivery's files, with the rows its manifest declares and the columns found"""
    manifest = read_manifest(delivery_dir)
    delivery_id = delivery_dir.name
    delivered_at = datetime.strptime(delivery_id, DELIVERY_FOLDER_FORMAT).replace(tzinfo=UTC)
    declared_rows = {entry.name: entry.rows for entry in manifest.files}

    for table, columns in TABLE_COLUMNS.items():
        file_name = f"{table}.csv"
        csv_path = delivery_dir / file_name
        header = connection.read_csv(
            str(csv_path), header=True, all_varchar=True, delimiter=",", quotechar='"', escapechar='"'
        ).columns

        connection.execute(
            f"INSERT INTO {schema}.expected_row_counts VALUES (?, ?, ?)",
            [delivery_id, file_name, declared_rows[file_name]],
        )
        connection.executemany(
            f"INSERT INTO {schema}.loaded_columns VALUES (?, ?, ?)",
            [[delivery_id, file_name, column] for column in header],
        )
        # a missing column stays empty here and is reported by the schema test
        present = {column: data_type for column, data_type in columns.items() if column in header}
        selected = "".join(f", {column}" for column in present)
        connection.execute(
            f"INSERT INTO {schema}.{table} BY NAME "
            f"SELECT $merchant_id AS merchant_id, $delivery_id AS delivery_id, "
            f"$delivered_at AS delivered_at, $sequence AS sequence{selected} "
            f"""FROM read_csv($path, header=true, types=$types, delim=',', quote='"', escape='"')""",
            {
                "merchant_id": delivery_dir.parent.name,
                "delivery_id": delivery_id,
                "delivered_at": delivered_at,
                "sequence": manifest.sequence,
                "path": str(csv_path),
                "types": present,
            },
        )


def load_merchant(context: dg.AssetExecutionContext, data_root: Path, delivery_ids: list[str]) -> dg.MaterializeResult:
    """Rebuild the run's DuckDB database from the admitted deliveries in staging"""
    merchant_id = context.partition_key
    schema = staging_schema(merchant_id)
    work_dir = merchant_work_dir(data_root, merchant_id, context.run.run_id)
    shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True)

    with duckdb.connect(work_dir / DUCKDB_FILE) as connection:
        create_tables(connection, schema)
        for delivery_id in delivery_ids:
            load_delivery(connection, schema, data_root / "staging" / merchant_id / delivery_id)
        row_counts = {
            table: connection.execute(f"SELECT count(*) FROM {schema}.{table}").fetchone()[0] for table in TABLE_COLUMNS
        }

    context.log.info(f"merchant={merchant_id} step={STEP} deliveries={len(delivery_ids)} loaded_rows={row_counts}")
    return dg.MaterializeResult(
        metadata={
            "deliveries": len(delivery_ids),
            "loaded_rows": dg.MetadataValue.json(row_counts),
            "database": dg.MetadataValue.path(str(work_dir / DUCKDB_FILE)),
        }
    )


@dg.asset(
    partitions_def=merchants_partitions,
    group_name="load",
    kinds={"duckdb"},
    ins={"admitted": dg.AssetIn(admission.key)},
)
def load(context: dg.AssetExecutionContext, data_root: DataRoot, admitted: AdmissionResult) -> dg.MaterializeResult:
    """Accepted rows of the merchant in the DuckDB database of this run"""
    try:
        return load_merchant(context, Path(data_root.path), admitted.delivery_ids)
    except (OSError, duckdb.IOException) as error:
        failure = f"merchant={context.partition_key} step={STEP} failed: {error}"
        context.log.error(failure)
        if context.retry_number < MAX_RETRIES:
            raise dg.RetryRequested(max_retries=MAX_RETRIES, seconds_to_wait=SECONDS_BETWEEN_RETRIES) from error
        raise dg.Failure(
            description=failure,
            metadata={"merchant_id": context.partition_key, "step": STEP, "check": "file_or_database_access"},
        ) from error
    except duckdb.Error as error:
        failure = f"merchant={context.partition_key} step={STEP} failed: {error}"
        context.log.error(failure)
        raise dg.Failure(
            description=failure,
            metadata={"merchant_id": context.partition_key, "step": STEP, "check": "load_into_duckdb"},
        ) from error
