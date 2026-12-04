"""The input checks give the results expected in docs/plan.md, and catch seeded defects.

The pipeline runs against temporary copies of the data, never the real output.
"""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import dagster as dg
import duckdb
import pytest

from de_ecommerce_demo.defs.admission import admission
from de_ecommerce_demo.defs.input_checks import TESTS, input_checks, run_dbt_tests
from de_ecommerce_demo.defs.load import load
from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.project import DATA_ROOT, merchants_partitions, staging_schema
from de_ecommerce_demo.utils import file_digest

SEEDED_MERCHANT = "m-1002"
FIRST_DELIVERY = "d-20261001T233900Z"
SECOND_DELIVERY = "d-20261002T235100Z"


@dg.asset(partitions_def=merchants_partitions, deps=[load])
def after_input_checks() -> None:
    """Stands in for the steps that a failed input check must block"""


def copy_deliveries(data_root: Path) -> Path:
    shutil.copytree(DATA_ROOT / "deliveries", data_root / "deliveries")
    return data_root


def digest_files(folder: Path) -> dict[str, str]:
    return {str(path.relative_to(folder)): file_digest(path) for path in sorted(folder.rglob("*")) if path.is_file()}


def run_pipeline(data_root: Path, merchant_id: str) -> tuple[dg.ExecuteInProcessResult, list[str]]:
    """Return the run result and the messages it logged"""
    with dg.DagsterInstance.ephemeral() as instance:
        result = dg.materialize(
            [admission, load, input_checks, after_input_checks],
            partition_key=merchant_id,
            resources={"data_root": DataRoot(path=str(data_root))},
            instance=instance,
            raise_on_error=False,
        )
        messages = [entry.user_message for entry in instance.all_logs(result.run_id)]
    return result, messages


def failed_checks(result: dg.ExecuteInProcessResult) -> dict[str, dg.AssetCheckEvaluation]:
    return {check.check_name: check for check in result.get_asset_check_evaluations() if not check.passed}


def was_materialized(result: dg.ExecuteInProcessResult, asset: dg.AssetsDefinition) -> bool:
    return asset.key in [event.asset_key for event in result.get_asset_materialization_events()]


@pytest.fixture(scope="module")
def clean_runs(tmp_path_factory: pytest.TempPathFactory):
    """Run every merchant over the delivered data once"""
    data_root = copy_deliveries(tmp_path_factory.mktemp("clean") / "data")
    digests_before = digest_files(data_root / "deliveries")
    runs = {merchant: run_pipeline(data_root, merchant)[0] for merchant in merchants_partitions.get_partition_keys()}
    assert digest_files(data_root / "deliveries") == digests_before
    return runs


@pytest.mark.parametrize("merchant_id", merchants_partitions.get_partition_keys())
def test_every_check_runs_and_nothing_is_blocked(clean_runs, merchant_id):
    result = clean_runs[merchant_id]
    assert len(result.get_asset_check_evaluations()) == len(TESTS)
    assert was_materialized(result, after_input_checks)


def test_the_unknown_article_is_the_only_warning(clean_runs):
    failed = {(merchant, check) for merchant, result in clean_runs.items() for check in failed_checks(result)}
    assert failed == {("m-1003", "order_lines_known_sku")}

    warning = failed_checks(clean_runs["m-1003"])["order_lines_known_sku"]
    assert warning.severity == dg.AssetCheckSeverity.WARN
    assert [row["sku"] for row in warning.metadata["offending_keys"].value] == ["SKU-9999"]


def edit_delivery_file(delivery_dir: Path, file_name: str, edit: Callable[[list[str]], list[str]]) -> None:
    """Change a file and its manifest entry together, so that the delivery is still admitted"""
    path = delivery_dir / file_name
    lines = edit(path.read_text().splitlines())
    path.write_text("\n".join(lines) + "\n")

    manifest_path = delivery_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    [entry] = [entry for entry in manifest["files"] if entry["name"] == file_name]
    entry.update(rows=len(lines) - 1, sha256=file_digest(path))
    manifest_path.write_text(json.dumps(manifest))


def replace_in_first_row(old: str, new: str) -> Callable[[list[str]], list[str]]:
    return lambda lines: [lines[0], lines[1].replace(old, new, 1), *lines[2:]]


def seed_bad_status(merchant_dir: Path) -> None:
    edit_delivery_file(merchant_dir / FIRST_DELIVERY, "orders.csv", replace_in_first_row(",paid,", ",PAID,"))


