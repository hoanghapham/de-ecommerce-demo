import json
import hashlib
from pathlib import Path

def read_json(path: Path | str):
    with open(path, "r") as f:
        data = json.load(f)
    return data


class DeliveryDecision:
    """Decision output of the check admmission function"""
    delivery_id: str  # merchant_id/delivery_dir
    batch_id: str
    accepted: bool  # True of accepted, False otherwise 
    reasons: list[str]  # There can be multiple reasons to reject a delivery


def file_check_matching_row_count(csv_path: Path, expected_rows_count:str) -> bool:
    """Check if number of rows in a csv file match the count in the manifest file"""
    return False


def file_check_matching_digest(csv_path: Path, expected_digest: str) -> bool:
    """Check if a csv file match the expected digest"""

    # Count rows of csv
    with open(csv_path, 'rb') as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()

    return digest == expected_digest


def delivery_check_merchant(delivery_dir: Path) -> bool:
    """Check if the merchant ID in the manifest matches the one in the delivery_dir path"""
    return False


def delivery_check_reference_integrity(delivery_dir: Path) -> dict:
    """Check if the entities referenced all exists. Relationships between tables can be found in docs/ecommerce.dbml
    Return True ONLY WHEN all entities existis.

    Relationships in dbml:
    order_lines.order_id > orders.order_id
    order_lines.sku > articles.sku
    stock_movements.sku > articles.sku
    stock_movements.order_id > orders.order_id
    
    Can use dbt-duckdb
    """
    CHECKS = {
        "order_lines.order_id > orders.order_id": {"query": "", "error_rows": ""},
        ...
    }

    # AGENT: 
    # - generate the query for each relationship, populate to the query field, 
    # - code to load the files into duckdb, run the query and populate the error row as a dict

    return {}

def delivery_check_duplicates(delivery_dir: Path) -> False:
    """Check if the incoming delivery is byte-identical to an updated one."""

    # AGENT: 
    # If not exist, maintain

def decide_delivery_admission(delivery_dir: Path) -> DeliveryDecision:
    """Decide if we accept a delivery
    """

    # AGENT:
    # Within each delivery:
    # - Run delivery_check_merchant
    # - Run delivery_check_reference_integrity. Check if the error_rows field of all checks return zero row.
    # - For each file, run file_check_matching_row_count, file_check_matching_digest, collect the result, assert that all results must be True
    # Only when all the above are correct will the delivery's status is True
    # At each check, construct a reason message and append to the decision object


# Implement expected schema checks, valid status value checks, check not null...
# Check unit price net and unit cost net in order lines against corresponding articles snapshot