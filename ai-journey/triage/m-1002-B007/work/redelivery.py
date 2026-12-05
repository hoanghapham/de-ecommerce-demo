"""MADE-UP scenario: B007 re-delivered with the repaired orders.csv, on scratch copies only."""

import shutil
from pathlib import Path

from de_ecommerce_demo.defs.admission import decide_merchant_deliveries
from de_ecommerce_demo.utils import find_missing_sequences

scratch = Path("ai-journey/triage/m-1002-B007/work")
merchant = scratch / "made_up_redelivery/m-1002"
shutil.copytree(scratch / "deliveries/m-1002", merchant, dirs_exist_ok=True)
repaired = scratch / "variants/3/m-1002/d-20261007T234200Z"
shutil.copytree(repaired, merchant / "d-20261011T000000Z", dirs_exist_ok=True)

decisions = decide_merchant_deliveries(merchant)
for d in decisions:
    if d.sequence in (7, 11):
        print(d.delivery_id, d.batch_id, "accepted" if d.accepted else "REJECTED", d.duplicate_of)
print("missing sequences:", find_missing_sequences(decisions))
print("rejections that block a release:", [d.delivery_id for d in decisions if not d.accepted and not d.duplicate_of])
