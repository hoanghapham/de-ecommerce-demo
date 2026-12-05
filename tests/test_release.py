"""Releases are versioned and repeatable, as described in docs/agent_docs/plan.md.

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
from de_ecommerce_demo.defs.views import views
from de_ecommerce_demo.utils import file_digest
from tests.helpers import copy_deliveries, digest_files, run_assets, run_every_merchant

MERCHANT = "m-1001"
BLOCKED_MERCHANT = "m-1002"  # has rejected deliveries
PUBLISHING_MERCHANTS = ("m-1001", "m-1003")
LAST_DELIVERY_NUMBER = -1


def run_pipeline(data_root: Path, merchant_id: str = MERCHANT) -> tuple[dg.ExecuteInProcessResult, list[str]]:
    """Run the whole pipeline, and return the run result and the logged messages"""
    return run_assets([admission, load, input_checks, views, release], data_root, merchant_id)


def release_metadata(result: dg.ExecuteInProcessResult) -> dict:
    """The metadata of the release step of a run"""
    [materialization] = result.asset_materializations_for_node("release")
    return {name: value.value for name, value in materialization.metadata.items()}


def released_dir(data_root: Path, merchant_id: str = MERCHANT) -> Path:
    """The release folder of a merchant"""
    return data_root / "released" / merchant_id


def latest(data_root: Path, merchant_id: str = MERCHANT) -> str:
    """The version that LATEST names"""
    return (released_dir(data_root, merchant_id) / LATEST_FILE).read_text().strip()


def manifest(data_root: Path, version: str, merchant_id: str = MERCHANT) -> dict:
    """The release manifest of a version"""
    return json.loads((released_dir(data_root, merchant_id) / version / RELEASE_MANIFEST_FILE).read_text())


def remove_last_delivery(data_root: Path) -> None:
    """Take the newest delivery out of a data root"""
    deliveries = sorted((data_root / "deliveries" / MERCHANT).iterdir())
    shutil.rmtree(deliveries[LAST_DELIVERY_NUMBER])


@pytest.fixture(scope="module")
def first_releases(tmp_path_factory: pytest.TempPathFactory):
    """Run every merchant once from empty output"""
    data_root = copy_deliveries(tmp_path_factory.mktemp("release") / "data")
    runs = run_every_merchant(run_pipeline, data_root)
    return data_root, {merchant: result for merchant, (result, _) in runs.items()}


@pytest.fixture
def published(first_releases, tmp_path):
    """A data root of its own holding the output of the first run"""
    data_root = tmp_path / "data"
    shutil.copytree(first_releases[0], data_root)
    return data_root


@pytest.mark.parametrize("merchant_id", PUBLISHING_MERCHANTS)
def test_first_run_publishes_version_1(first_releases, merchant_id):
    """The first run publishes a complete version 1"""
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


def test_rejected_deliveries_block_the_release(first_releases):
    """A merchant with rejected deliveries fails at the release, with every reason, and publishes nothing"""
    data_root, runs = first_releases
    result = runs[BLOCKED_MERCHANT]
    assert not result.success
    [failure] = [event.step_failure_data for event in result.all_events if event.is_step_failure]
    description = failure.user_failure_data.description
    assert "d-20261007T234200Z: orders.csv sha256 mismatch" in description
    assert "d-20261010T024200Z: manifest claims merchant m-1003" in description
    assert not released_dir(data_root, BLOCKED_MERCHANT).exists()


def test_manifest_holds_no_local_paths(first_releases):
    """A duplicate does not block, is not listed as rejected, and the manifest holds no local paths"""
    data_root, _ = first_releases
    recorded = manifest(data_root, "v1")
    assert recorded["rejected_deliveries"] == []  # its only rejection is a duplicate
    assert str(data_root) not in json.dumps(recorded)


def test_second_run_publishes_nothing(published):
    """A run over unchanged deliveries publishes no new version"""
    before = digest_files(released_dir(published))

    result, messages = run_pipeline(published)

    assert release_metadata(result)["published"] is False
    assert any(f"merchant={MERCHANT} step=release skipped: version=v1" in message for message in messages)
    assert digest_files(released_dir(published)) == before


def test_same_inputs_give_identical_files(first_releases, tmp_path):
    """Two clean runs write byte-identical releases"""
    data_root = copy_deliveries(tmp_path / "data")

    assert run_pipeline(data_root)[0].success

    assert digest_files(released_dir(data_root)) == digest_files(released_dir(first_releases[0]))


def test_changed_inputs_publish_a_new_version_and_keep_the_old_one(published):
    """Changed deliveries publish version 2 and leave version 1 as it was"""
    first = digest_files(released_dir(published) / "v1")
    remove_last_delivery(published)

    assert run_pipeline(published)[0].success

    assert latest(published) == "v2"
    assert digest_files(released_dir(published) / "v1") == first
    assert manifest(published, "v2")["release_id"] != manifest(published, "v1")["release_id"]
