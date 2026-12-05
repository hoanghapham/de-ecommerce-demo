"""Admission: decide per delivery whether it enters the platform."""

import json
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

import dagster as dg

from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.project import merchants_partitions
from de_ecommerce_demo.utils import (
    MANIFEST_NAME,
    DeliveryDecision,
    Manifest,
    decide_delivery_admission,
    find_missing_sequences,
    read_json,
    read_manifest,
)

STEP = "admission"
ALERT_PREFIX = "[ALERT] "
DECISION_FILE = "decision.json"
REJECTION_CHECK = "no_rejected_deliveries"
MAX_RETRIES = 3
SECONDS_BETWEEN_RETRIES = 2


@dataclass(frozen=True)
class AdmissionResult:
    """What admission passes on: the accepted set that is loaded, and what a release records about it"""

    accepted: list[dict]  # delivery_id and the delivery's manifest, ordered by sequence
    rejected: list[dict]  # delivery_id and reasons, duplicates excluded, ordered by delivery_id
    missing_sequences: list[int]

    @property
    def delivery_ids(self) -> list[str]:
        """Ids of the admitted deliveries, ordered by sequence"""
        return [delivery["delivery_id"] for delivery in self.accepted]


def decide_merchant_deliveries(merchant_dir: Path) -> list[DeliveryDecision]:
    """Walk through the list of deliveries of a merchant, and generate the admission decision for each"""
    # Sort deliveries by arrival time
    delivery_dirs = sorted(path for path in merchant_dir.iterdir() if path.is_dir() and not path.name.startswith("."))

    # Build admitted list gradually to compare later deliveries with already-arrived deliveries in the duplicate check
    admitted: dict[str, Manifest] = {}
    decisions = []

    for delivery_dir in delivery_dirs:
        decision = decide_delivery_admission(delivery_dir, admitted)
        if decision.accepted:
            admitted[delivery_dir.name] = read_manifest(delivery_dir)
        decisions.append(decision)
    return decisions


def rebuild_staging(merchant_dir: Path, staging_dir: Path, admitted: list[DeliveryDecision]) -> None:
    """Copy the admitted deliveries to a staging dir, without hidden files

    Parameters
    ----------
    merchant_dir : Path
    staging_dir : Path
    admitted : list[DeliveryDecision]
        List of "admitted" decisions
    """
    shutil.rmtree(staging_dir, ignore_errors=True)
    staging_dir.mkdir(parents=True)
    for decision in admitted:
        source = merchant_dir / decision.delivery_id
        dest = staging_dir / decision.delivery_id
        shutil.copytree(
            source,
            dest,
            ignore=shutil.ignore_patterns(".*"),
        )


def rebuild_rejected(merchant_dir: Path, rejected_dir: Path, rejected: list[DeliveryDecision]) -> None:
    """Copy the rejected deliveries to a rejected dir

    Parameters
    ----------
    merchant_dir : Path
    rejected_dir : Path
    rejected : list[DeliveryDecision]
        List of "rejected" decisions
    """
    shutil.rmtree(rejected_dir, ignore_errors=True)
    rejected_dir.mkdir(parents=True)
    for decision in rejected:
        source = merchant_dir / decision.delivery_id
        dest = rejected_dir / decision.delivery_id
        decision_path = dest / DECISION_FILE
        shutil.copytree(source, dest)
        decision_path.write_text(json.dumps(asdict(decision), indent=2) + "\n")


def log_decision(
    context: dg.AssetExecutionContext,
    decision: DeliveryDecision,
    decision_record_path: str,
) -> None:
    """Log one decision. A rejection that is not a duplicate is an alert."""
    subject = (
        f"merchant={decision.merchant_id} step={STEP} "
        f"delivery={decision.delivery_id} batch_id={decision.batch_id} "
        f"sequence={decision.sequence}"
    )
    reasons = "; ".join(decision.reasons)
    if decision.accepted:
        context.log.info(f"{subject} admitted")
    elif decision.duplicate_of:
        context.log.warning(f"{subject} rejected. Reasons: {reasons}. Record: {decision_record_path}")
    else:
        # TODO: Can add Slack alert here
        context.log.error(f"{ALERT_PREFIX}{subject} rejected: {reasons}. Record: {decision_record_path}")


