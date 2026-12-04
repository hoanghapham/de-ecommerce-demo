"""Releases are versioned and repeatable, as described in docs/plan.md.

The pipeline runs against temporary copies of the data and the dbt project, never the real ones.
"""

import json
import shutil
from pathlib import Path

import dagster as dg
import duckdb
import pytest

from de_ecommerce_demo.defs.admission import admission
from de_ecommerce_demo.defs.input_checks import input_checks
from de_ecommerce_demo.defs.load import load
from de_ecommerce_demo.defs.release import LATEST_FILE, RELEASE_MANIFEST_FILE, VIEWS, release
from de_ecommerce_demo.defs.resources import DataRoot
from de_ecommerce_demo.defs.views import views
from de_ecommerce_demo.project import DATA_ROOT, merchants_partitions
from de_ecommerce_demo.utils import file_digest

MERCHANT = "m-1001"
LAST_DELIVERY_NUMBER = -1


def copy_deliveries(data_root: Path) -> Path:
    shutil.copytree(DATA_ROOT / "deliveries", data_root / "deliveries")
    return data_root


def digest_files(folder: Path) -> dict[str, str]:
    return {str(path.relative_to(folder)): file_digest(path) for path in sorted(folder.rglob("*")) if path.is_file()}


def run_pipeline(data_root: Path, merchant_id: str = MERCHANT) -> tuple[dg.ExecuteInProcessResult, list[str]]:
    """Return the run result and the messages it logged"""
    with dg.DagsterInstance.ephemeral() as instance:
        result = dg.materialize(
            [admission, load, input_checks, views, release],
            partition_key=merchant_id,
            resources={"data_root": DataRoot(path=str(data_root))},
            instance=instance,
            raise_on_error=False,
        )
        messages = [entry.user_message for entry in instance.all_logs(result.run_id)]
    return result, messages


def release_metadata(result: dg.ExecuteInProcessResult) -> dict:
    [materialization] = result.asset_materializations_for_node("release")
    return {name: value.value for name, value in materialization.metadata.items()}


def released_dir(data_root: Path, merchant_id: str = MERCHANT) -> Path:
    return data_root / "released" / merchant_id


def latest(data_root: Path, merchant_id: str = MERCHANT) -> str:
    return (released_dir(data_root, merchant_id) / LATEST_FILE).read_text().strip()


def manifest(data_root: Path, version: str, merchant_id: str = MERCHANT) -> dict:
    return json.loads((released_dir(data_root, merchant_id) / version / RELEASE_MANIFEST_FILE).read_text())


def remove_last_delivery(data_root: Path) -> None:
    deliveries = sorted((data_root / "deliveries" / MERCHANT).iterdir())
    shutil.rmtree(deliveries[LAST_DELIVERY_NUMBER])


@pytest.fixture(scope="module")
def first_releases(tmp_path_factory: pytest.TempPathFactory):
    """Publish the first release of every merchant once"""
    data_root = copy_deliveries(tmp_path_factory.mktemp("release") / "data")
    digests_before = digest_files(data_root / "deliveries")
    runs = {merchant: run_pipeline(data_root, merchant)[0] for merchant in merchants_partitions.get_partition_keys()}
    assert digest_files(data_root / "deliveries") == digests_before
    return data_root, runs


@pytest.fixture
def published(first_releases, tmp_path):
    """A data root of its own in which every merchant has its first release"""
    data_root = tmp_path / "data"
    shutil.copytree(first_releases[0], data_root)
    return data_root


@pytest.mark.parametrize("merchant_id", merchants_partitions.get_partition_keys())
def test_first_run_publishes_version_1(first_releases, merchant_id):
    data_root, runs = first_releases
    assert runs[merchant_id].success
    assert latest(data_root, merchant_id) == "v1"
    version_dir = released_dir(data_root, merchant_id) / "v1"
    assert sorted(path.name for path in version_dir.iterdir()) == sorted(
        [RELEASE_MANIFEST_FILE, *(f"{view}.parquet" for view in VIEWS)]
    )
    recorded = manifest(data_root, "v1", merchant_id)
    assert [file["name"] for file in recorded["files"]] == [f"{view}.parquet" for view in VIEWS]
    for file in recorded["files"]:
        [(rows,)] = duckdb.sql(f"SELECT count(*) FROM '{version_dir / file['name']}'").fetchall()
        assert (file["rows"], file["sha256"]) == (rows, file_digest(version_dir / file["name"]))
    assert not (data_root / "work" / merchant_id / runs[merchant_id].run_id).exists()


def test_manifest_records_rejections_and_gaps_without_paths(first_releases):
    data_root, _ = first_releases
    recorded = manifest(data_root, "v1", "m-1002")
    assert [r["delivery_id"] for r in recorded["rejected_deliveries"]] == ["d-20261007T234200Z", "d-20261010T024200Z"]
    assert recorded["missing_sequences"] == [7]
    assert manifest(data_root, "v1", "m-1001")["rejected_deliveries"] == []  # its only rejection is a duplicate
    assert str(data_root) not in json.dumps(recorded)


def test_second_run_publishes_nothing(published):
    before = digest_files(released_dir(published))

    result, messages = run_pipeline(published)

    assert release_metadata(result)["published"] is False
    assert any(f"merchant={MERCHANT} step=release skipped: version=v1" in message for message in messages)
    assert digest_files(released_dir(published)) == before


def test_same_inputs_give_identical_files(first_releases, tmp_path):
    data_root = copy_deliveries(tmp_path / "data")

    assert run_pipeline(data_root)[0].success

    assert digest_files(released_dir(data_root)) == digest_files(released_dir(first_releases[0]))


def test_changed_inputs_publish_a_new_version_and_keep_the_old_one(published):
    first = digest_files(released_dir(published) / "v1")
    remove_last_delivery(published)

    assert run_pipeline(published)[0].success

    assert latest(published) == "v2"
    assert digest_files(released_dir(published) / "v1") == first
    assert manifest(published, "v2")["release_id"] != manifest(published, "v1")["release_id"]
