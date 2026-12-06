"""Code shared by the test files. They run the pipeline against temporary copies of the data."""

import json
import shutil
from collections.abc import Callable, Sequence
from pathlib import Path

import dagster as dg

from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.project import DATA_ROOT, merchants_partitions
from de_ecommerce_demo.utils import MANIFEST_NAME, file_digest

BLOCKING_DELIVERIES = ("d-20261007T234200Z", "d-20261010T024200Z")  # of m-1002


def copy_deliveries(data_root: Path) -> Path:
    """Copy the source deliveries into a data root, and return the data root"""
    shutil.copytree(DATA_ROOT / "deliveries", data_root / "deliveries")
    return data_root


def copy_admissible_deliveries(data_root: Path) -> Path:
    """Copy the deliveries without those that block a merchant, so that every merchant gets past admission"""
    copy_deliveries(data_root)
    for delivery_id in BLOCKING_DELIVERIES:
        shutil.rmtree(data_root / "deliveries" / "m-1002" / delivery_id)
    return data_root


def digest_files(folder: Path) -> dict[str, str]:
    """Digest of every file below a folder"""
    return {str(path.relative_to(folder)): file_digest(path) for path in sorted(folder.rglob("*")) if path.is_file()}


def run_assets(assets: Sequence, data_root: Path, merchant_id: str) -> tuple[dg.ExecuteInProcessResult, list[str]]:
    """Return the run result and the messages it logged"""
    with dg.DagsterInstance.ephemeral() as instance:
        result = dg.materialize(
            assets,
            partition_key=merchant_id,
            resources={"data_root": DataRoot(path=str(data_root))},
            instance=instance,
            raise_on_error=False,
        )
        messages = [entry.user_message for entry in instance.all_logs(result.run_id)]
    return result, messages


def run_every_merchant(run_pipeline: Callable, data_root: Path) -> dict[str, tuple]:
    """Run each merchant once, check that the deliveries are not modified, and return result and messages"""
    digests_before = digest_files(data_root / "deliveries")
    runs = {merchant: run_pipeline(data_root, merchant) for merchant in merchants_partitions.get_partition_keys()}
    assert digest_files(data_root / "deliveries") == digests_before
    return runs


def edit_delivery_file(delivery_dir: Path, file_name: str, edit: Callable[[list[str]], list[str]]) -> None:
    """Change a file and its manifest entry together, so that the delivery is still admitted"""
    path = delivery_dir / file_name
    lines = edit(path.read_text().splitlines())
    path.write_text("\n".join(lines) + "\n")

    manifest_path = delivery_dir / MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text())
    [entry] = [entry for entry in manifest["files"] if entry["name"] == file_name]
    entry.update(rows=len(lines) - 1, sha256=file_digest(path))
    manifest_path.write_text(json.dumps(manifest))


def replace_in_first_row(old: str, new: str) -> Callable[[list[str]], list[str]]:
    """An edit that replaces a value in the first data row"""
    return lambda lines: [lines[0], lines[1].replace(old, new, 1), *lines[2:]]
