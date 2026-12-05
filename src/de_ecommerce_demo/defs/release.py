"""Release: publish the checked views of one merchant as a new version of Parquet files.

A release folder is laid out as released/<merchant_id>/v<number>/, and released/<merchant_id>/LATEST
names the version consumers should read.
"""

import hashlib
import json
import os
import re
import shutil
from pathlib import Path

import dagster as dg
import duckdb

from de_ecommerce_demo.defs.admission import AdmissionResult, admission
from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.project import DUCKDB_FILE, merchant_work_dir, merchants_partitions
from de_ecommerce_demo.utils import file_digest, read_json

STEP = "release"

# Raise this when a change to the pipeline should publish a new release of unchanged inputs
PIPELINE_VERSION = "3"
LATEST_FILE = "LATEST"
RELEASE_MANIFEST_FILE = "release_manifest.json"
VERSION_FOLDER = re.compile(r"v(\d+)")

# per view: the key that orders it, and the columns whose totals must survive the export
VIEWS = {
    "daily_revenue": ("order_date", ("order_count", "net_revenue", "net_margin")),
    "article_performance": ("sku", ("quantity_sold", "net_revenue", "net_margin")),
    "stock_on_hand": ("sku", ("qty_on_hand",)),
}
MAX_RETRIES = 3
SECONDS_BETWEEN_RETRIES = 2


