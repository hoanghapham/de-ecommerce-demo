import json, sys
from dataclasses import asdict
from pathlib import Path

from de_ecommerce_demo.defs.admission import decide_merchant_deliveries

root = Path(sys.argv[1])
decisions = decide_merchant_deliveries(root / "deliveries" / "m-1002")
for d in decisions:
    print(d.delivery_id, d.batch_id, d.sequence, "accepted" if d.accepted else "REJECTED")
target = next(asdict(d) for d in decisions if d.delivery_id == "d-20261007T234200Z")
print(json.dumps(target, indent=2))
original = json.loads(Path(sys.argv[2]).read_text())
print("matches collected decision.json:", target == original)
