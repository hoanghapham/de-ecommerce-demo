# m-1002-B007: my review

Review of [report.md](report.md), 2026-12-05. My opinion on the hypotheses before testing is in [hypotheses.md](hypotheses.md).

- **Cause: accepted.** `orders.csv` differs from what the manifest hashed by two changes: the header line ends in CRLF, and order `m-1002-O00087` has status `PAID`.
- **Fix 1, ask the merchant to re-send B007: accepted.**
- **Fix 2, unblocking after a re-delivery:** there should be a process to review rejections and clear the block. The current pipeline implements no mechanism for it, and there is no operations playbook for it yet.
