# Appendix: m-1002-B007 (delivery d-20261007T234200Z)

Back to the [triage report](main.md). The user name in the home folder paths of `run_51f62cc8.err` was replaced with `<user>` after the triage; nothing else in the log was changed. The scratch copies under `ai-journey/triage/work/` are not committed: rebuild them with `uv run python ai-journey/triage/work/rebuild.py`, which also reruns the scripts and compares their output with the saved one. The commands that read `work/logs/` need the local Dagster run history and cannot be rebuilt; the `data/rejected/` comparison needs a pipeline run first. Reproduction, evidence and the commands behind the observations, run from the repo root.

## Reproduction

**Result:** reproduced. The decision equals the recorded `decision.json`.

### Admission on a copy of the m-1002 deliveries

`PYTHONDONTWRITEBYTECODE=1 .venv/bin/python ai-journey/triage/work/reproduce.py ai-journey/triage/work/delivery_copy/m-1002 ai-journey/triage/work/case_copy/decision.json`

```
d-20261001T233900Z m-1002-B001 accepted
d-20261002T235100Z m-1002-B002 accepted
d-20261003T233300Z m-1002-B003 accepted
d-20261004T234200Z m-1002-B004 accepted
d-20261005T233700Z m-1002-B005 accepted
d-20261006T235300Z m-1002-B006 accepted
d-20261007T234200Z m-1002-B007 REJECTED ['orders.csv sha256 mismatch: manifest ae2279fed6d4cdffe1c9386364142a2cff4c29d26b152ad8c5a7daf0717780bb, file e8caf7409598f8f439d28cf77d22eb45cdc3ee15e4549aaa3c397f697a3f6628']
d-20261008T235100Z m-1002-B008 accepted
d-20261009T234200Z m-1002-B009 accepted
d-20261010T024200Z m-1002-B011 REJECTED ['manifest claims merchant m-1003 inside the folder of m-1002']
d-20261010T233000Z m-1002-B010 accepted
{
  "merchant_id": "m-1002",
  "delivery_id": "d-20261007T234200Z",
  "batch_id": "m-1002-B007",
  "sequence": 7,
  "accepted": false,
  "reasons": [
    "orders.csv sha256 mismatch: manifest ae2279fed6d4cdffe1c9386364142a2cff4c29d26b152ad8c5a7daf0717780bb, file e8caf7409598f8f439d28cf77d22eb45cdc3ee15e4549aaa3c397f697a3f6628"
  ],
  "duplicate_of": null
}
equals recorded decision.json: True
missing sequences: [7]
```

### Case files against the delivered and rejected files

```
$ for f in manifest.json orders.csv order_lines.csv articles.csv stock_movements.csv; do cmp ai-journey/triage/m-1002-B007/data/$f data/deliveries/m-1002/d-20261007T234200Z/$f && cmp ai-journey/triage/m-1002-B007/data/$f data/rejected/m-1002/d-20261007T234200Z/$f && echo "$f identical"; done
manifest.json identical
orders.csv identical
order_lines.csv identical
articles.csv identical
stock_movements.csv identical
```

## Evidence

All commands were run from the repo root. Scripts and outputs are in `ai-journey/triage/work/`. "Source" is
`data/deliveries/m-1002/d-20261007T234200Z`; "matching copy" is
`ai-journey/triage/work/repaired/m-1002/d-20261007T234200Z`.

Source data unchanged: `diff reports/deliveries_before.sha256 reports/deliveries_after.sha256` printed nothing.

### Candidate edits against the manifest digest

`python3 -I ai-journey/triage/work/variants.py ai-journey/triage/work/delivery_copy/m-1002/d-20261007T234200Z <matching copy>/orders.csv`

```
manifest ae2279fed6d4cdffe1c9386364142a2cff4c29d26b152ad8c5a7daf0717780bb
no match e8caf7409598f8f439d28cf77d22eb45cdc3ee15e4549aaa3c397f697a3f6628 bytes=1034 unchanged
no match 53d525e969ac8bfea1739789515878d2b84254651412cd5977f09ac8a6b5f48d bytes=1034 H1 only: PAID -> paid
no match ee5f97a881ba384dcdeb8b4bebd0816dfb8c23dc10e751a568123cc4a7da341f bytes=1033 H2 only: header CRLF -> LF
MATCH    ae2279fed6d4cdffe1c9386364142a2cff4c29d26b152ad8c5a7daf0717780bb bytes=1033 H1 + H2
no match e3478dbd3edfb8c338599daefca0bf61269d175a6983aa65d88bf12d5ad423ba bytes=1050 all lines CRLF
no match 772456735e60472192b7c52cd458f75b6cfd45e26b5ef507f49aaa711c2042b2 bytes=1050 all lines CRLF + H1
no match 8871660a24157133126f87189071650f96e98d9443eabd028b180933dd16dc97 bytes=1033 no final newline
no match 617c8c003c51290e33b89a21bc01364eb96f073e794771cf989945c04cf18f13 bytes=1032 H1 + H2, no final newline
```

