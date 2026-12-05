"""Hash candidate edits of a copied orders.csv against the manifest digest. Never touches data/."""
import hashlib, itertools, json, sys
from pathlib import Path

delivery = Path(sys.argv[1])
raw = (delivery / "orders.csv").read_bytes()
manifest = json.loads((delivery / "manifest.json").read_text())
expected = next(f["sha256"] for f in manifest["files"] if f["name"] == "orders.csv")

def lower_status(data):
    assert data.count(b",PAID,") == 1
    return data.replace(b",PAID,", b",paid,")

def header_lf(data):
    assert data.count(b"\r\n") == 1
    return data.replace(b"\r\n", b"\n", 1)

variants = {
    "unchanged": raw,
    "H1 only: PAID -> paid": lower_status(raw),
    "H2 only: header CRLF -> LF": header_lf(raw),
    "H1 + H2": header_lf(lower_status(raw)),
    "all lines CRLF": header_lf(raw).replace(b"\n", b"\r\n"),
    "all lines CRLF + H1": lower_status(header_lf(raw).replace(b"\n", b"\r\n")),
    "no final newline": raw.rstrip(b"\n"),
    "H1 + H2, no final newline": header_lf(lower_status(raw)).rstrip(b"\n"),
}
print("manifest", expected)
for name, data in variants.items():
    digest = hashlib.sha256(data).hexdigest()
    print(f"{'MATCH   ' if digest == expected else 'no match'} {digest} bytes={len(data)} {name}")
    if name == "H1 + H2" and len(sys.argv) > 2:
        Path(sys.argv[2]).write_bytes(data)
