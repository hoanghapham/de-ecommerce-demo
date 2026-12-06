"""Run the pipeline's admission decision on the copied deliveries of m-1002. Writes nothing."""
import json, sys
from dataclasses import asdict
from pathlib import Path

from de_ecommerce_demo.defs.admission import decide_merchant_deliveries
from de_ecommerce_demo.utils import find_missing_sequences

copies = Path(sys.argv[1])
recorded = json.loads(Path(sys.argv[2]).read_text())
decisions = decide_merchant_deliveries(copies)
for d in decisions:
    print(d.delivery_id, d.batch_id, "accepted" if d.accepted else f"REJECTED {d.reasons}")
target = next(d for d in decisions if d.batch_id == "m-1002-B007")
print(json.dumps(asdict(target), indent=2))
print("equals recorded decision.json:", asdict(target) == recorded)
print("missing sequences:", find_missing_sequences(decisions))
