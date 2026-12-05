import hashlib, itertools, json, shutil, sys
from pathlib import Path

from de_ecommerce_demo.utils import decide_delivery_admission

scratch = Path("ai-journey/triage/m-1002-B007/work")
source = scratch / "deliveries/m-1002/d-20261007T234200Z"
original = (source / "orders.csv").read_bytes()
manifest = json.loads((source / "manifest.json").read_text())
expected = next(f["sha256"] for f in manifest["files"] if f["name"] == "orders.csv")

HEADER_END = (b"updated_at\r\n", b"updated_at\n")
STATUS = (b"m-1002-O00087,2026-10-07,PAID,", b"m-1002-O00087,2026-10-07,paid,")


def apply(data, edits):
    for old, new in edits:
        assert data.count(old) == 1, old
        data = data.replace(old, new)
    return data


variants = {
    "unchanged": [],
    "H1 header CRLF->LF": [HEADER_END],
    "H2 O00087 PAID->paid": [STATUS],
    "H1+H2": [HEADER_END, STATUS],
}
print("manifest", expected)
for number, (name, edits) in enumerate(variants.items()):
    data = apply(original, edits)
    digest = hashlib.sha256(data).hexdigest()
    print(f"{name:24} bytes={len(data)} {digest} match={digest == expected}")
    copy = scratch / f"variants/{number}/m-1002/{source.name}"
    shutil.copytree(source, copy, dirs_exist_ok=True)
    (copy / "orders.csv").write_bytes(data)
    decision = decide_delivery_admission(copy, {})
    print(f"{'':24} admission on copy: accepted={decision.accepted} reasons={len(decision.reasons)}")

print("whole-file line ending variants")
lf = original.replace(b"\r\n", b"\n")
for status_name, base in (("PAID", lf), ("paid", apply(lf, [STATUS]))):
    for name, data in (
        ("all CRLF", base.replace(b"\n", b"\r\n")),
        ("LF, no final newline", base.rstrip(b"\n")),
        ("all CRLF, no final newline", base.replace(b"\n", b"\r\n").removesuffix(b"\r\n")),
    ):
        digest = hashlib.sha256(data).hexdigest()
        print(f"{status_name} {name:28} match={digest == expected}")
