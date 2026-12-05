"""Describe line endings and status spellings of the copied deliveries (observation only)."""
import collections, csv, pathlib, sys

root = pathlib.Path(sys.argv[1])
for path in sorted(root.glob("d-*/*.csv")):
    raw = path.read_bytes()
    lines = raw.split(b"\n")
    crlf = [number for number, line in enumerate(lines, 1) if line.endswith(b"\r")]
    note = ""
    if path.name == "orders.csv":
        with open(path, newline="", encoding="utf-8") as f:
            note = dict(collections.Counter(row["status"] for row in csv.DictReader(f)))
    print(path.parent.name, path.name, "bytes", len(raw), "LF", raw.count(b"\n"), "CRLF_lines", crlf,
          "final_newline", raw.endswith(b"\n"), "BOM", raw.startswith(b"\xef\xbb\xbf"), "non_ascii", not raw.isascii(), note)
