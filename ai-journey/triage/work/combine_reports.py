import re
from pathlib import Path

originals = Path("work/originals")
issue = (originals / "issue.md").read_text()
hypotheses = (originals / "hypotheses.md").read_text()
report = (originals / "report.md").read_text()


def split_sections(text, marker):
    parts = re.split(rf"^{marker} (.+)\n", text, flags=re.M)
    return {title: body.strip("\n") for title, body in zip(parts[1::2], parts[2::2])}


def find(sections, prefix):
    return next(body for title, body in sections.items() if title.startswith(prefix))


h = split_sections(hypotheses, "##")
r = split_sections(report, "##")
evidence = split_sections(r["Evidence"], "###")
evidence_intro = r["Evidence"].split("\n### ")[0].strip()

blocks = re.findall(r"^```\n.*?^```$", find(h, "Appendix"), flags=re.M | re.S)
is_reproduction = lambda b: "reproduce_output.txt" in b or "for f in manifest.json" in b
reproduction_blocks = [b for b in blocks if is_reproduction(b)]
other_blocks = [b for b in blocks if not is_reproduction(b)]
assert len(reproduction_blocks) == 2

reproduction = "\n\n".join([
    "# Reproduction: m-1002-B007 (delivery d-20261007T234200Z)",
    "Back to the [triage report](report.md). Commands were run from the repo root.",
    "**Result:** reproduced. The decision equals the recorded `decision.json`.",
    "## Admission on a copy of the m-1002 deliveries",
    evidence["Reproduction"],
    "## Case files against the delivered and rejected files",
    reproduction_blocks[1],
]) + "\n"

hypothesis_texts = [f"### {title}\n\n{body}" for title, body in h.items() if re.match(r"H\d\.", title)]
quoted_issue = issue.split("As given:")[1].strip()

combined = [
    "# Triage report: m-1002-B007 (delivery d-20261007T234200Z)",
    "## Issue\n\nAs given:\n\n" + quoted_issue,
    "## Summary\n\n" + r["Summary"],
    "## Classification\n\n" + find(h, "Classification"),
    "## Reproduction\n\nThe rejection reproduces on copies, with a decision equal to the recorded "
    "`decision.json`. Commands and output: [reproduction.md](reproduction.md).",
    "## Hypotheses\n\nH1 to H5 were written before any test.",
    "### Observations used to form them\n\n" + find(h, "Observations"),
    *hypothesis_texts,
    "### User opinion\n\n" + h["User opinion"],
    "### Test results\n\n" + r["Hypotheses"],
    "## Evidence\n\n" + evidence_intro,
    *[f"### {title}\n\n{body}" for title, body in evidence.items() if title != "Reproduction"],
    "## Cause\n\n" + r["Cause"],
    "## Proposed fix\n\n" + r["Proposed fix"],
    "## Not checked\n\n" + r["Not checked"] + "\n- A redelivery of `m-1002-B007` was not found: "
    "the m-1002 manifests list that batch id once.",
    "## Appendix: commands behind the observations\n\n" + find(h, "Context")
    .join(["### What the failing run did\n\n", ""]),
    *other_blocks,
]
Path("reports/report.md").write_text("\n\n".join(combined) + "\n")
Path("reports/reproduction.md").write_text(reproduction)
