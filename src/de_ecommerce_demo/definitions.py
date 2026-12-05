from pathlib import Path

from dagster import Definitions, definitions, load_from_defs_folder


@definitions
def defs() -> Definitions:
    """Load the Dagster definitions of this package"""
    return load_from_defs_folder(path_within_project=Path(__file__).parent)
