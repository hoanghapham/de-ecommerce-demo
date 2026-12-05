"""Fill the {{file}} placeholders of a report template with the saved command outputs."""
import re, sys
from pathlib import Path

work = Path(sys.argv[1])
template = Path(sys.argv[2]).read_text()
filled = re.sub(r"\{\{(\w+\.txt)\}\}", lambda m: "```\n" + (work / m[1]).read_text().rstrip() + "\n```", template)
Path(sys.argv[3]).write_text(filled)