def check_rejections(context: dg.AssetExecutionContext, rejected: list[dict]) -> dg.AssetCheckResult:
    """Fail if the merchant has a rejected delivery other than a duplicate, which stops the run after admission"""
    merchant_id = context.partition_key
    subject = f"merchant={merchant_id} step={STEP} check={REJECTION_CHECK}"
    metadata = {"merchant_id": merchant_id, "step": STEP, "check": REJECTION_CHECK}
    description = None
    if rejected:
        reasons = "; ".join(f"{d['delivery_id']}: {', '.join(d['reasons'])}" for d in rejected)
        description = f"blocked by rejected deliveries, see data/rejected/{merchant_id}/: {reasons}"
        context.log.error(f"{subject} fail: {description}")
        metadata["failing_rows"] = len(rejected)
        metadata["offending_keys"] = dg.MetadataValue.json([d["delivery_id"] for d in rejected])
    else:
        context.log.info(f"{subject} passed")
    return dg.AssetCheckResult(
        check_name=REJECTION_CHECK,
        passed=not rejected,
        severity=dg.AssetCheckSeverity.ERROR,
        description=description,
        metadata=metadata,
    )


def admit_merchant(context: dg.AssetExecutionContext, data_root: Path) -> dg.MaterializeResult:
    """Main logic for the "admission" asset"""
    merchant_id = context.partition_key
    merchant_dir = data_root / "deliveries" / merchant_id
    staging_dir = data_root / "staging" / merchant_id
    rejected_dir = data_root / "rejected" / merchant_id

    # Generate decisions and filter
    decisions = decide_merchant_deliveries(merchant_dir)
    admitted = sorted((d for d in decisions if d.accepted), key=lambda d: (d.sequence, d.delivery_id))
    rejected = [d for d in decisions if not d.accepted]
    duplicates = [d for d in rejected if d.duplicate_of]

    rebuild_staging(merchant_dir, staging_dir, admitted)
    rebuild_rejected(merchant_dir, rejected_dir, rejected)

    for decision in decisions:
        record = rejected_dir / decision.delivery_id / DECISION_FILE
        log_decision(context, decision, str(record.relative_to(data_root.parent)))

    missing_sequences = find_missing_sequences(decisions)
    if missing_sequences:
        context.log.warning(
            f"merchant={merchant_id} step={STEP} check=sequence_gaps missing sequences: {missing_sequences}"
        )

    context.log.info(
        f"merchant={merchant_id} step={STEP} deliveries={len(decisions)} "
        f"admitted={len(admitted)} rejected={len(rejected)} duplicates={len(duplicates)}"
    )

    result = AdmissionResult(
        accepted=[
            {"delivery_id": d.delivery_id, **read_json(staging_dir / d.delivery_id / MANIFEST_NAME)} for d in admitted
        ],
        rejected=[{"delivery_id": d.delivery_id, "reasons": d.reasons} for d in rejected if not d.duplicate_of],
        missing_sequences=missing_sequences,
    )
    return dg.MaterializeResult(
        value=result,
        check_results=[check_rejections(context, result.rejected)],
        metadata={
            "admitted": len(admitted),
            "rejected": len(rejected),
            "duplicates": len(duplicates),
            "admitted_delivery_ids": dg.MetadataValue.json(result.delivery_ids),
            "rejections": dg.MetadataValue.json({d.delivery_id: d.reasons for d in rejected}),
            "missing_sequences": dg.MetadataValue.json(missing_sequences),
        },
    )


@dg.asset(
    partitions_def=merchants_partitions,
    group_name="admission",
    kinds={"python"},
    check_specs=[dg.AssetCheckSpec(REJECTION_CHECK, asset="admission", blocking=True)],
)
def admission(context: dg.AssetExecutionContext, data_root: DataRoot):
    """The merchant's admitted deliveries, ordered by sequence, and the rejections.

    Admitted deliveries are copied to staging, rejected ones to rejected with their reasons. A rejection
    other than a duplicate fails the check, and nothing downstream runs.
    """
    try:
        return admit_merchant(context, Path(data_root.path))
    except OSError as error:
        failure = f"merchant={context.partition_key} step={STEP} failed: {error}"
        context.log.error(failure)
        if context.retry_number < MAX_RETRIES:
            raise dg.RetryRequested(max_retries=MAX_RETRIES, seconds_to_wait=SECONDS_BETWEEN_RETRIES) from error
        raise dg.Failure(
            description=failure,
            metadata={
                "merchant_id": context.partition_key,
                "step": STEP,
                "check": "file_access",
                "offending_keys": str(error.filename),
            },
        ) from error
