"""The views and their checks give the results expected in docs/agent_docs/plan.md, and the checks catch altered views.

The pipeline runs against temporary copies of the data and the dbt project, never the real ones.
"""

import shutil
from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path

import dagster as dg
import duckdb
import pytest
from dagster_dbt import DbtCliResource

from de_ecommerce_demo.defs import views as views_module
from de_ecommerce_demo.defs.admission import admission
from de_ecommerce_demo.defs.input_checks import (
    TESTS as INPUT_TESTS,
    input_checks,
)
from de_ecommerce_demo.defs.load import load
from de_ecommerce_demo.defs.views import EXCEPTIONS_FILE, views
from de_ecommerce_demo.project import DBT_PROJECT_DIR, DUCKDB_FILE, ensure_dbt_manifest, merchants_partitions
from de_ecommerce_demo.utils import read_json
from tests.helpers import copy_admissible_deliveries, digest_files, run_assets, run_every_merchant

VIEW_NAMES = ("daily_revenue", "article_performance", "stock_on_hand")
VIEW_TESTS = {
    node["name"]
    for node in read_json(ensure_dbt_manifest())["nodes"].values()
    if node["resource_type"] == "test" and node["name"] not in {test["name"] for test in INPUT_TESTS.values()}
}


@dg.asset(partitions_def=merchants_partitions, deps=list(views.keys))
def after_view_checks() -> None:
    """Stands in for the release, which a failed view check must block"""


run_pipeline = partial(run_assets, [admission, load, input_checks, views, after_view_checks])


def view_checks(result: dg.ExecuteInProcessResult) -> dict[str, dg.AssetCheckEvaluation]:
    """The checks on the views of a run, by name"""
    return {
        check.check_name: check
        for check in result.get_asset_check_evaluations()
        if check.asset_key not in (admission.key, load.key)
    }


def reached_release(result: dg.ExecuteInProcessResult) -> bool:
    """Whether a run got past the view checks"""
    return bool(result.asset_materializations_for_node("after_view_checks"))


