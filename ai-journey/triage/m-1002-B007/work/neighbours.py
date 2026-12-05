import csv
from pathlib import Path

root = Path("ai-journey/triage/m-1002-B007/work/deliveries/m-1002")
B007 = "d-20261007T234200Z"


def rows(delivery, name):
    with open(root / delivery / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


orders = {r["order_id"] for r in rows(B007, "orders.csv")}
lines = {r["order_id"] for r in rows(B007, "order_lines.csv")}
print("B007 orders", len(orders), "| orders without lines", sorted(orders - lines), "| lines without order", sorted(lines - orders))
first_seen = {o for o in orders if o >= "m-1002-O00087"}
print("orders numbered O00087 and up in B007:", len(first_seen))
for d in sorted(p.name for p in root.iterdir()):
    if d in (B007, "d-20261010T024200Z"):
        continue
    again = sorted(first_seen & {r["order_id"] for r in rows(d, "orders.csv")})
    moves = [r for r in rows(d, "stock_movements.csv") if r["order_id"] in first_seen]
    if again or moves:
        print(d, "orders of B007 listed again:", [(r["order_id"], r["status"]) for r in rows(d, "orders.csv") if r["order_id"] in again], "| stock movements for them:", len(moves))
