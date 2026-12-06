# Results on the delivered data

29 of 32 deliveries are admitted. `m-1001` and `m-1003` publish a release; `m-1002` fails at admission because of its rejected deliveries, so it gets no views or release:

| Delivery | Defect | Outcome |
| --- | --- | --- |
| `m-1001/d-20261006T013100Z` | Re-delivery of batch B005 | Rejected as a duplicate (warning) |
| `m-1002/d-20261007T234200Z` | `orders.csv` digest mismatch | Rejected (alert), fails the run; sequence 7 is reported missing |
| `m-1002/d-20261010T024200Z` | Manifest claims `m-1003` | Rejected (alert), fails the run |
| `m-1003/d-20261007T005300Z` | Late delivery - uploaded after a later batch | Admitted |
| `m-1003/d-20261008T234200Z` | One line with unknown article `SKU-9999` | Admitted, line kept and flagged (warning) |