```
$ diff <(cat -v <source>/orders.csv) <(cat -v <matching copy>/orders.csv)
1,2c1,2
< order_id,order_date,status,customer_ref,updated_at^M
< m-1002-O00087,2026-10-07,PAID,C744,2026-10-07T15:21:00+00:00
---
> order_id,order_date,status,customer_ref,updated_at
> m-1002-O00087,2026-10-07,paid,C744,2026-10-07T15:21:00+00:00
$ wc -c <source>/orders.csv <matching copy>/orders.csv
    1034
    1033
```

### Independent digest, git history and git settings

```
$ shasum -a 256 <source>/orders.csv
e8caf7409598f8f439d28cf77d22eb45cdc3ee15e4549aaa3c397f697a3f6628  data/deliveries/m-1002/d-20261007T234200Z/orders.csv
$ grep -A2 orders.csv <source>/manifest.json
      "name": "orders.csv",
      "rows": 16,
      "sha256": "ae2279fed6d4cdffe1c9386364142a2cff4c29d26b152ad8c5a7daf0717780bb"
$ shasum -a 256 <other three source files>; grep sha256 <source>/manifest.json
8b10a9242bdee7e7c90bf05bfcbc09508820365f75dca6721676a9e635f110c5  order_lines.csv
48cfde8bd5caeea2ba971ce00a7f00b2a4bdc24d67ab11db62fcf845c06d8ecf  articles.csv
856e9fae46a6dcf7cc17de9c39991073e0e2e4f670afa5bac2e86aa609a0713a  stock_movements.csv
      "sha256": "ae2279fed6d4cdffe1c9386364142a2cff4c29d26b152ad8c5a7daf0717780bb"
      "sha256": "8b10a9242bdee7e7c90bf05bfcbc09508820365f75dca6721676a9e635f110c5"
      "sha256": "48cfde8bd5caeea2ba971ce00a7f00b2a4bdc24d67ab11db62fcf845c06d8ecf"
      "sha256": "856e9fae46a6dcf7cc17de9c39991073e0e2e4f670afa5bac2e86aa609a0713a"
$ git show 7449204:<source>/orders.csv | shasum -a 256
e8caf7409598f8f439d28cf77d22eb45cdc3ee15e4549aaa3c397f697a3f6628  -
$ git diff 7449204 -- <source> | wc -l
       0
$ git config --get-regexp core.(autocrlf|eol|safecrlf|attributesfile)
(nothing set)
```

### Line endings and status spelling in all deliveries

`python3 -I ai-journey/triage/work/all_merchants_look.py data/deliveries`

```
csv files: 128
CRLF m-1002/d-20261007T234200Z/orders.csv 1
STATUS m-1002/d-20261007T234200Z/orders.csv m-1002-O00087 PAID
```

### Consistency with the other files and neighbouring deliveries

`python3 -I ai-journey/triage/work/consistency.py ai-journey/triage/work/delivery_copy/m-1002`

```
orders without lines: []
lines without order: []
sale movements without order: []
new orders: 14 m-1002-O00087 .. m-1002-O00100 | resent earlier orders: ['m-1002-O00001', 'm-1002-O00069']
new orders of B007 resent by a later accepted delivery: 0 of 14
d-20261001T233900Z movements m-1002-M000001 .. m-1002-M000033
d-20261002T235100Z movements m-1002-M000034 .. m-1002-M000068
d-20261003T233300Z movements m-1002-M000069 .. m-1002-M000093
d-20261004T234200Z movements m-1002-M000094 .. m-1002-M000131
d-20261005T233700Z movements m-1002-M000132 .. m-1002-M000158
d-20261006T235300Z movements m-1002-M000159 .. m-1002-M000188
d-20261007T234200Z movements m-1002-M000189 .. m-1002-M000215
d-20261008T235100Z movements m-1002-M000216 .. m-1002-M000250
d-20261009T234200Z movements m-1002-M000251 .. m-1002-M000281
d-20261010T024200Z movements m-1002-M000251 .. m-1002-M000281
d-20261010T233000Z movements m-1002-M000282 .. m-1002-M000316
```

