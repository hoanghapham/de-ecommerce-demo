"""H3 and impact: cross-file and neighbouring-delivery consistency of B007. Read-only."""
import csv, sys
from pathlib import Path

root = Path(sys.argv[1])
def rows(delivery, name):
    with open(delivery / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

deliveries = sorted(root.glob("d-*"))
b7 = root / "d-20261007T234200Z"
orders, lines, moves = rows(b7, "orders"), rows(b7, "order_lines"), rows(b7, "stock_movements")
ids = {o["order_id"] for o in orders}
print("orders without lines:", sorted(ids - {l["order_id"] for l in lines}))
print("lines without order:", sorted({l["order_id"] for l in lines} - ids))
print("sale movements without order:", sorted({m["order_id"] for m in moves if m["order_id"]} - ids))
new = sorted(o["order_id"] for o in orders if o["order_date"] == "2026-10-07")
resent = sorted(ids - set(new))
print("new orders:", len(new), new[0], "..", new[-1], "| resent earlier orders:", resent)
seen_later = {}
for d in deliveries:
    if d.name > b7.name and d.name != "d-20261010T024200Z":
        for o in rows(d, "orders"):
            if o["order_id"] in ids:
                seen_later.setdefault(o["order_id"], []).append((d.name, o["status"], o["updated_at"]))
for k, v in sorted(seen_later.items()):
    print("later:", k, v)
print("new orders of B007 resent by a later accepted delivery:", len(set(seen_later) & set(new)), "of", len(new))
for d in deliveries:
    m = [x["movement_id"] for x in rows(d, "stock_movements")]
    print(d.name, "movements", m[0], "..", m[-1])
