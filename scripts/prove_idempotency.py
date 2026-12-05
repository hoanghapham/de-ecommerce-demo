"""Idempotency proof: the releases depend only on which deliveries exist, not on how or how often they are run.

Run with `uv run python scripts/prove_idempotency.py`. Everything happens under data/work/proof/, which is
rebuilt on every start. Prints one PASS or FAIL line per proof and exits non-zero if any proof failed.

What the proofs show (m-1002 has rejected deliveries and must publish nothing in any run):
- A second run publishes nothing.
- Shuffled folder listing and load order, from empty output, give the same release_id and view rows.
- Removing a duplicate delivery changes nothing.
- A merchant whose release fails publishes nothing while the others publish.
- A release that fails halfway leaves LATEST and every published file unchanged.
"""

import json
import os
import random
import shutil
import sys
import warnings
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

import dagster as dg
import duckdb

# the input checks use a preview feature of Dagster; the filter has to be set before they are imported
warnings.filterwarnings("ignore", message="Specifying a partitions_def on an AssetCheckSpec")

from de_ecommerce_demo.defs import (  # noqa: E402
    load as load_module,
    release as release_module,
)
from de_ecommerce_demo.defs.admission import admission  # noqa: E402
from de_ecommerce_demo.defs.input_checks import input_checks  # noqa: E402
from de_ecommerce_demo.defs.resources import DataRoot  # noqa: E402
from de_ecommerce_demo.defs.views import views  # noqa: E402
from de_ecommerce_demo.project import DATA_ROOT, merchants_partitions  # noqa: E402
from de_ecommerce_demo.utils import file_digest  # noqa: E402

PROOF_ROOT = DATA_ROOT / "work" / "proof"
MERCHANTS = merchants_partitions.get_partition_keys()
BLOCKED_MERCHANT = "m-1002"  # has rejected deliveries, so it must not publish
PUBLISHING_MERCHANTS = [merchant for merchant in MERCHANTS if merchant != BLOCKED_MERCHANT]
SEEDS = (7, 42)
WORKERS = 6
# colours only in a terminal, so that redirected output stays plain text
IN_TERMINAL = sys.stdout.isatty()
PASS = "\033[1;32mPASS\033[0m" if IN_TERMINAL else "PASS"
FAIL = "\033[1;31mFAIL\033[0m" if IN_TERMINAL else "FAIL"


@dataclass(frozen=True)
class RunOutcome:
    """Run outcome object for a run"""

    success: bool
    published: bool  # False when skipped or when the run failed


# ---------------------------------------------------------------------------- #
#                                 Run functions                                #
# ---------------------------------------------------------------------------- #


def run_pipeline(data_root: Path, merchant_id: str) -> RunOutcome:
    """Run the whole pipeline once for one merchant"""
    with dg.DagsterInstance.ephemeral() as instance:
        result = dg.materialize(
            [admission, load_module.load, input_checks, views, release_module.release],
            partition_key=merchant_id,
            resources={"data_root": DataRoot(path=str(data_root))},
            instance=instance,
            raise_on_error=False,
        )
    releases = result.asset_materializations_for_node("release")
    return RunOutcome(success=result.success, published=bool(releases) and releases[0].metadata["published"].value)


def run_shuffled(data_root: Path, merchant_id: str, seed: int) -> RunOutcome:
    """Run the pipeline with input data shuffled in two places:
    - The order in which delivery folders are listed
    - The order in which accepted deliveries are loaded
    """
    shuffler = random.Random(f"{seed}-{merchant_id}")
    list_folder = Path.iterdir
    load_in_order = load_module.load_merchant

    def list_folder_shuffled(folder: Path):
        entries = list(list_folder(folder))
        shuffler.shuffle(entries)
        return iter(entries)

    def load_shuffled(context, root: Path, delivery_ids: list[str]):
        return load_in_order(context, root, shuffler.sample(delivery_ids, len(delivery_ids)))

    with patch.object(Path, "iterdir", list_folder_shuffled), patch.object(load_module, "load_merchant", load_shuffled):
        return run_pipeline(data_root, merchant_id)


def run_pipeline_with_failing_release(data_root: Path, merchant_id: str) -> RunOutcome:
    """Run the pipeline with a release that breaks after writing its first view"""
    export_view = release_module.export_view
    first_view = next(iter(release_module.VIEWS))

    # fails the same way in every retry
    def export_first_view_only(connection, view: str, folder: Path):
        if view != first_view:
            raise OSError("injected failure in the middle of the release")
        return export_view(connection, view, folder)

    with patch.object(release_module, "export_view", export_first_view_only):
        return run_pipeline(data_root, merchant_id)


def run_all(pool: ProcessPoolExecutor, function: Callable, data_root: Path, *args) -> dict[str, RunOutcome]:
    """Run a function for every merchant in parallel and return its outcome per merchant"""
    futures = {merchant: pool.submit(function, data_root, merchant, *args) for merchant in MERCHANTS}
    return {merchant: future.result() for merchant, future in futures.items()}


