"""Project paths, and one Dagster partition per merchant."""

from pathlib import Path

import dagster as dg

from de_ecommerce_demo.utils import read_json

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "data"

merchants_partitions = dg.StaticPartitionsDefinition(
    [
        merchant["merchant_id"]
        for merchant in read_json(DATA_ROOT / "merchants.json")["merchants"]
    ]
)
