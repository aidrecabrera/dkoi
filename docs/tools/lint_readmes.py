import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGES = ["README.md", "schemas/README.md"]
FRONT = """---
title: dkoi readme
doc_number: DK1A-00-README-(0)
handbook: DKOI SIMULATOR HANDBOOK
part: README
section: "0"
subsection: "0.0"
subsystem: DKOI
prefix: DKR
doc_type: installation
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
reader_role: developer
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
reader_files:
  - name: src/dkoi/core/
    reason: a contributor adds generators, schema keys and contract builders in this package
  - name: src/dkoi/shell/
    reason: a contributor adds transports and commands in this package
  - name: src/dkoi/serializers/
    reason: a contributor adds payload codecs in this package
---

"""


def prose(text: str) -> str:
    """Replace each block of HTML lines with the alt texts in it; keep line count."""
    text = re.sub(r"<!--.*?-->", "", text)
    out = []
    for line in text.split("\n"):
        if line.lstrip().startswith("<") and not line.lstrip().startswith("<!--"):
            alts = re.findall(r'alt="([^"]*)"', line)
            out.append(" ".join(a if a.endswith(".") else a + "." for a in alts))
        else:
            out.append(line)
    return "\n".join(out)


def main() -> int:
    lint = Path(sys.argv[1]) / "scripts/lint.py"
    status = 0
    for page in PAGES:
        copy = ROOT / "build/lint" / page.replace("/", "-")
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text(FRONT + prose((ROOT / page).read_text(encoding="utf-8")), encoding="utf-8")
        result = subprocess.run([sys.executable, str(lint), str(copy)], capture_output=True, text=True, check=False)
        print(f"{page}: {result.stdout.strip().splitlines()[-1] if result.stdout.strip() else result.stderr.strip()}")
        if result.returncode != 0:
            print(result.stdout)
            status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
