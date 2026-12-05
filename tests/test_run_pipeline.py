"""The all-merchants command continues past a failed merchant and ends with the overview and the alerts.

It runs against a temporary copy of the data and a temporary DAGSTER_HOME, never the real ones.
"""

import os
import shutil
import subprocess
import sys

import pytest

from de_ecommerce_demo.project import PROJECT_ROOT
from tests.helpers import copy_deliveries, edit_delivery_file, replace_in_first_row

FAILING_MERCHANT = "m-1001"
BLOCKED_MERCHANT = "m-1002"  # has rejected deliveries
FIRST_DELIVERY = "d-20261001T234800Z"
ALERTS_TITLE = "REJECTION ALERTS (2)"


@pytest.fixture(scope="module")
def run_with_a_defect(tmp_path_factory: pytest.TempPathFactory) -> subprocess.CompletedProcess:
    """Run the command once while one merchant has a bad order status"""
    folder = tmp_path_factory.mktemp("run_pipeline")
    copy_deliveries(folder / "data")
    (folder / "home").mkdir()
    shutil.copy(PROJECT_ROOT / "dagster_home" / "dagster.yaml", folder / "home")

    # the altered file needs a matching manifest, or admission would reject the delivery
    delivery = folder / "data" / "deliveries" / FAILING_MERCHANT / FIRST_DELIVERY
    edit_delivery_file(delivery, "orders.csv", replace_in_first_row(",paid,", ",PAID,"))

    return subprocess.run(
        [sys.executable, PROJECT_ROOT / "scripts" / "run_pipeline.py", "--data-root", folder / "data"],
        env={**os.environ, "DAGSTER_HOME": str(folder / "home")},
        capture_output=True,
        text=True,
    )


def overview_row(output: str, merchant_id: str) -> list[str]:
    """The cells of a merchant's row in the run overview"""
    overview = output.split("RUN OVERVIEW")[1]
    [row] = [line for line in overview.splitlines() if line.startswith(f"{merchant_id} ")]
    return row.replace("not run", "not_run").split()[1:]


def test_exits_non_zero(run_with_a_defect):
    """A failed merchant makes the command fail"""
    assert run_with_a_defect.returncode == 1


def test_overview_shows_the_failed_step_and_reason(run_with_a_defect):
    """The overview names the failed step and its reason"""
    output = run_with_a_defect.stdout
    assert overview_row(output, FAILING_MERCHANT) == ["ok", "ok", "FAILED", "not_run", "not_run", "none"]
    assert f"{FAILING_MERCHANT} step=input_checks: check orders_status_accepted: 1 offending rows" in output


def test_other_merchants_finish(run_with_a_defect):
    """A merchant publishes although others failed"""
    assert overview_row(run_with_a_defect.stdout, "m-1003") == ["ok"] * 5 + ["published", "v1"]


def test_overview_shows_the_rejections_that_fail_admission(run_with_a_defect):
    """The overview names the failed admission and the rejected deliveries with their reasons"""
    output = run_with_a_defect.stdout
    assert overview_row(output, BLOCKED_MERCHANT) == ["FAILED"] + ["not_run"] * 4 + ["none"]
    [reason] = [line for line in output.splitlines() if line.startswith(f"  {BLOCKED_MERCHANT} step=admission:")]
    assert "d-20261007T234200Z: orders.csv sha256 mismatch" in reason
    assert "d-20261010T024200Z: manifest claims merchant m-1003" in reason


def test_output_ends_with_the_two_rejection_alerts(run_with_a_defect):
    """The output ends with the rejection alerts"""
    block = run_with_a_defect.stdout.split(ALERTS_TITLE)[1].strip().splitlines()[1:]
    assert [line.split("delivery=")[1].split()[0] for line in block] == ["d-20261007T234200Z", "d-20261010T024200Z"]