def derive_release_id(admitted: AdmissionResult) -> str:
    """Hash of everything that decides the content of a release"""
    identity = {
        "pipeline_version": PIPELINE_VERSION,
        "accepted": sorted(
            (delivery["batch_id"], file["sha256"]) for delivery in admitted.accepted for file in delivery["files"]
        ),
        "rejected": admitted.rejected,
        "missing_sequences": admitted.missing_sequences,
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def read_latest_version(merchant_dir: Path) -> str | None:
    """Name of the published version folder, or None before the first release"""
    latest = merchant_dir / LATEST_FILE
    return latest.read_text().strip() if latest.is_file() else None


def read_release_id(version_dir: Path) -> str:
    """The release_id recorded in a version folder"""
    return read_json(version_dir / RELEASE_MANIFEST_FILE)["release_id"]


def list_version_numbers(merchant_dir: Path) -> list[int]:
    """Numbers of the existing version folders, in ascending order"""
    matches = (VERSION_FOLDER.fullmatch(path.name) for path in merchant_dir.iterdir() if path.is_dir())
    return sorted(int(match[1]) for match in matches if match)


def export_view(connection: duckdb.DuckDBPyConnection, view: str, folder: Path) -> dict:
    """Write one view to Parquet, verify the file against the view, and return its manifest entry"""
    key, total_columns = VIEWS[view]
    merchant_id = folder.parent.name
    path = folder / f"{view}.parquet"
    connection.sql(f"SELECT * FROM {view} ORDER BY {key}").write_parquet(str(path))

    totals = "count(*), " + ", ".join(f"sum({column})" for column in total_columns)
    expected = connection.execute(f"SELECT {totals} FROM {view}").fetchall()[0]
    written = connection.execute(f"SELECT {totals} FROM read_parquet(?)", [str(path)]).fetchall()[0]
    if written != expected:
        raise dg.Failure(
            description=f"merchant={merchant_id} step={STEP} {path.name} differs from the view: "
            f"rows and totals {written}, view {expected}",
            metadata={
                "merchant_id": merchant_id,
                "step": STEP,
                "check": "parquet_matches_view",
                "offending_keys": view,
            },
        )

    return {"name": path.name, "rows": expected[0], "sha256": file_digest(path)}


def write_release(work_dir: Path, folder: Path, release_id: str, admitted: AdmissionResult) -> dict[str, int]:
    """Write the Parquet files and the release manifest into a folder, and return the row count per file"""
    folder.mkdir()
    with duckdb.connect(work_dir / DUCKDB_FILE, read_only=True) as connection:
        files = [export_view(connection, view, folder) for view in VIEWS]
    manifest = {
        "release_id": release_id,
        "pipeline_version": PIPELINE_VERSION,
        "files": files,
        "accepted_deliveries": admitted.accepted,
        "rejected_deliveries": admitted.rejected,
        "missing_sequences": admitted.missing_sequences,
    }
    (folder / RELEASE_MANIFEST_FILE).write_text(json.dumps(manifest, indent=2) + "\n")
    return {file["name"]: file["rows"] for file in files}


def move_to_next_version(merchant_dir: Path, finished_dir: Path) -> str:
    """Atomically rename a finished folder to the next version number, and return its name"""
    version = f"v{max(list_version_numbers(merchant_dir), default=0) + 1}"
    target = merchant_dir / version
    if target.exists():
        raise FileExistsError(f"version folder already exists: {target}")
    os.replace(finished_dir, target)
    return version


def point_latest_at(merchant_dir: Path, version: str) -> None:
    """Atomically make a version the one consumers read"""
    unfinished = merchant_dir / f"{LATEST_FILE}.tmp"
    unfinished.write_text(f"{version}\n")
    os.replace(unfinished, merchant_dir / LATEST_FILE)


def publish_merchant(
    context: dg.AssetExecutionContext, data_root: Path, admitted: AdmissionResult
) -> dg.MaterializeResult:
    """Publish a new version of the merchant's views, unless the published one has the same release_id"""
    merchant_id = context.partition_key
    subject = f"merchant={merchant_id} step={STEP}"
    work_dir = merchant_work_dir(data_root, merchant_id, context.run.run_id)

    if not (work_dir / DUCKDB_FILE).is_file():
        failure = f"{subject} has no database: run the whole pipeline in one run"
        raise dg.Failure(description=failure, metadata={"merchant_id": merchant_id, "step": STEP})

    # Duplicates are not listed in admitted.rejected, so they do not block
    if admitted.rejected:
        reasons = "; ".join(f"{d['delivery_id']}: {', '.join(d['reasons'])}" for d in admitted.rejected)
        failure = f"{subject} blocked by rejected deliveries, see data/rejected/{merchant_id}/: {reasons}"
        context.log.error(failure)
        raise dg.Failure(
            description=failure,
            metadata={
                "merchant_id": merchant_id,
                "step": STEP,
                "check": "no_rejected_deliveries",
                "offending_keys": ", ".join(d["delivery_id"] for d in admitted.rejected),
            },
        )

    merchant_dir = data_root / "released" / merchant_id
    merchant_dir.mkdir(parents=True, exist_ok=True)

    # Remove leftover temp folders
    for leftover in merchant_dir.glob(".tmp-*"):
        shutil.rmtree(leftover)

    current_release_id = derive_release_id(admitted)
    latest = read_latest_version(merchant_dir)

    # Current release needs to be published if there's no released version yet,
    # or if the current_release_id is different from the latest one
    needs_publish = (latest is None) or (current_release_id != read_release_id(merchant_dir / latest))

    if needs_publish:
        unfinished = merchant_dir / f".tmp-{context.run.run_id}"
        row_counts = write_release(work_dir, unfinished, current_release_id, admitted)
        version = move_to_next_version(merchant_dir, unfinished)
        try:
            point_latest_at(merchant_dir, version)
        except OSError:
            # If OSError, LATEST does not point to this version -> no consumer reads it
            shutil.rmtree(merchant_dir / version)
            raise
        context.log.info(f"{subject} published version={version} release_id={current_release_id} rows={row_counts}")
    else:
        version = latest
        context.log.info(f"{subject} skipped: version={version} already has release_id={current_release_id}")

    shutil.rmtree(work_dir)
    return dg.MaterializeResult(
        metadata={
            "release_id": current_release_id,
            "version": version,
            "published": needs_publish,
            "folder": dg.MetadataValue.path(str(merchant_dir / version)),
        }
    )


@dg.asset(
    partitions_def=merchants_partitions,
    group_name="release",
    kinds={"parquet"},
    ins={"admitted": dg.AssetIn(admission.key)},
    deps=[dg.AssetKey(view) for view in VIEWS],
    # one release at a time, so that two runs cannot race on the version number or LATEST
    pool=STEP,
)
def release(context: dg.AssetExecutionContext, data_root: DataRoot, admitted: AdmissionResult) -> dg.MaterializeResult:
    """The merchant's published views as a versioned folder of Parquet files"""
    try:
        return publish_merchant(context, Path(data_root.path), admitted)
    except (OSError, duckdb.IOException) as error:
        failure = f"merchant={context.partition_key} step={STEP} failed: {error}"
        context.log.error(failure)
        if context.retry_number < MAX_RETRIES:
            raise dg.RetryRequested(max_retries=MAX_RETRIES, seconds_to_wait=SECONDS_BETWEEN_RETRIES) from error
        raise dg.Failure(
            description=failure,
            metadata={"merchant_id": context.partition_key, "step": STEP, "check": "file_or_database_access"},
        ) from error
    except dg.Failure as error:
        context.log.error(error.description)
        raise
    except duckdb.Error as error:
        failure = f"merchant={context.partition_key} step={STEP} failed: {error}"
        context.log.error(failure)
        raise dg.Failure(
            description=failure,
            metadata={"merchant_id": context.partition_key, "step": STEP, "check": "write_release"},
        ) from error
