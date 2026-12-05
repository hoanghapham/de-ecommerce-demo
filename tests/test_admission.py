"""Admission over every delivery gives the outcomes listed in ai-journey/plan/working_plan.md.

The pipeline runs against a temporary copy of the data, never the real output.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import dagster as dg
import pytest

from de_ecommerce_demo.defs.admission import ALERT_PREFIX, DECISION_FILE, admission
from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.project import PROJECT_ROOT, merchants_partitions
from tests.helpers import copy_deliveries

DIGEST_MISMATCH = ("m-1002", "d-20261007T234200Z")
WRONG_MERCHANT = ("m-1002", "d-20261010T024200Z")
DUPLICATE = ("m-1001", "d-20261006T013100Z")
LATE_BATCH = ("m-1003", "d-20261007T005300Z")
UNKNOWN_ARTICLE = ("m-1003", "d-20261008T234200Z")
CHANGED_PRICE = ("m-1002", "d-20261006T235300Z")
TRIAGE_DIR = PROJECT_ROOT / "ai-journey" / "triage" / "m-1002-B007"


@dataclass(frozen=True)
class MerchantRun:
    """What the tests read from the admission run of one merchant"""

    succeeded: bool
    rejection_check: dg.AssetCheckEvaluation
    admitted_ids: list[str]
    missing_sequences: list[int]
    alerts: list[str]


@dataclass(frozen=True)
class Outcome:
    """The admission runs of all merchants and the data root they wrote to"""

    data_root: Path
    runs: dict[str, MerchantRun]

    @property
    def admitted(self) -> set[tuple[str, str]]:
        """The admitted deliveries as (merchant, delivery) pairs"""
        return {(merchant, delivery) for merchant, run in self.runs.items() for delivery in run.admitted_ids}

    def folders(self, area: str) -> set[tuple[str, str]]:
        """The delivery folders of an output area as (merchant, delivery) pairs"""
        return {(path.parent.name, path.name) for path in (self.data_root / area).glob("*/*") if path.is_dir()}

    def decision(self, delivery: tuple[str, str]) -> dict:
        """The recorded decision of a rejected delivery"""
        return json.loads((self.data_root / "rejected" / Path(*delivery) / DECISION_FILE).read_text())


def run_admission(data_root: Path, merchant_id: str) -> MerchantRun:
    """Run admission for one merchant"""
    with dg.DagsterInstance.ephemeral() as instance:
        result = dg.materialize(
            [admission],
            partition_key=merchant_id,
            resources={"data_root": DataRoot(path=str(data_root))},
            instance=instance,
            raise_on_error=False,
        )
        messages = [entry.user_message for entry in instance.all_logs(result.run_id)]
    metadata = result.asset_materializations_for_node("admission")[0].metadata
    [rejection_check] = result.get_asset_check_evaluations()
    return MerchantRun(
        succeeded=result.success,
        rejection_check=rejection_check,
        admitted_ids=result.output_for_node("admission").delivery_ids,
        missing_sequences=metadata["missing_sequences"].value,
        alerts=[message for message in messages if message.startswith(ALERT_PREFIX)],
    )


@pytest.fixture(scope="module")
def outcome(tmp_path_factory: pytest.TempPathFactory) -> Outcome:
    """Run admission once for every merchant and share the result between tests"""
    data_root = tmp_path_factory.mktemp("admission") / "data"
    copy_deliveries(data_root)
    runs = {merchant: run_admission(data_root, merchant) for merchant in merchants_partitions.get_partition_keys()}
    return Outcome(data_root, runs)


def test_admits_29_deliveries(outcome):
    """All but the three defective or repeated deliveries are admitted"""
    assert len(outcome.admitted) == 29


def test_rejects_the_three_expected_deliveries(outcome):
    """Exactly the three expected deliveries are rejected"""
    assert outcome.folders("rejected") == {DIGEST_MISMATCH, WRONG_MERCHANT, DUPLICATE}


def test_only_the_redelivery_is_a_duplicate(outcome):
    """Only the repeated delivery is marked as a duplicate"""
    duplicates = {delivery for delivery in outcome.folders("rejected") if outcome.decision(delivery)["duplicate_of"]}
    assert duplicates == {DUPLICATE}


def test_digest_mismatch_names_the_file(outcome):
    """The rejection reason names the file whose digest differs"""
    [reason] = outcome.decision(DIGEST_MISMATCH)["reasons"]
    assert reason.startswith("orders.csv sha256 mismatch")


def test_wrong_merchant_claim_is_the_reason(outcome):
    """The rejection reason names the merchant the manifest claims"""
    [reason] = outcome.decision(WRONG_MERCHANT)["reasons"]
    assert "claims merchant m-1003" in reason


@pytest.mark.parametrize("delivery", [LATE_BATCH, UNKNOWN_ARTICLE, CHANGED_PRICE])
def test_admits_inconvenient_but_valid_delivery(outcome, delivery):
    """Late, unknown-article and changed-price deliveries are admitted"""
    assert delivery in outcome.admitted


def test_orders_late_batch_by_sequence(outcome):
    """A late batch takes its place by sequence, not by upload time"""
    fourth_by_sequence = outcome.runs["m-1003"].admitted_ids[3]
    assert fourth_by_sequence == LATE_BATCH[1]


def test_staging_holds_exactly_the_admitted_deliveries(outcome):
    """Staging holds the admitted deliveries and no others"""
    assert outcome.folders("staging") == outcome.admitted


def test_alerts_once_per_non_duplicate_rejection(outcome):
    """Each rejection other than a duplicate raises one alert"""
    alerts = [alert for run in outcome.runs.values() for alert in run.alerts]
    alerted = [
        (merchant, delivery)
        for alert in alerts
        for merchant, delivery in (DIGEST_MISMATCH, WRONG_MERCHANT)
        if f"merchant={merchant} " in alert and f"delivery={delivery} " in alert
    ]
    assert len(alerts) == 2
    assert sorted(alerted) == [DIGEST_MISMATCH, WRONG_MERCHANT]


def test_the_triage_example_is_kept():
    """The rejected delivery used as the triage example is kept with its decision"""
    assert (TRIAGE_DIR / "data" / DECISION_FILE).is_file()


def test_reports_sequence_gaps(outcome):
    """A missing sequence number is reported for its merchant"""
    gaps = {merchant: run.missing_sequences for merchant, run in outcome.runs.items()}
    assert gaps == {"m-1001": [], "m-1002": [7], "m-1003": []}


def test_rejections_fail_admission_with_every_reason(outcome):
    """A merchant with rejected deliveries fails at admission, with every reason"""
    run = outcome.runs["m-1002"]
    assert not run.succeeded
    assert not run.rejection_check.passed
    assert f"{DIGEST_MISMATCH[1]}: orders.csv sha256 mismatch" in run.rejection_check.description
    assert f"{WRONG_MERCHANT[1]}: manifest claims merchant m-1003" in run.rejection_check.description


@pytest.mark.parametrize("merchant_id", ["m-1001", "m-1003"])
def test_a_duplicate_does_not_fail_admission(outcome, merchant_id):
    """A merchant without rejections, or with only a duplicate, passes admission"""
    assert outcome.runs[merchant_id].succeeded
    assert outcome.runs[merchant_id].rejection_check.passed