### Admission and load on scratch copies

`simulate.py` and `load_check.py` in the work folder, each run with `.venv/bin/python` and the work folder as
argument. The folder `d-20261011T120000Z` is a made-up redelivery used only for this simulation. `load_check.py`
calls the pipeline's `load_delivery` on an in-memory DuckDB and applies the accepted status list as a query; it
does not run dbt.

```
== B007 orders.csv replaced by the matching copy
d-20261007T234200Z m-1002-B007 accepted duplicate_of None
d-20261010T024200Z m-1002-B011 rejected ['manifest claims merchant m-1003 inside the folder of m-1002'] duplicate_of None
== made-up redelivery of B007 as a new folder, original folder kept
d-20261007T234200Z m-1002-B007 rejected ['orders.csv sha256 mismatch: manifest ae2279fed6d4cdffe1c9386364142a2cf'] duplicate_of None
d-20261010T024200Z m-1002-B011 rejected ['manifest claims merchant m-1003 inside the folder of m-1002'] duplicate_of None
d-20261011T120000Z m-1002-B007 accepted duplicate_of None
== manifest digest recomputed over the delivered orders.csv
d-20261007T234200Z m-1002-B007 accepted duplicate_of None
d-20261010T024200Z m-1002-B011 rejected ['manifest claims merchant m-1003 inside the folder of m-1002'] duplicate_of None
== delivered file, manifest re-hashed
load failed: InvalidInputException Invalid Input Error: Error when sniffing file "work/scenarios/rehashed/m-1002/d-20261007T234200Z/orders.csv".
== matching copy
orders loaded: 16
statuses outside the accepted list: []
== header CRLF fixed, PAID kept
orders loaded: 16
statuses outside the accepted list: [('m-1002-O00087', 'PAID')]
== PAID fixed, header CRLF kept
load failed: InvalidInputException Invalid Input Error: Error when sniffing file "work/scenarios/PAID_fixed_header_CRLF_kept/m-1002/d-20261007T234200Z/orders.csv".
```

### Latest recorded m-1002 run

`python3 -I ai-journey/triage/work/run_steps.py ai-journey/triage/work/logs/27a170cf-b4ff-4ab0-abc9-e0c596be73ad.db`
(a copy of the run database)

```
STEP_START admission
STEP_FAILURE admission
dagster._core.errors.DagsterAssetCheckFailedError: 1 blocking asset check failed with ERROR severity:
admission: no_rejected_deliveries
no_rejected_deliveries ['__class__', 'asset_key', 'blocking', 'check_name', 'description', 'metadata', 'partition', 'severity', 'success', 'target_materialization_data']
```

## What the failing run did

- In run `51f62cc8` admission, load, input checks and views succeeded and `release` failed, naming B007 and B011
  as the rejected deliveries. `data/released/` has no `m-1002` folder.
- That log is from 2026-12-05 17:52. Commit `72e7a82` (author date 2026-12-05 21:21) added a blocking check on
  `admission`, so with the current code a run is expected to stop right after admission. This was read from the
  code and commit, not run.
- B007 being rejected also leaves sequence 7 missing (warning `sequence_gaps`).

## Commands behind the observations

```
$ grep -E "CRLF_lines \[[0-9]|d-20261007T234200Z" ai-journey/triage/work/look_output.txt
d-20261007T234200Z articles.csv bytes 617 LF 13 CRLF_lines [] final_newline True BOM False non_ascii False 
d-20261007T234200Z order_lines.csv bytes 1143 LF 29 CRLF_lines [] final_newline True BOM False non_ascii False 
d-20261007T234200Z orders.csv bytes 1034 LF 17 CRLF_lines [1] final_newline True BOM False non_ascii False {'PAID': 1, 'paid': 13, 'shipped': 2}
d-20261007T234200Z stock_movements.csv bytes 1988 LF 28 CRLF_lines [] final_newline True BOM False non_ascii False 
```

