"""Admission on scratch copies: repaired B007, a made-up redelivery, and a re-hashed manifest. Evidence only."""
import hashlib, json, shutil, sys
from pathlib import Path

import duckdb
from de_ecommerce_demo.defs.admission import decide_merchant_deliveries

work = Path(sys.argv[1])
original = work / "delivery_copy" / "m-1002"
repaired = work / "repaired" / "m-1002" / "d-20261007T234200Z"
B007 = "d-20261007T234200Z"
MADE_UP = "d-20261011T120000Z"  # invented folder name for the simulation

def scenario(name):
    target = work / "scenarios" / name / "m-1002"
    shutil.rmtree(target.parent, ignore_errors=True)
    shutil.copytree(original, target)
    return target

def show(title, merchant_dir):
    print(f"== {title}")
    for d in decide_merchant_deliveries(merchant_dir):
        if not d.accepted or d.delivery_id in (B007, MADE_UP):
            print(d.delivery_id, d.batch_id, "accepted" if d.accepted else f"rejected {[r[:70] for r in d.reasons]}", "duplicate_of", d.duplicate_of)

target = scenario("replaced")
shutil.copyfile(repaired / "orders.csv", target / B007 / "orders.csv")
show("B007 orders.csv replaced by the matching copy", target)

target = scenario("redelivery")
shutil.copytree(repaired, target / MADE_UP)
show("made-up redelivery of B007 as a new folder, original folder kept", target)

target = scenario("rehashed")
manifest_path = target / B007 / "manifest.json"
manifest = json.loads(manifest_path.read_text())
digest = hashlib.sha256((target / B007 / "orders.csv").read_bytes()).hexdigest()
next(f for f in manifest["files"] if f["name"] == "orders.csv")["sha256"] = digest
manifest_path.write_text(json.dumps(manifest, indent=2))
show("manifest digest recomputed over the delivered orders.csv", target)
