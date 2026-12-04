"""The views give the results expected in docs/plan.md on the full delivered data.

The pipeline runs against a temporary copy of the data, never the real output.
"""

import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import dagster as dg
import duckdb
import pytest

from de_ecommerce_demo.defs.admission import admission
from de_ecommerce_demo.defs.input_checks import input_checks
from de_ecommerce_demo.defs.load import load
from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.defs.views import EXCEPTIONS_FILE, views
from de_ecommerce_demo.project import DATA_ROOT, merchants_partitions
from de_ecommerce_demo.utils import file_digest

VIEW_NAMES = ("daily_revenue", "article_performance", "stock_on_hand")


def digest_files(folder: Path) -> dict[str, str]:
    return {str(path.relative_to(folder)): file_digest(path) for path in sorted(folder.rglob("*")) if path.is_file()}


def run_pipeline(data_root: Path, merchant_id: str) -> tuple[dg.ExecuteInProcessResult, list[str]]:
    """Return the run result and the messages it logged"""
    with dg.DagsterInstance.ephemeral() as instance:
        result = dg.materialize(
            [admission, load, input_checks, views],
            partition_key=merchant_id,
            resources={"data_root": DataRoot(path=str(data_root))},
            instance=instance,
            raise_on_error=False,
        )
        messages = [entry.user_message for entry in instance.all_logs(result.run_id)]
    return result, messages


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory: pytest.TempPathFactory):
    """Run every merchant over the delivered data once"""
    data_root = tmp_path_factory.mktemp("views") / "data"
    shutil.copytree(DATA_ROOT / "deliveries", data_root / "deliveries")
    digests_before = digest_files(data_root / "deliveries")
    runs = {merchant: run_pipeline(data_root, merchant) for merchant in merchants_partitions.get_partition_keys()}
    assert digest_files(data_root / "deliveries") == digests_before
    return data_root, runs


def query(pipeline, merchant_id: str, sql: str) -> list[tuple]:
    data_root, runs = pipeline
    database = data_root / "work" / merchant_id / runs[merchant_id][0].run_id / "pipeline.duckdb"
    with duckdb.connect(database, read_only=True) as connection:
        return connection.execute(sql).fetchall()


def exceptions_lines(pipeline, merchant_id: str) -> list[str]:
    return (pipeline[0] / "exceptions" / merchant_id / EXCEPTIONS_FILE).read_text().splitlines()


@pytest.mark.parametrize("merchant_id", merchants_partitions.get_partition_keys())
def test_the_three_views_build(pipeline, merchant_id):
    assert pipeline[1][merchant_id][0].success
    for view in VIEW_NAMES:
        [(rows, merchants)] = query(pipeline, merchant_id, f"SELECT count(*), list(DISTINCT merchant_id) FROM {view}")
        assert rows > 0
        assert merchants == [merchant_id]


def test_cancelled_order_is_not_counted(pipeline):
    [(status, order_date)] = query(
        pipeline,
        "m-1002",
        "SELECT DISTINCT status, order_date FROM resolved_order_lines WHERE order_id = 'm-1002-O00061'",
    )
    assert status == "cancelled"
    # the day's revenue is exactly that of its paid and shipped orders, without this one
    [(difference,)] = query(
        pipeline,
        "m-1002",
        f"""SELECT (SELECT net_revenue FROM daily_revenue WHERE order_date = DATE '{order_date}')
        - (SELECT sum(qty * unit_price_net) FROM resolved_order_lines
           WHERE order_date = DATE '{order_date}' AND status IN ('paid', 'shipped') AND order_id <> 'm-1002-O00061')""",
    )
    assert difference == 0


def test_unknown_article_is_kept_and_flagged(pipeline):
    rows = query(
        pipeline,
        "m-1003",
        "SELECT quantity_sold, net_revenue, net_margin, is_known_article FROM article_performance "
        "WHERE sku = 'SKU-9999'",
    )
    assert rows == [(1, Decimal("10.00"), Decimal("5.00"), False)]


def test_exceptions_file_lists_the_unknown_line(pipeline):
    header, *lines = exceptions_lines(pipeline, "m-1003")
    assert header == "delivery_id,order_id,line_no,sku,qty,unit_price_net,unit_cost_net,status,order_date"
    [line] = lines
    delivery_id, order_id, _, sku, *_ = line.split(",")
    assert (delivery_id, order_id, sku) == ("d-20261008T234200Z", "m-1003-O00064", "SKU-9999")
    assert exceptions_lines(pipeline, "m-1001") == [header]


def test_unknown_article_line_is_logged_as_a_warning(pipeline):
    messages = pipeline[1]["m-1003"][1]
    assert any("merchant=m-1003 step=views check=unknown_article_lines lines=1 share=" in m for m in messages)


def test_resent_order_is_counted_once(pipeline):
    assert query(
        pipeline,
        "m-1003",
        "SELECT sum(qty * unit_price_net) FROM resolved_order_lines WHERE order_id = 'm-1003-O00007'",
    ) == [(Decimal("538.90"),)]
    rows = query(
        pipeline,
        "m-1003",
        "SELECT order_date, order_count, net_revenue, net_margin FROM daily_revenue WHERE order_date = '2026-10-01'",
    )
    assert rows == [(date(2026, 10, 1), 6, Decimal("1828.27"), Decimal("1084.07"))]


def test_rerun_leaves_the_exceptions_file_identical(pipeline):
    data_root = pipeline[0]
    folder = data_root / "exceptions" / "m-1003"
    before = digest_files(folder)
    assert run_pipeline(data_root, "m-1003")[0].success
    assert digest_files(folder) == before


def test_failed_input_check_blocks_the_views(tmp_path):
    data_root = tmp_path / "data"
    shutil.copytree(DATA_ROOT / "deliveries", data_root / "deliveries")
    # an altered file without a new manifest would be rejected at admission, so alter both
    delivery = data_root / "deliveries" / "m-1002" / "d-20261001T233900Z"
    orders, manifest = delivery / "orders.csv", delivery / "manifest.json"
    old_digest = file_digest(orders)
    orders.write_text(orders.read_text().replace(",paid,", ",PAID,", 1))
    manifest.write_text(manifest.read_text().replace(old_digest, file_digest(orders)))

    result, _ = run_pipeline(data_root, "m-1002")

    assert not result.success
    assert not result.asset_materializations_for_node("views")
    assert not (data_root / "exceptions" / "m-1002").exists()
