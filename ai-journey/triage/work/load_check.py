"""Run the pipeline's load_delivery and the status rule on scratch copies, in an in-memory DuckDB."""
import sys
from pathlib import Path

import duckdb
from de_ecommerce_demo.defs.load import create_tables, load_delivery

work = Path(sys.argv[1])
B007 = "d-20261007T234200Z"
cases = {
    "delivered file, manifest re-hashed": work / "scenarios" / "rehashed" / "m-1002" / B007,
    "matching copy": work / "repaired" / "m-1002" / B007,
}
# H1 alone and H2 alone, to see how each part behaves after load
raw = (cases["delivered file, manifest re-hashed"] / "orders.csv").read_bytes()
for label, data in {
    "header CRLF fixed, PAID kept": raw.replace(b"\r\n", b"\n"),
    "PAID fixed, header CRLF kept": raw.replace(b",PAID,", b",paid,"),
}.items():
    target = work / "scenarios" / label.replace(" ", "_").replace(",", "") / "m-1002" / B007
    target.mkdir(parents=True, exist_ok=True)
    for source in cases["delivered file, manifest re-hashed"].iterdir():
        (target / source.name).write_bytes(data if source.name == "orders.csv" else source.read_bytes())
    cases[label] = target

for label, delivery in cases.items():
    print(f"== {label}")
    with duckdb.connect() as connection:
        create_tables(connection, "s")
        try:
            load_delivery(connection, "s", delivery)
        except duckdb.Error as error:
            print("load failed:", type(error).__name__, str(error).splitlines()[0].replace(str(work), "work"))
            continue
        print("orders loaded:", connection.execute("select count(*) from s.orders").fetchone()[0])
        print("statuses outside the accepted list:", connection.execute(
            "select order_id, status from s.orders where status not in ('open','paid','shipped','cancelled')").fetchall())