def seed_fractional_line_number(merchant_dir: Path) -> None:
    edit_delivery_file(merchant_dir / FIRST_DELIVERY, "order_lines.csv", replace_in_first_row(",1,SKU", ",1.5,SKU"))


def seed_missing_column(merchant_dir: Path) -> None:
    def drop_customer_ref(lines: list[str]) -> list[str]:
        return [",".join(value for i, value in enumerate(line.split(",")) if i != 3) for line in lines]

    edit_delivery_file(merchant_dir / FIRST_DELIVERY, "orders.csv", drop_customer_ref)


def seed_repeated_movement(merchant_dir: Path) -> None:
    repeated = (merchant_dir / FIRST_DELIVERY / "stock_movements.csv").read_text().splitlines()[1]
    edit_delivery_file(merchant_dir / SECOND_DELIVERY, "stock_movements.csv", lambda lines: [*lines, repeated])


def seed_line_of_an_order_from_another_delivery(merchant_dir: Path) -> None:
    other_order = (merchant_dir / FIRST_DELIVERY / "orders.csv").read_text().splitlines()[1].split(",")[0]

    def point_first_line_at_it(lines: list[str]) -> list[str]:
        values = lines[1].split(",")
        return [lines[0], ",".join([other_order, *values[1:]]), *lines[2:]]

    edit_delivery_file(merchant_dir / SECOND_DELIVERY, "order_lines.csv", point_first_line_at_it)


def seed_movement_of_a_missing_order(merchant_dir: Path) -> None:
    def append_movement(lines: list[str]) -> list[str]:
        sku = lines[1].split(",")[1]
        return [*lines, f"seeded-movement,{sku},2026-10-01T12:00:00+00:00,-1,sale,seeded-order"]

    edit_delivery_file(merchant_dir / FIRST_DELIVERY, "stock_movements.csv", append_movement)


@pytest.mark.parametrize(
    ("seed", "check", "offending_column"),
    [
        (seed_bad_status, "orders_status_accepted", "order_id"),
        (seed_fractional_line_number, "order_lines_line_no_parses", "order_id"),
        (seed_missing_column, "expected_columns_present", "column_name"),
        (seed_repeated_movement, "stock_movements_movement_id_unique_across_deliveries", "unique_field"),
        (seed_line_of_an_order_from_another_delivery, "order_lines_have_order", "line_no"),
        (seed_movement_of_a_missing_order, "stock_movements_have_order", "movement_id"),
    ],
)
def test_seeded_defect_fails_with_keys_and_blocks_only_that_merchant(tmp_path, seed, check, offending_column):
    data_root = copy_deliveries(tmp_path / "data")
    seed(data_root / "deliveries" / SEEDED_MERCHANT)

    seeded, messages = run_pipeline(data_root, SEEDED_MERCHANT)
    other, _ = run_pipeline(data_root, "m-1001")

    failure = failed_checks(seeded)[check]
    assert failure.severity == dg.AssetCheckSeverity.ERROR
    assert failure.metadata["offending_keys"].value[0][offending_column]
    assert any(f"merchant={SEEDED_MERCHANT} step=input_checks check={check} fail" in message for message in messages)
    assert not was_materialized(seeded, after_input_checks)
    assert was_materialized(other, after_input_checks)


def test_completeness_catches_a_row_lost_in_loading(tmp_path):
    data_root = copy_deliveries(tmp_path / "data")
    with dg.DagsterInstance.ephemeral() as instance:
        result = dg.materialize(
            [admission, load],
            partition_key=SEEDED_MERCHANT,
            resources={"data_root": DataRoot(path=str(data_root))},
            instance=instance,
        )
    database = Path(result.asset_materializations_for_node("load")[0].metadata["database"].value)
    with duckdb.connect(database) as connection:
        schema = staging_schema(SEEDED_MERCHANT)
        connection.execute(
            f"DELETE FROM {schema}.articles WHERE delivery_id = ? AND sku = 'SKU-1001'", [FIRST_DELIVERY]
        )

    statuses = {test["unique_id"]: test["status"] for test in run_dbt_tests(SEEDED_MERCHANT, database.parent)}

    [completeness] = [
        unique_id for unique_id, node in TESTS.items() if node["name"] == "completeness_against_manifests"
    ]
    assert statuses[completeness] == "fail"
