"""Run the pipeline for every merchant in parallel, one process per merchant.

Run with `uv run python scripts/run_pipeline.py`. A failed merchant does not stop the others. The output
ends with an overview of every step per merchant and all rejection alerts. Exits non-zero if any merchant
failed. Runs are kept in DAGSTER_HOME, which defaults to dagster_home/, so that they appear in the UI.
"""

import argparse
import os
import sys
import time
from concurrent.futures import Future, ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import dagster as dg

from de_ecommerce_demo.definitions import defs
from de_ecommerce_demo.defs.admission import ALERT_PREFIX
from de_ecommerce_demo.defs.release import read_latest_version
from de_ecommerce_demo.project import DATA_ROOT, PROJECT_ROOT, ensure_dbt_manifest, merchants_partitions

STEPS = ("admission", "load", "input_checks", "views", "release")


@dataclass
class MerchantReport:
    """What the overview shows about the run of one merchant"""

    merchant_id: str
    succeeded: bool = False
    statuses: dict[str, str] = field(default_factory=lambda: dict.fromkeys(STEPS, "not run"))
    failures: dict[str, str] = field(default_factory=dict)  # reason by step
    release: str = ""
    alerts: list[str] = field(default_factory=list)


def describe_failed_check(check: dg.AssetCheckEvaluation) -> str:
    """The name of a failed check, with its description or else the first of its offending rows"""
    if check.description:
        return f"check {check.check_name}: {check.description}"
    if "offending_keys" not in check.metadata:
        return f"check {check.check_name} could not run"
    rows = check.metadata["offending_keys"].value
    return f"check {check.check_name}: {check.metadata['failing_rows'].value} offending rows, first: {rows[:1]}"


def describe_step_failure(event: dg.DagsterEvent) -> str:
    """The reason a step gave for failing"""
    failure = event.step_failure_data
    if failure.user_failure_data and failure.user_failure_data.description:
        return failure.user_failure_data.description
    return failure.error.message.strip() if failure.error else "no reason recorded"


def report_run(merchant_id: str, result: dg.ExecuteInProcessResult, instance: dg.DagsterInstance) -> MerchantReport:
    """Collect the step statuses, failure reasons, release and alerts of a finished run"""
    report = MerchantReport(merchant_id, succeeded=result.success)

    for event in result.all_events:
        if event.is_step_success:
            report.statuses[event.step_key] = "ok"
        elif event.is_step_failure:
            report.statuses[event.step_key] = "FAILED"
            report.failures[event.step_key] = describe_step_failure(event)

    # failed checks say more than the error of the step they stopped
    failed_checks: dict[str, list[str]] = {}
    for check in result.get_asset_check_evaluations():
        if not check.passed and check.severity == dg.AssetCheckSeverity.ERROR:
            failed_checks.setdefault(check.metadata["step"].value, []).append(describe_failed_check(check))
    for step, descriptions in failed_checks.items():
        report.statuses[step] = "FAILED"
        report.failures[step] = "; ".join(descriptions)

    for materialization in result.asset_materializations_for_node("release"):
        verb = "published" if materialization.metadata["published"].value else "unchanged"
        report.release = f"{verb} {materialization.metadata['version'].value}"

    messages = (entry.user_message for entry in instance.all_logs(result.run_id))
    report.alerts = list(dict.fromkeys(message for message in messages if message.startswith(ALERT_PREFIX)))
    return report


def run_merchant(merchant_id: str, data_root: Path) -> MerchantReport:
    """Run the whole pipeline for one merchant"""
    job = defs().resolve_implicit_global_asset_job_def()
    with dg.DagsterInstance.get() as instance:
        result = job.execute_in_process(
            partition_key=merchant_id,
            instance=instance,
            raise_on_error=False,
            run_config={
                "resources": {"data_root": {"config": {"path": str(data_root)}}},
                "loggers": {"console": {"config": {"log_level": "INFO"}}},
            },
        )
        return report_run(merchant_id, result, instance)


def collect_report(merchant_id: str, run: Future, data_root: Path) -> MerchantReport:
    """The report of a merchant's run, also when the run raised or its process died"""
    try:
        report = run.result()
    except Exception as error:  # whatever goes wrong with one merchant, the others are still reported
        report = MerchantReport(merchant_id, failures={"run": f"{type(error).__name__}: {error}"})

    # In a run that did not release, consumer keeps reading the old version
    if not report.release:
        latest = read_latest_version(data_root / "released" / merchant_id)
        if latest:
            report.release = f"unchanged {latest}"
    return report


def run_every_merchant(data_root: Path) -> list[MerchantReport]:
    """Run all merchants at the same time and return their reports in partition order"""
    # parse the dbt project and create the instance storage once, so that the processes do not race to do it
    ensure_dbt_manifest()
    with dg.DagsterInstance.get():
        pass

    with ProcessPoolExecutor() as pool:
        runs = {m: pool.submit(run_merchant, m, data_root) for m in merchants_partitions.get_partition_keys()}
        return [collect_report(merchant_id, run, data_root) for merchant_id, run in runs.items()]


def format_overview(reports: list[MerchantReport]) -> str:
    """A table of the step statuses per merchant, followed by the reason of every failure"""
    rows = [["merchant", *STEPS, "version"]]
    rows += [[r.merchant_id, *(r.statuses[step] for step in STEPS), r.release or "none"] for r in reports]
    widths = [max(len(row[column]) for row in rows) for column in range(len(rows[0]))]
    lines = ["==================== RUN OVERVIEW ===================="]
    lines += ["  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip() for row in rows]

    failures = [f"  {r.merchant_id} step={step}: {reason}" for r in reports for step, reason in r.failures.items()]
    if failures:
        lines += ["", "Failures:", *failures]
    return "\n".join(lines)


def format_alerts(reports: list[MerchantReport]) -> str:
    """Every rejection alert of the runs, in a marked block"""
    alerts = [alert for report in reports for alert in report.alerts]
    return "\n".join(
        [f"!!!!!!!!!!!!!!!!!!!! REJECTION ALERTS ({len(alerts)}) !!!!!!!!!!!!!!!!!!!!", *(alerts or ["none"])]
    )


def main() -> int:
    """Run every merchant and return the exit code"""
    parser = argparse.ArgumentParser(description="Run the pipeline for every merchant")
    parser.add_argument("--data-root", type=Path, default=DATA_ROOT, help="folder holding deliveries/ and the output")
    data_root = parser.parse_args().data_root.resolve()
    os.environ.setdefault("DAGSTER_HOME", str(PROJECT_ROOT / "dagster_home"))

    started = time.monotonic()
    reports = run_every_merchant(data_root)
    run_time = f"Total run time: {time.monotonic() - started:.1f} s"

    sys.stderr.flush()
    print(f"\n{format_overview(reports)}\n\n{run_time}\n\n{format_alerts(reports)}", flush=True)
    return 0 if all(report.succeeded for report in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
