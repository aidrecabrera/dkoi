import base64
import re
import sys
from pathlib import Path

src, icons, fonts, out = (Path(a) for a in sys.argv[1:5])
s = src.read_text().replace("%%BASE_CSS%%", (src.parent / "base.css").read_text())
s = s.replace("%%BASE_JS%%", (src.parent / "base.js").read_text())


def icon(m):
    n = m.group(1)
    for ext, mime in (("svg", "image/svg+xml"), ("png", "image/png")):
        p = icons / f"{n}.{ext}"
        if p.exists():
            return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()
    raise SystemExit(f"missing icon {n}")


s = re.sub(r"%%ICON_(\w+)%%", icon, s)
for token, name in (
    ("SANS400", "ibm-plex-sans-latin-400-normal"),
    ("SANS600", "ibm-plex-sans-latin-600-normal"),
    ("MONO400", "ibm-plex-mono-latin-400-normal"),
):
    s = s.replace(f"%%FONT_{token}%%", base64.b64encode((fonts / f"{name}.woff2").read_bytes()).decode())
assert "%%" not in s
out.write_text(s)
print(out, len(s))
