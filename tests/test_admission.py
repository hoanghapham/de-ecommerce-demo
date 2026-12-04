"""Admission over every delivery gives the outcomes listed in docs/plan.md.

The pipeline runs against a temporary copy of the data, never the real output.
"""

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import dagster as dg
import pytest

from de_ecommerce_demo.defs.admission import DECISION_FILE, admission
from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.project import DATA_ROOT, PROJECT_ROOT, merchants_partitions
from de_ecommerce_demo.utils import file_digest

DIGEST_MISMATCH = ("m-1002", "d-20261007T234200Z")
WRONG_MERCHANT = ("m-1002", "d-20261010T024200Z")
DUPLICATE = ("m-1001", "d-20261006T013100Z")
LATE_BATCH = ("m-1003", "d-20261007T005300Z")
UNKNOWN_ARTICLE = ("m-1003", "d-20261008T234200Z")
CHANGED_PRICE = ("m-1002", "d-20261006T235300Z")
TRIAGE_DIR = PROJECT_ROOT / "ai-journey" / "triage" / "m-1002-B007"


@dataclass(frozen=True)
class MerchantRun:
    admitted_ids: list[str]
    missing_sequences: list[int]
    alerts: list[str]


@dataclass(frozen=True)
class Outcome:
    data_root: Path
    runs: dict[str, MerchantRun]
    digests_before: dict[str, str]

    @property
    def admitted(self) -> set[tuple[str, str]]:
        return {
            (merchant, delivery)
            for merchant, run in self.runs.items()
            for delivery in run.admitted_ids
        }

    def folders(self, area: str) -> set[tuple[str, str]]:
        return {
            (path.parent.name, path.name)
            for path in (self.data_root / area).glob("*/*")
            if path.is_dir()
        }

    def decision(self, delivery: tuple[str, str]) -> dict:
        return json.loads(
            (self.data_root / "rejected" / Path(*delivery) / DECISION_FILE).read_text()
        )


def digest_files(folder: Path) -> dict[str, str]:
    return {
        str(path.relative_to(folder)): file_digest(path)
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def run_admission(data_root: Path, merchant_id: str) -> MerchantRun:
    with dg.DagsterInstance.ephemeral() as instance:
        result = dg.materialize(
            [admission],
            partition_key=merchant_id,
            resources={"data_root": DataRoot(path=str(data_root))},
            instance=instance,
        )
        messages = [entry.user_message for entry in instance.all_logs(result.run_id)]
    metadata = result.asset_materializations_for_node("admission")[0].metadata
    return MerchantRun(
        admitted_ids=result.output_for_node("admission"),
        missing_sequences=metadata["missing_sequences"].value,
        alerts=[message for message in messages if message.startswith("[ALERT] ")],
    )


@pytest.fixture(scope="module")
def outcome(tmp_path_factory: pytest.TempPathFactory) -> Outcome:
    """Run admission once for every merchant and share the result between tests"""
    data_root = tmp_path_factory.mktemp("admission") / "data"
    shutil.copytree(DATA_ROOT / "deliveries", data_root / "deliveries")
    digests_before = digest_files(data_root / "deliveries")
    runs = {
        merchant: run_admission(data_root, merchant)
        for merchant in merchants_partitions.get_partition_keys()
    }
    return Outcome(data_root, runs, digests_before)


def test_admits_29_deliveries(outcome):
    assert len(outcome.admitted) == 29


def test_rejects_the_three_expected_deliveries(outcome):
    assert outcome.folders("rejected") == {DIGEST_MISMATCH, WRONG_MERCHANT, DUPLICATE}


def test_only_the_redelivery_is_a_duplicate(outcome):
    duplicates = {
        delivery
        for delivery in outcome.folders("rejected")
        if outcome.decision(delivery)["duplicate_of"]
    }
    assert duplicates == {DUPLICATE}


def test_digest_mismatch_names_the_file(outcome):
    [reason] = outcome.decision(DIGEST_MISMATCH)["reasons"]
    assert reason.startswith("orders.csv sha256 mismatch")


def test_wrong_merchant_claim_is_the_reason(outcome):
    [reason] = outcome.decision(WRONG_MERCHANT)["reasons"]
    assert "claims merchant m-1003" in reason


@pytest.mark.parametrize("delivery", [LATE_BATCH, UNKNOWN_ARTICLE, CHANGED_PRICE])
def test_admits_inconvenient_but_valid_delivery(outcome, delivery):
    assert delivery in outcome.admitted


def test_orders_late_batch_by_sequence(outcome):
    fourth_by_sequence = outcome.runs["m-1003"].admitted_ids[3]
    assert fourth_by_sequence == LATE_BATCH[1]


def test_staging_holds_exactly_the_admitted_deliveries(outcome):
    assert outcome.folders("staging") == outcome.admitted


def test_alerts_once_per_non_duplicate_rejection(outcome):
    alerts = [alert for run in outcome.runs.values() for alert in run.alerts]
    alerted = [
        (merchant, delivery)
        for alert in alerts
        for merchant, delivery in (DIGEST_MISMATCH, WRONG_MERCHANT)
        if f"merchant={merchant} " in alert and f"delivery={delivery} " in alert
    ]
    assert len(alerts) == 2
    assert sorted(alerted) == [DIGEST_MISMATCH, WRONG_MERCHANT]


def test_reports_sequence_gaps(outcome):
    gaps = {merchant: run.missing_sequences for merchant, run in outcome.runs.items()}
    assert gaps == {"m-1001": [], "m-1002": [7], "m-1003": []}


def test_deliveries_are_not_modified(outcome):
    assert digest_files(outcome.data_root / "deliveries") == outcome.digests_before
