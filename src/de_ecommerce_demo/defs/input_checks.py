"""Quality checks on the accepted inputs: dbt tests on the loaded tables, run as asset checks."""

import json
from collections.abc import Iterator
from pathlib import Path

import dagster as dg
import duckdb

from de_ecommerce_demo.defs.load import load
from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.project import (
    DUCKDB_FILE,
    dbt,
    ensure_dbt_manifest,
    merchant_work_dir,
    merchants_partitions,
    staging_schema,
)
from de_ecommerce_demo.utils import read_json

STEP = "input_checks"
MAX_REPORTED_ROWS = 20
MAX_RETRIES = 3
SECONDS_BETWEEN_RETRIES = 2


def load_input_tests() -> dict[str, dict]:
    """The dbt tests that read only the loaded tables, by unique id"""
    manifest = read_json(ensure_dbt_manifest())
    return {
        unique_id: node
        for unique_id, node in manifest["nodes"].items()
        if node["resource_type"] == "test"
        and all(parent.startswith("source.") for parent in node["depends_on"]["nodes"])
    }


TESTS = load_input_tests()

CHECK_SPECS = [
    dg.AssetCheckSpec(
        name=test["name"],
        asset=load,
        blocking=test["config"]["severity"].lower() == "error",
        partitions_def=merchants_partitions,
    )
    for test in TESTS.values()
]


def read_offending_rows(database: Path, query: str) -> list[dict]:
    """The first rows a failed test returns, as text"""
    with duckdb.connect(database, read_only=True) as connection:
        result = connection.execute(f"SELECT COLUMNS(*)::VARCHAR FROM ({query}) LIMIT {MAX_REPORTED_ROWS}")
        columns = [column[0] for column in result.description]
        return [dict(zip(columns, row, strict=True)) for row in result.fetchall()]


def run_dbt_tests(merchant_id: str, work_dir: Path) -> list[dict]:
    """Run the source tests against the run's database and return dbt's result per test"""
    dbt_vars = {"merchant_schema": staging_schema(merchant_id), "duckdb_path": str(work_dir / DUCKDB_FILE)}
    invocation = dbt.cli(
        # cautious leaves out the view tests that also read a source
        ["test", "--select", "source:staging", "--indirect-selection", "cautious", "--vars", json.dumps(dbt_vars)],
        target_path=work_dir / "dbt_target",
        raise_on_error=False,
    ).wait()
    try:
        return invocation.get_artifact("run_results.json")["results"]
    except FileNotFoundError as error:
        raise dg.Failure(
            description=f"merchant={merchant_id} step={STEP} dbt did not run: {invocation.get_error()}",
            metadata={"merchant_id": merchant_id, "step": STEP, "check": "dbt_test"},
        ) from error


def evaluate_test(
    context: dg.AssetExecutionContext | dg.AssetCheckExecutionContext,
    step: str,
    check_key: dg.AssetCheckKey,
    database: Path,
    result: dict,
) -> dg.AssetCheckResult:
    """Turn one dbt result into an asset check result, and log it with the offending keys"""
    check = check_key.name
    status = result["status"]
    subject = f"merchant={context.partition_key} step={step} check={check}"
    metadata = {"merchant_id": context.partition_key, "step": step, "check": check, "dbt_status": status}

    if status == "pass":
        context.log.info(f"{subject} passed")
    elif status in ("warn", "fail"):
        offending = read_offending_rows(database, result["compiled_code"])
        log = context.log.warning if status == "warn" else context.log.error
        log(f"{subject} {status}: {result['failures']} offending rows, first {len(offending)}: {offending}")
        metadata["failing_rows"] = result["failures"]
        metadata["offending_keys"] = dg.MetadataValue.json(offending)
    else:
        context.log.error(f"{subject} could not run: {result['message']}")
        metadata["reason"] = str(result["message"])

    return dg.AssetCheckResult(
        check_name=check,
        asset_key=check_key.asset_key,
        passed=status == "pass",
        severity=dg.AssetCheckSeverity.WARN if status == "warn" else dg.AssetCheckSeverity.ERROR,
        metadata=metadata,
    )


def check_merchant_inputs(context: dg.AssetCheckExecutionContext, data_root: Path) -> list[dg.AssetCheckResult]:
    """Run every input test of the partition's merchant"""
    merchant_id = context.partition_key
    work_dir = merchant_work_dir(data_root, merchant_id, context.run.run_id)
    database = work_dir / DUCKDB_FILE
    if not database.is_file():
        failure = f"merchant={merchant_id} step={STEP} has no database: run load and its checks in the same run"
        context.log.error(failure)
        raise dg.Failure(description=failure, metadata={"merchant_id": merchant_id, "step": STEP})

    return [
        evaluate_test(context, STEP, dg.AssetCheckKey(load.key, TESTS[result["unique_id"]]["name"]), database, result)
        for result in run_dbt_tests(merchant_id, work_dir)
    ]


@dg.multi_asset_check(specs=CHECK_SPECS)
def input_checks(context: dg.AssetCheckExecutionContext, data_root: DataRoot) -> Iterator[dg.AssetCheckResult]:
    """dbt tests on the loaded inputs. A failed error test blocks the downstream assets."""
    try:
        results = check_merchant_inputs(context, Path(data_root.path))
    except (OSError, duckdb.IOException) as error:
        failure = f"merchant={context.partition_key} step={STEP} failed: {error}"
        context.log.error(failure)
        if context.retry_number < MAX_RETRIES:
            raise dg.RetryRequested(max_retries=MAX_RETRIES, seconds_to_wait=SECONDS_BETWEEN_RETRIES) from error
        raise dg.Failure(
            description=failure,
            metadata={"merchant_id": context.partition_key, "step": STEP, "check": "file_or_database_access"},
        ) from error

    yield from results

    # a warn test that cannot run would not block by itself
    broken = [r.check_name for r in results if r.metadata["dbt_status"].value not in ("pass", "warn", "fail")]
    if broken:
        raise dg.Failure(
            description=f"merchant={context.partition_key} step={STEP} tests could not run: {broken}",
            metadata={"merchant_id": context.partition_key, "step": STEP, "check": ", ".join(broken)},
        )
