import collections, csv, io
from pathlib import Path

root = Path("ai-journey/triage/m-1002-B007/work/deliveries/m-1002")
print("delivery file bytes crlf bare_lf final_newline bom")
for p in sorted(root.glob("*/*.csv")):
    b = p.read_bytes()
    crlf = b.count(b"\r\n")
    print(p.parent.name, p.name, len(b), crlf, b.count(b"\n") - crlf, b.endswith(b"\n"), b.startswith(b"\xef\xbb\xbf"))
print("status values per orders.csv")
for p in sorted(root.glob("*/orders.csv")):
    rows = list(csv.DictReader(io.StringIO(p.read_text(), newline="")))
    print(p.parent.name, dict(collections.Counter(r["status"] for r in rows)))
