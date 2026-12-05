"""The input checks give the results expected in ai-journey/plan/working_plan.md, and catch seeded defects.

The pipeline runs against temporary copies of the data, never the real output.
"""

from functools import partial
from pathlib import Path

import dagster as dg
import duckdb
import pytest

from de_ecommerce_demo.defs.admission import admission
from de_ecommerce_demo.defs.input_checks import TESTS, input_checks, run_dbt_tests
from de_ecommerce_demo.defs.load import load
from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.project import merchants_partitions, staging_schema
from tests.helpers import (
    copy_admissible_deliveries,
    edit_delivery_file,
    replace_in_first_row,
    run_assets,
    run_every_merchant,
)

SEEDED_MERCHANT = "m-1002"
FIRST_DELIVERY = "d-20261001T233900Z"
SECOND_DELIVERY = "d-20261002T235100Z"


@dg.asset(partitions_def=merchants_partitions, deps=[load])
def after_input_checks() -> None:
    """Stands in for the steps that a failed input check must block"""


run_pipeline = partial(run_assets, [admission, load, input_checks, after_input_checks])


def failed_checks(result: dg.ExecuteInProcessResult) -> dict[str, dg.AssetCheckEvaluation]:
    """The checks of a run that did not pass, by name"""
    return {check.check_name: check for check in result.get_asset_check_evaluations() if not check.passed}


def was_materialized(result: dg.ExecuteInProcessResult, asset: dg.AssetsDefinition) -> bool:
    """Whether a run materialized the asset"""
    return asset.key in [event.asset_key for event in result.get_asset_materialization_events()]


@pytest.fixture(scope="module")
def clean_runs(tmp_path_factory: pytest.TempPathFactory):
    """Run every merchant once over the delivered data, without the deliveries that block admission"""
    data_root = copy_admissible_deliveries(tmp_path_factory.mktemp("clean") / "data")
    return {merchant: result for merchant, (result, _) in run_every_merchant(run_pipeline, data_root).items()}


@pytest.mark.parametrize("merchant_id", merchants_partitions.get_partition_keys())
def test_every_check_runs_and_nothing_is_blocked(clean_runs, merchant_id):
    """On the delivered data every input check runs and none blocks"""
    result = clean_runs[merchant_id]
    assert len([check for check in result.get_asset_check_evaluations() if check.asset_key == load.key]) == len(TESTS)
    assert was_materialized(result, after_input_checks)


def test_the_unknown_article_is_the_only_warning(clean_runs):
    """The only finding in the delivered data is the unknown article"""
    failed = {(merchant, check) for merchant, result in clean_runs.items() for check in failed_checks(result)}
    assert failed == {("m-1003", "order_lines_known_sku")}

    warning = failed_checks(clean_runs["m-1003"])["order_lines_known_sku"]
    assert warning.severity == dg.AssetCheckSeverity.WARN
    assert [row["sku"] for row in warning.metadata["offending_keys"].value] == ["SKU-9999"]


def seed_bad_status(merchant_dir: Path) -> None:
    """Give the first order a status that is not accepted"""
    edit_delivery_file(merchant_dir / FIRST_DELIVERY, "orders.csv", replace_in_first_row(",paid,", ",PAID,"))


def seed_missing_column(merchant_dir: Path) -> None:
    """Remove a column from the orders file"""

    def drop_customer_ref(lines: list[str]) -> list[str]:
        return [",".join(value for i, value in enumerate(line.split(",")) if i != 3) for line in lines]

    edit_delivery_file(merchant_dir / FIRST_DELIVERY, "orders.csv", drop_customer_ref)


def seed_repeated_movement(merchant_dir: Path) -> None:
    """Deliver a stock movement again in a later delivery"""
    repeated = (merchant_dir / FIRST_DELIVERY / "stock_movements.csv").read_text().splitlines()[1]
    edit_delivery_file(merchant_dir / SECOND_DELIVERY, "stock_movements.csv", lambda lines: [*lines, repeated])


def repeat_first_row(lines: list[str]) -> list[str]:
    """An edit that appends a copy of the first data row"""
    return [*lines, lines[1]]


def seed_duplicate_order(merchant_dir: Path) -> None:
    """List an order twice in one delivery"""
    edit_delivery_file(merchant_dir / FIRST_DELIVERY, "orders.csv", repeat_first_row)


def seed_duplicate_order_line(merchant_dir: Path) -> None:
    """List an order line twice in one delivery"""
    edit_delivery_file(merchant_dir / FIRST_DELIVERY, "order_lines.csv", repeat_first_row)


@pytest.mark.parametrize(
    ("seed", "check", "offending_column"),
    [
        (seed_bad_status, "orders_status_accepted", "order_id"),
        (seed_missing_column, "expected_columns_present", "column_name"),
        (seed_repeated_movement, "stock_movements_movement_id_unique_across_deliveries", "unique_field"),
        (seed_duplicate_order, "orders_unique_in_delivery", "order_id"),
        (seed_duplicate_order_line, "order_lines_unique_in_delivery", "line_no"),
    ],
)
def test_seeded_defect_fails_with_keys_and_blocks_only_that_merchant(tmp_path, seed, check, offending_column):
    """A seeded defect fails its check with the offending rows, and blocks its merchant only"""
    data_root = copy_admissible_deliveries(tmp_path / "data")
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
    """A row missing from a loaded table fails completeness"""
    data_root = copy_admissible_deliveries(tmp_path / "data")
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
