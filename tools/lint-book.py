#!/usr/bin/env python3
"""Run `se lint` on a book and report only the rules that apply to eSahitya.

Usage: lint-book.py <book-dir>

`se lint` checks Standard Ebooks house rules, and some of them cannot apply here. Those are listed in
DROPPED below and removed from the report. Any [Error] left over fails the check. [Manual Review]
items are printed as hints for a human and do not fail it.
"""
import re
import subprocess
import sys

DROPPED = {
	"x-020": "links se.css, which is Standard Ebooks boilerplate we do not ship",
	"m-009": "expects the Standard Ebooks repository URL pattern",
	"s-028": "compares the cover and titlepage SVG titles; we have no titlepage SVG",
	"t-057": "treats the lowercase brand name eSahitya at the start of a paragraph as a typo",
}

# Dropped only when the first line also contains the text, so the rule still checks real book files.
DROPPED_WHEN = {
	("f-008", "workflows"): "the .github/workflows folder holds our CI, not book content",
}

if len(sys.argv) != 2:
	sys.exit(__doc__)

result = subprocess.run(["se", "--plain", "lint", sys.argv[1]], capture_output=True, text=True)
output = result.stdout + result.stderr
if result.returncode != 0 and not re.search(r"^[a-z]-\d{3} \[", output, re.M):
	# The tool itself failed, not a lint finding.
	sys.exit(output or "se lint failed")

header = re.compile(r"^([a-z]-\d{3}) \[(Error|Manual Review)\]")
blocks, current = [], None
for line in output.splitlines():
	m = header.match(line)
	if m:
		current = {"code": m.group(1), "kind": m.group(2), "lines": []}
		blocks.append(current)
	if current is not None:
		current["lines"].append(line)

def is_dropped(b):
	return b["code"] in DROPPED or any(b["code"] == c and text in b["lines"][0] for c, text in DROPPED_WHEN)

kept = [b for b in blocks if not is_dropped(b)]
for b in kept:
	print("\n".join(b["lines"]))
errors = [b for b in kept if b["kind"] == "Error"]
reviews = [b for b in kept if b["kind"] == "Manual Review"]
print(f"\n{len(errors)} error(s), {len(reviews)} manual review item(s); {len(blocks) - len(kept)} dropped rule hit(s).")
sys.exit(1 if errors else 0)
