"""Project paths, per-merchant names, and one Dagster partition per merchant."""

from pathlib import Path

import dagster as dg

from de_ecommerce_demo.utils import read_json

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "data"
DBT_PROJECT_DIR = PROJECT_ROOT / "dbt"
DUCKDB_FILE = "pipeline.duckdb"

merchants_partitions = dg.StaticPartitionsDefinition(
    [merchant["merchant_id"] for merchant in read_json(DATA_ROOT / "merchants.json")["merchants"]]
)


def merchant_work_dir(data_root: Path, merchant_id: str, run_id: str) -> Path:
    """Folder for the DuckDB and dbt working files of one run of one merchant"""
    return data_root / "work" / merchant_id / run_id


def staging_schema(merchant_id: str) -> str:
    """DuckDB schema holding the merchant's accepted rows"""
    return f"staging_{merchant_id.replace('-', '_')}"
