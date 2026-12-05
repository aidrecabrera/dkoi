"""The reference tables cite the source line of each setting, such as ../../src/dkoi/core/schema.py:277.

This check fails when a cited line no longer mentions the setting of its row, which happens when
an edit moves the code. Update the line number in the table to the line that defines the setting.
"""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CITE = re.compile(r"(?:\.\./)+(src/dkoi/[\w/]+\.py):(\d+)")
ROW_KEY = re.compile(r"\|\s*`([^`]+)`")


def _citations() -> list[tuple[str, int, str, int, str]]:
    tracked = subprocess.run(
        ["git", "ls-files", "docs"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    found = []
    for doc in tracked:
        if not doc.endswith(".md") or "/out/" in doc:
            continue
        for number, line in enumerate((ROOT / doc).read_text().splitlines(), 1):
            key = ROW_KEY.match(line)
            for cite in CITE.finditer(line):
                if key:
                    found.append((doc, number, cite.group(1), int(cite.group(2)), key.group(1).split(".")[-1]))
    return found


def test_each_cited_line_mentions_the_setting_of_its_row() -> None:
    stale = []
    for doc, number, source, line, key in _citations():
        lines = (ROOT / source).read_text().splitlines()
        text = lines[line - 1] if 0 < line <= len(lines) else ""
        if not re.search(rf"\b{re.escape(key)}\b", text):
            stale.append(f"{doc}:{number} cites {source}:{line} for '{key}', which holds {text.strip()!r}")
    assert stale == []