```
$ grep -c "orders.csv.*PAID" ai-journey/triage/work/look_output.txt; wc -l < ai-journey/triage/work/look_output.txt
1
      44
```

```
$ head -2 ai-journey/triage/work/case_copy/orders.csv | od -c
0000000    o   r   d   e   r   _   i   d   ,   o   r   d   e   r   _   d
0000020    a   t   e   ,   s   t   a   t   u   s   ,   c   u   s   t   o
0000040    m   e   r   _   r   e   f   ,   u   p   d   a   t   e   d   _
0000060    a   t  \r  \n   m   -   1   0   0   2   -   O   0   0   0   8
0000100    7   ,   2   0   2   6   -   1   0   -   0   7   ,   P   A   I
0000120    D   ,   C   7   4   4   ,   2   0   2   6   -   1   0   -   0
0000140    7   T   1   5   :   2   1   :   0   0   +   0   0   :   0   0
0000160   \n                                                            
0000161
```

```
$ git log --format="%h %ad %s" --date=iso -- data/deliveries/m-1002/d-20261007T234200Z; git config core.autocrlf; ls .gitattributes
7449204 2026-12-03 19:44:17 +0700 first commit, with draft plan
ls: .gitattributes: No such file or directory
```

```
$ git log -1 --format="%h %ad %s" --date=iso 72e7a82; git show 72e7a82 -- src/de_ecommerce_demo/defs/admission.py | grep -E "^\+.*blocking"
72e7a82 2026-12-05 21:21:11 +0700 feat: fail a merchant's run at admission on a rejected delivery
+    check_specs=[dg.AssetCheckSpec(REJECTION_CHECK, asset="admission", blocking=True)],
```

```
$ sed -n 28,33p dbt/models/sources.yml
              - only_values:
                  name: orders_status_accepted
                  arguments:
                    values: [open, paid, shipped, cancelled]
      - name: order_lines
        description: Order lines as sent in each delivery
```

```
$ ls data/released
m-1001
m-1003
```

```
$ grep -E "d-20261007T234200Z.*rejected:|sequence_gaps" ai-journey/triage/work/case_copy/run_51f62cc8.err | cut -c1-420
[32m2026-12-05 17:52:39 +0700[0m - dagster - [34mERROR[0m - [31m__ASSET_JOB - 51f62cc8-c6f7-4bd0-8ff9-30f4e78d121a - admission - [ALERT] merchant=m-1002 step=admission delivery=d-20261007T234200Z batch_id=m-1002-B007 sequence=7 rejected: orders.csv sha256 mismatch: manifest ae2279fed6d4cdffe1c9386364142a2cff4c29d26b152ad8c5a7daf0717780bb, file e8caf7409598f8f439d28cf77d22eb45cdc3ee15e4549aaa3c397f697a3f6628. Rec
[32m2026-12-05 17:52:39 +0700[0m - dagster - [34mWARNING[0m - __ASSET_JOB - 51f62cc8-c6f7-4bd0-8ff9-30f4e78d121a - admission - merchant=m-1002 step=admission check=sequence_gaps missing sequences: [7]
```

```
$ python3 -I -c "import sqlite3; c=sqlite3.connect(\"file:ai-journey/triage/work/logs/51f62cc8-c6f7-4bd0-8ff9-30f4e78d121a.db?mode=ro&immutable=1\",uri=True); print(c.execute(\"select step_key, dagster_event_type from event_logs where dagster_event_type in (\x27STEP_SUCCESS\x27,\x27STEP_FAILURE\x27)\").fetchall())"
[('release', 'STEP_FAILURE'), ('admission', 'STEP_SUCCESS'), ('load', 'STEP_SUCCESS'), ('input_checks', 'STEP_SUCCESS'), ('views', 'STEP_SUCCESS')]
```

```
$ grep -rl 9f9ef10f dagster_home | wc -l
       0
```

```
$ grep -h batch_id data/deliveries/m-1002/*/manifest.json
  "batch_id": "m-1002-B001",
  "batch_id": "m-1002-B002",
  "batch_id": "m-1002-B004",
  "batch_id": "m-1002-B005",
  "batch_id": "m-1002-B006",
  "batch_id": "m-1002-B003",
  "batch_id": "m-1002-B007",
  "batch_id": "m-1002-B008",
  "batch_id": "m-1002-B010",
  "batch_id": "m-1002-B011",
  "batch_id": "m-1002-B009",
```