# ---------------------------------------------------------------------------- #
#                               Helper functions                               #
# ---------------------------------------------------------------------------- #


def delivered_data_root(name: str) -> Path:
    """A new data root holding a copy of the deliveries and no output"""
    data_root = PROOF_ROOT / name
    shutil.copytree(DATA_ROOT / "deliveries", data_root / "deliveries")
    return data_root


def copy_data_root(source: Path, name: str) -> Path:
    """A copy of a data root, so that a proof can change it"""
    return Path(shutil.copytree(source, PROOF_ROOT / name))


def digest_files(folder: Path) -> dict[str, str]:
    """Digest of every file below a folder, leaving out unfinished release folders"""
    return {
        str(path.relative_to(folder)): file_digest(path)
        for path in sorted(folder.rglob("*"))
        if path.is_file() and not any(part.startswith(".tmp-") for part in path.relative_to(folder).parts)
    }


def latest_dir(data_root: Path, merchant_id: str) -> Path:
    """The version folder a consumer would read"""
    merchant_dir = data_root / "released" / merchant_id
    return merchant_dir / (merchant_dir / release_module.LATEST_FILE).read_text().strip()


def read_latest_release(data_root: Path, merchant_id: str) -> tuple[str, dict[str, list]]:
    """The release_id and the rows of the latest views for each merchant"""
    folder = latest_dir(data_root, merchant_id)
    manifest = json.loads((folder / release_module.RELEASE_MANIFEST_FILE).read_text())

    # Read content of the views
    contents = {
        view_name: duckdb.sql(f"SELECT * FROM read_parquet('{folder / view_name}.parquet')").fetchall()
        for view_name in release_module.VIEWS
    }

    return manifest["release_id"], contents


def assert_blocked(data_root: Path, outcome: RunOutcome) -> None:
    """Assert that the merchant with rejected deliveries failed and published nothing"""
    assert not outcome.success, f"{BLOCKED_MERCHANT}: the run succeeded despite rejected deliveries"
    assert not outcome.published and not (data_root / "released" / BLOCKED_MERCHANT).exists(), (
        f"{BLOCKED_MERCHANT}: a release was published despite rejected deliveries"
    )


def remove_delivery(data_root: Path, merchant_id: str, delivery_id: str) -> None:
    """Take one delivery out of a data root"""
    shutil.rmtree(data_root / "deliveries" / merchant_id / delivery_id)


# ---------------------------------------------------------------------------- #
#                              Idempotency proofs                              #
# ---------------------------------------------------------------------------- #


def prove_second_run_changes_nothing(pool: ProcessPoolExecutor, baseline: Path) -> None:
    """Prove that running the pipeline a second time with the same input changes nothing"""
    data_root = copy_data_root(baseline, "twice")

    # Read current release data for each merchant
    releases = {merchant: read_latest_release(data_root, merchant) for merchant in PUBLISHING_MERCHANTS}

    # Run the pipeline for all merchants and assert outcomes
    for merchant, outcome in run_all(pool, run_pipeline, data_root).items():
        if merchant == BLOCKED_MERCHANT:
            assert_blocked(data_root, outcome)
            continue

        # Assert the second run is successful
        assert outcome.success, f"{merchant}: second run failed"

        # Assert the second run does not publish new data
        assert not outcome.published, f"{merchant}: second run unexpectedly published a new version"

        # Assert a consumer still reads the same release
        release_id, contents = read_latest_release(data_root, merchant)
        expected_id, expected_contents = releases[merchant]
        assert release_id == expected_id, f"{merchant}: Second run changed the release_id"
        assert contents == expected_contents, f"{merchant}: Second run changed view rows"


def prove_order_does_not_matter(pool: ProcessPoolExecutor, baseline: Path) -> None:
    """Prove that shuffling input and loading changes nothing"""
    # Read the baseline release data for each merchant
    releases = {merchant: read_latest_release(baseline, merchant) for merchant in PUBLISHING_MERCHANTS}

    for seed in SEEDS:
        data_root = delivered_data_root(f"shuffled-{seed}")

        # Run the shuffled pipeline for all merchants and assert outcomes
        for merchant, outcome in run_all(pool, run_shuffled, data_root, seed).items():
            if merchant == BLOCKED_MERCHANT:
                assert_blocked(data_root, outcome)
                continue
            subject = f"{merchant} seed {seed}"

            # Assert the shuffled run is successful
            assert outcome.success, f"{subject}: shuffled run failed"

            # Assert a consumer reads the same release as from the baseline
            release_id, contents = read_latest_release(data_root, merchant)
            expected_id, expected_contents = releases[merchant]
            assert release_id == expected_id, f"{subject}: Shuffled run changed the release_id"
            assert contents == expected_contents, f"{subject}: Shuffled run changed view rows"


