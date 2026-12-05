"""Rebuild the scratch copies of the m-1002-B007 triage and rerun its checks.

Run from the repository root: `uv run python ai-journey/triage/work/rebuild.py`. It reads data/deliveries/
and the collected evidence, writes only inside this folder, and compares each rerun with the saved output.
The run databases in logs/ cannot be rebuilt: they are copies of local Dagster run history.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

WORK = Path("ai-journey/triage/work")
EVIDENCE = Path("ai-journey/triage/m-1002-B007/data")
DELIVERIES = Path("data/deliveries")
B007 = "d-20261007T234200Z"
REPAIRED = WORK / "repaired" / "m-1002" / B007


def fresh_copy(source: Path, target: Path) -> None:
    """Replace target with a copy of source, without hidden files"""
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(".*"))


def run(script: str, *arguments: Path) -> str:
    """The output of a triage script"""
    command = [sys.executable, str(WORK / script), *map(str, arguments)]
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(command, check=True, capture_output=True, text=True, env=environment).stdout


def main() -> int:
    """Rebuild the copies, rerun the checks and return 1 if a rerun differs from its saved output"""
    delivery_copy = WORK / "delivery_copy" / "m-1002"
    fresh_copy(EVIDENCE, WORK / "case_copy")
    fresh_copy(DELIVERIES / "m-1002", delivery_copy)
    fresh_copy(DELIVERIES / "m-1002" / B007, REPAIRED)
    rejected = Path("data/rejected/m-1002") / B007
    if rejected.is_dir():  # pipeline output, present after a run
        fresh_copy(rejected, WORK / "rejected_copy" / B007)

    outputs = {
        "variants_output.txt": run("variants.py", delivery_copy / B007, REPAIRED / "orders.csv"),
        "reproduce_output.txt": run("reproduce.py", delivery_copy, WORK / "case_copy" / "decision.json"),
        "look_output.txt": run("look.py", delivery_copy),
        "all_merchants_output.txt": run("all_merchants_look.py", DELIVERIES),
        "consistency_output.txt": run("consistency.py", delivery_copy),
        "simulate_output.txt": run("simulate.py", WORK) + run("load_check.py", WORK),
    }

    differing = 0
    for name, output in outputs.items():
        same = output.strip() == (WORK / name).read_text().strip()
        differing += not same
        print(f"{'same     ' if same else 'DIFFERENT'} {name}")
    return 1 if differing else 0


if __name__ == "__main__":
    sys.exit(main())
