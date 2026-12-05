"""Project paths, per-merchant names, and one Dagster partition per merchant."""

from pathlib import Path

import dagster as dg
from dagster_dbt import DbtCliResource

from de_ecommerce_demo.utils import read_json

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "data"
DBT_PROJECT_DIR = PROJECT_ROOT / "dbt"
DUCKDB_FILE = "pipeline.duckdb"

dbt = DbtCliResource(project_dir=str(DBT_PROJECT_DIR))

merchants_partitions = dg.StaticPartitionsDefinition(
    [merchant["merchant_id"] for merchant in read_json(DATA_ROOT / "merchants.json")["merchants"]]
)


def merchant_work_dir(data_root: Path, merchant_id: str, run_id: str) -> Path:
    """Folder for the DuckDB and dbt working files of one run of one merchant"""
    return data_root / "work" / merchant_id / run_id


def staging_schema(merchant_id: str) -> str:
    """DuckDB schema holding the merchant's accepted rows"""
    return f"staging_{merchant_id.replace('-', '_')}"


def ensure_dbt_manifest() -> Path:
    """Path of an up-to-date dbt manifest, parsing the project again only if it changed.

    Every process of a run loads the definitions, and a parse takes seconds.
    """
    manifest_path = DBT_PROJECT_DIR / "target" / "manifest.json"
    folders = [DBT_PROJECT_DIR / "models", DBT_PROJECT_DIR / "tests"]
    inputs = [DBT_PROJECT_DIR / "dbt_project.yml", *folders, *(path for f in folders for path in f.rglob("*"))]
    changed_at = max(path.stat().st_mtime for path in inputs)
    if not manifest_path.is_file() or manifest_path.stat().st_mtime < changed_at:
        dbt.cli(["parse", "--quiet"], target_path=manifest_path.parent).wait()
    return manifest_path