def prove_excluding_a_duplicate_publishes_nothing(pool: ProcessPoolExecutor, baseline: Path) -> None:
    """Prove that removing a known duplicate delivery changes nothing"""
    merchant = "m-1001"
    dup_delivery = "d-20261006T013100Z"
    data_root = copy_data_root(baseline, "without-duplicate")
    files = digest_files(data_root / "released")
    remove_delivery(data_root, merchant, dup_delivery)  # Remove the dup delivery from the data folder

    outcome = pool.submit(run_pipeline, data_root, merchant).result()

    assert outcome.success and not outcome.published, f"{merchant}: expected a successful run without publishing"
    assert digest_files(data_root / "released") == files, "released files changed"


def prove_a_failed_merchant_does_not_stop_the_others(pool: ProcessPoolExecutor, _baseline: Path) -> None:
    """Prove that when one merchant fails, it publishes nothing and the other merchants still publish"""
    failing_merchant = "m-1001"
    data_root = delivered_data_root("one-fails")

    # Run the pipeline from empty output for all merchants, with an injected failure for one of them
    futures = {
        merchant: pool.submit(
            run_pipeline_with_failing_release if merchant == failing_merchant else run_pipeline, data_root, merchant
        )
        for merchant in MERCHANTS
    }

    for merchant, future in futures.items():
        outcome = future.result()
        latest = data_root / "released" / merchant / release_module.LATEST_FILE

        if merchant == BLOCKED_MERCHANT:
            assert_blocked(data_root, outcome)
        elif merchant == failing_merchant:
            # Assert the failing merchant publishes nothing
            assert not outcome.success, f"{merchant}: the run unexpectedly succeeded despite the injected failure"
            assert not outcome.published and not latest.exists(), f"{merchant}: the failed run published a release"
        else:
            # Assert the other merchants publish
            assert outcome.success, f"{merchant}: run failed"
            assert outcome.published and latest.exists(), f"{merchant}: no release was published"


def prove_a_half_written_release_is_not_visible(pool: ProcessPoolExecutor, baseline: Path) -> None:
    """Prove that a release that fails halfway is not visible to consumers"""
    merchant = "m-1001"
    data_root = copy_data_root(baseline, "half-written")
    merchant_dir = data_root / "released" / merchant
    files = digest_files(data_root / "released")  # of all merchants

    # A delivery is removed, so that there is a new release to write
    remove_delivery(data_root, merchant, "d-20261010T234000Z")
    outcome = pool.submit(run_pipeline_with_failing_release, data_root, merchant).result()

    assert not outcome.success, f"{merchant}: the run unexpectedly succeeded despite the injected failure"

    # Assert the release really stopped halfway: one view is written in a temporary folder
    unfinished = list(merchant_dir.glob(".tmp-*/*.parquet"))
    assert len(unfinished) == 1, f"{merchant}: expected an incomplete release with one Parquet file, found {unfinished}"

    # Assert LATEST and the version folders of all merchants are unchanged, including those of the others
    assert digest_files(data_root / "released") == files, f"{merchant}: the failed release changed published files"


PROOFS = (
    prove_second_run_changes_nothing,
    prove_order_does_not_matter,
    prove_excluding_a_duplicate_publishes_nothing,
    prove_a_failed_merchant_does_not_stop_the_others,
    prove_a_half_written_release_is_not_visible,
)


def send_output_to_log() -> None:
    """Keep the pipeline output of a worker process out of the report"""
    log = os.open(PROOF_ROOT / f"pipeline-{os.getpid()}.log", os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    os.dup2(log, sys.stdout.fileno())
    os.dup2(log, sys.stderr.fileno())


def main() -> int:
    """Run every proof and return the exit code"""
    shutil.rmtree(PROOF_ROOT, ignore_errors=True)
    PROOF_ROOT.mkdir(parents=True)
    print(f"Proof data and pipeline logs: {PROOF_ROOT}", flush=True)

    with ProcessPoolExecutor(max_workers=WORKERS, initializer=send_output_to_log) as pool:
        baseline = delivered_data_root("baseline")
        outcomes = run_all(pool, run_pipeline, baseline)
        unexpected = [m for m, outcome in outcomes.items() if outcome.success == (m == BLOCKED_MERCHANT)]
        if unexpected:
            print(f"Baseline run: {FAIL} for {unexpected}")
            return 1
        print("\n----- Results -----", flush=True)
        all_passed = True
        for proof in PROOFS:
            try:
                proof(pool, baseline)
            except Exception as error:  # a proof that cannot run has failed, and the others still run
                print(f"{proof.__doc__}: {FAIL}\n    {type(error).__name__}: {error}", flush=True)
                all_passed = False
            else:
                print(f"{proof.__doc__}: {PASS}", flush=True)

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
