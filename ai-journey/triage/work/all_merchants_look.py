"""CRLF endings and non-lowercase statuses over every delivery CSV. Read-only."""
import csv, sys
from pathlib import Path

files = sorted(Path(sys.argv[1]).glob("*/d-*/*.csv"))
print("csv files:", len(files))
for p in files:
    crlf = p.read_bytes().count(b"\r\n")
    if crlf:
        print("CRLF", p.relative_to(sys.argv[1]), crlf)
    if p.name == "orders.csv":
        with open(p, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["status"] != r["status"].lower():
                    print("STATUS", p.relative_to(sys.argv[1]), r["order_id"], r["status"])