def copy_dbt_project(folder: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Copy the dbt project and let the views step run the copy"""
    shutil.copytree(DBT_PROJECT_DIR, folder, ignore=shutil.ignore_patterns("target", "logs"))
    monkeypatch.setattr(views_module, "dbt", DbtCliResource(project_dir=str(folder)))
    return folder


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory: pytest.TempPathFactory):
    """Run every merchant once over the delivered data, without the deliveries that block admission"""
    data_root = copy_admissible_deliveries(tmp_path_factory.mktemp("views") / "data")
    return data_root, run_every_merchant(run_pipeline, data_root)


def query(pipeline, merchant_id: str, sql: str) -> list[tuple]:
    """Query the database of a merchant's first run"""
    data_root, runs = pipeline
    database = data_root / "work" / merchant_id / runs[merchant_id][0].run_id / DUCKDB_FILE
    with duckdb.connect(database, read_only=True) as connection:
        return connection.execute(sql).fetchall()


def exceptions_lines(pipeline, merchant_id: str) -> list[str]:
    """The lines of a merchant's exceptions file"""
    return (pipeline[0] / "exceptions" / merchant_id / EXCEPTIONS_FILE).read_text().splitlines()


@pytest.mark.parametrize("merchant_id", merchants_partitions.get_partition_keys())
def test_the_three_views_build_and_pass_every_check(pipeline, merchant_id):
    """The views build per merchant, and no check blocks"""
    result = pipeline[1][merchant_id][0]
    assert result.success
    assert set(view_checks(result)) == VIEW_TESTS
    assert reached_release(result)
    for view in VIEW_NAMES:
        [(rows, merchants)] = query(pipeline, merchant_id, f"SELECT count(*), list(DISTINCT merchant_id) FROM {view}")
        assert rows > 0
        assert merchants == [merchant_id]


def test_cancelled_order_is_not_counted(pipeline):
    """A cancelled order adds nothing to the daily revenue"""
    [(status, order_date)] = query(
        pipeline,
        "m-1002",
        "SELECT DISTINCT status, order_date FROM resolved_order_lines WHERE order_id = 'm-1002-O00061'",
    )
    assert status == "cancelled"
    # the day's revenue is exactly that of its open, paid and shipped orders, without this one
    [(difference,)] = query(
        pipeline,
        "m-1002",
        f"""SELECT (SELECT net_revenue FROM daily_revenue WHERE order_date = DATE '{order_date}')
        - (SELECT sum(qty * unit_price_net) FROM resolved_order_lines
           WHERE order_date = DATE '{order_date}' AND status IN ('open', 'paid', 'shipped') AND order_id <> 'm-1002-O00061')""",
    )
    assert difference == 0


def test_unknown_article_is_kept_and_flagged(pipeline):
    """A sale of an unknown article stays in the views, flagged"""
    rows = query(
        pipeline,
        "m-1003",
        "SELECT quantity_sold, net_revenue, net_margin, is_known_article FROM article_performance "
        "WHERE sku = 'SKU-9999'",
    )
    assert rows == [(1, Decimal("10.00"), Decimal("5.00"), False)]


def test_exceptions_file_lists_the_unknown_line(pipeline):
    """The exceptions file lists the line of the unknown article"""
    header, *lines = exceptions_lines(pipeline, "m-1003")
    assert header == "delivery_id,order_id,line_no,sku,qty,unit_price_net,unit_cost_net,status,order_date"
    [line] = lines
    delivery_id, order_id, _, sku, *_ = line.split(",")
    assert (delivery_id, order_id, sku) == ("d-20261008T234200Z", "m-1003-O00064", "SKU-9999")
    assert exceptions_lines(pipeline, "m-1001") == [header]


def test_unknown_article_line_is_logged_as_a_warning(pipeline):
    """The unknown article line is logged as a warning"""
    messages = pipeline[1]["m-1003"][1]
    assert any("merchant=m-1003 step=views check=unknown_article_lines lines=1 share=" in m for m in messages)


def test_resent_order_is_counted_once(pipeline):
    """An order delivered twice is counted once, in its latest state"""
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
    assert rows == [(date(2026, 10, 1), 7, Decimal("2216.63"), Decimal("1280.43"))]


def test_rerun_leaves_the_exceptions_file_identical(pipeline):
    """A second run writes the same exceptions file"""
    data_root = pipeline[0]
    folder = data_root / "exceptions" / "m-1003"
    before = digest_files(folder)
    assert run_pipeline(data_root, "m-1003")[0].success
    assert digest_files(folder) == before


def test_the_unknown_article_gives_the_only_warnings(pipeline):
    """The only view warnings concern the unknown article"""
    failed = {
        (merchant, name): check
        for merchant, (result, _) in pipeline[1].items()
        for name, check in view_checks(result).items()
        if not check.passed
    }
    assert set(failed) == {("m-1003", "unknown_article_lines"), ("m-1003", "lines_match_sale_movements")}
    for check in failed.values():
        assert check.severity == dg.AssetCheckSeverity.WARN
        assert [row["sku"] for row in check.metadata["offending_keys"].value] == ["SKU-9999"]


@pytest.mark.parametrize(
    ("model", "original", "altered", "check"),
    [
        (
            "daily_revenue",
            "sum(line_revenue_net) as net_revenue",
            "sum(line_revenue_net) + 0.01 as net_revenue",
            "revenue_and_margin_match_deliveries",
        ),
        (
            "stock_on_hand",
            "    merchant_id,\n",
            "    'm-1001' as merchant_id,\n",
            "stock_on_hand_only_this_merchant",
        ),
    ],
)
def test_altered_view_fails_the_run_with_keys(tmp_path, monkeypatch, model, original, altered, check):
    """A wrong view fails its check and stops the run"""
    project = copy_dbt_project(tmp_path / "dbt", monkeypatch)
    sql_path = project / "models" / f"{model}.sql"
    sql = sql_path.read_text()
    assert original in sql
    sql_path.write_text(sql.replace(original, altered))

    result, messages = run_pipeline(copy_admissible_deliveries(tmp_path / "data"), "m-1002")

    failure = view_checks(result)[check]
    assert failure.severity == dg.AssetCheckSeverity.ERROR
    assert failure.metadata["offending_keys"].value
    assert any(f"merchant=m-1002 step=views check={check} fail" in message for message in messages)
    assert not result.success
    assert not reached_release(result)


def test_too_many_unknown_articles_stop_the_run_after_the_exceptions_file(tmp_path, monkeypatch):
    """Above the allowed share of unknown lines the run stops, with the exceptions file written"""
    project = copy_dbt_project(tmp_path / "dbt", monkeypatch)
    settings = project / "dbt_project.yml"
    settings.write_text(settings.read_text().replace("unknown_sku_error_share: 0.01", "unknown_sku_error_share: 0.001"))
    data_root = copy_admissible_deliveries(tmp_path / "data")

    # the delivered unknown line is 0.54% of the lines of m-1003
    result, _ = run_pipeline(data_root, "m-1003")

    assert view_checks(result)["unknown_article_share"].severity == dg.AssetCheckSeverity.ERROR
    assert not view_checks(result)["unknown_article_share"].passed
    assert not reached_release(result)
    assert "SKU-9999" in (data_root / "exceptions" / "m-1003" / EXCEPTIONS_FILE).read_text()
