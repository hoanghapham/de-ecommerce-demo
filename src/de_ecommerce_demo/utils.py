"""Admission checks for merchant deliveries.

A delivery folder is laid out as <merchant_id>/<delivery_id>/.
"""

import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

MANIFEST_NAME = "manifest.json"
REQUIRED_FILES = frozenset(
    {"orders.csv", "order_lines.csv", "articles.csv", "stock_movements.csv"}
)


def read_json(path: Path | str):
    """Parse a UTF-8 JSON file"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data


class ManifestFile(BaseModel):
    """One file entry of a manifest"""

    model_config = ConfigDict(strict=True, frozen=True)

    # Check filename having no slashes or leading dot
    name: str = Field(pattern=r"^[^./\\][^/\\]*$")
    rows: int
    sha256: str


class Manifest(BaseModel):
    """The fields of manifest.json that admission and loading rely on"""

    # strict: a value of the wrong type is rejected instead of converted
    model_config = ConfigDict(strict=True, frozen=True)

    merchant_id: str
    batch_id: str
    sequence: int
    files: list[ManifestFile]

    def file_digests(self) -> dict[str, str]:
        """Return the map between the file name and the file's digest"""
        return {entry.name: entry.sha256 for entry in self.files}


def read_manifest(delivery_dir: Path) -> Manifest:
    """Parse manifest.json, raising ValidationError if it is not a valid manifest"""
    return Manifest.model_validate_json((delivery_dir / MANIFEST_NAME).read_bytes())


@dataclass(frozen=True)
class DeliveryDecision:
    """Admission outcome of one delivery.

    Reasons must not contain absolute paths or the time of the run, so that the
    same delivery always gets the same reasons.
    """

    merchant_id: (
        str  # merchant folder the delivery was found in, not the manifest's claim
    )
    delivery_id: str  # name of the delivery folder
    batch_id: str | None  # None when the manifest is unusable
    sequence: int | None  # None when the manifest is unusable
    accepted: bool
    reasons: list[str]  # a delivery can be rejected for more than one reason
    duplicate_of: str | None = None  # delivery_id of the admitted copy


def file_digest(path: Path) -> str:
    """Return the sha256 hex digest of a file"""
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def count_csv_rows(csv_path: Path) -> int:
    """Count the data rows of a parseable csv file, excluding the header"""
    with open(csv_path, newline="", encoding="utf-8") as f:
        return sum(1 for _ in csv.reader(f, strict=True)) - 1


def file_check_matching_row_count(csv_path: Path, expected_rows_count: int) -> bool:
    """Check if number of rows in a csv file match the count in the manifest file"""
    return count_csv_rows(csv_path) == expected_rows_count


def file_check_matching_digest(csv_path: Path, expected_digest: str) -> bool:
    """Check if a csv file match the expected digest"""
    return file_digest(csv_path) == expected_digest


def file_check_parseable_csv(csv_path: Path) -> bool:
    """Check if a csv file can be parsed: it has a header and every row matches the header's columns"""
    try:
        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            return bool(header) and all(len(row) == len(header) for row in reader)
    except (csv.Error, UnicodeDecodeError):
        return False


def delivery_check_valid_merchant(delivery_dir: Path, manifest: Manifest) -> bool:
    """Check if the merchant ID in the manifest matches the one in the delivery_dir path"""
    return manifest.merchant_id == delivery_dir.parent.name


def delivery_check_files_matched_manifest(
    delivery_dir: Path, manifest: Manifest
) -> list[str]:
    """Compare the files of a delivery with the manifest and return mismatch messages, including:
    - Required files not listed in the manifest
    - Files listed in the manifest but mssing
    - Files present in the dir but not listed in the manifest
    """
    listed = {entry.name for entry in manifest.files}
    present = {
        path.name
        for path in delivery_dir.iterdir()
        if path.name != MANIFEST_NAME and not path.name.startswith(".")
    }
    missing = {name for name in listed if not (delivery_dir / name).is_file()}

    return (
        [
            f"{name} is not listed in the manifest"
            for name in sorted(REQUIRED_FILES - listed)
        ]
        + [f"{name} is listed in the manifest but missing" for name in sorted(missing)]
        + [
            f"{name} is present but not listed in the manifest"
            for name in sorted(present - listed)
        ]
    )


def decide_delivery_admission(
    delivery_dir: Path, earlier_admitted: dict[str, Manifest]
) -> DeliveryDecision:
    """Decide if we accept a delivery, and collect reasons to reject it.

    Parameters
    ----------
    delivery_dir : Path
    earlier_admitted : dict[str, Manifest]
        This maps the delivery_id of an already-admitted delivery of the same merchant to its manifest.
        The map is built gradually in admission.py

    Returns
    -------
    DeliveryDecision
    """
    manifest = None
    duplicate_of = None
    reasons = []

    # Check if manifest file is valid
    try:
        manifest = read_manifest(delivery_dir)
    except FileNotFoundError:
        reasons.append(f"{MANIFEST_NAME} is missing")
    except ValidationError as error:
        reasons.append(f"{MANIFEST_NAME} is invalid: {error}")

    if manifest is not None:
        # Check delivery's merchant in manifest match the folder name
        if not delivery_check_valid_merchant(delivery_dir, manifest):
            reasons.append(
                f"manifest claims merchant {manifest.merchant_id} inside the folder of {delivery_dir.parent.name}"
            )

        # Check if files in folder match the list in manifest
        reasons += delivery_check_files_matched_manifest(delivery_dir, manifest)

        # Check each file in the delivery is valid
        for entry in manifest.files:
            csv_path = delivery_dir / entry.name
            if not csv_path.is_file():
                continue  # already reported by the file list check

            if not file_check_parseable_csv(csv_path):
                reasons.append(f"{entry.name} cannot be parsed as CSV")

            elif not file_check_matching_row_count(csv_path, entry.rows):
                reasons.append(
                    f"{entry.name} row count mismatch: manifest {entry.rows}, file {count_csv_rows(csv_path)}"
                )

            if not file_check_matching_digest(csv_path, entry.sha256):
                reasons.append(
                    f"{entry.name} sha256 mismatch: manifest {entry.sha256}, file {file_digest(csv_path)}"
                )

        # Only a delivery that passed every check above can be a duplicate
        if not reasons:
            for past_delivery_id, past_manifest in earlier_admitted.items():
                same_batch = manifest.batch_id == past_manifest.batch_id
                same_digests = manifest.file_digests() == past_manifest.file_digests()

                if same_batch and same_digests:
                    duplicate_of = past_delivery_id
                    reasons.append(
                        f"Merchant {manifest.merchant_id}, delivery {delivery_dir.name}"
                        f" is a duplicate of {past_delivery_id}"
                    )
                    break

    return DeliveryDecision(
        merchant_id=delivery_dir.parent.name,
        delivery_id=delivery_dir.name,
        batch_id=manifest.batch_id if manifest else None,
        sequence=manifest.sequence if manifest else None,
        accepted=not reasons,
        reasons=reasons,
        duplicate_of=duplicate_of,
    )


def find_missing_sequences(decisions: list[DeliveryDecision]) -> list[int]:
    """Check if the admitted deliveries miss a sequence (potentially missing a batch) and return those sequence numbers"""
    admitted = {decision.sequence for decision in decisions if decision.accepted}
    return sorted(set(range(1, max(admitted, default=0) + 1)) - admitted)
