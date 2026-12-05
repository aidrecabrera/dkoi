from __future__ import annotations

import argparse
import base64
import io
import re
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

THEMES = {"light": ("#000000", "#ffffff"), "dark": ("#ffffff", "#000000")}

FIGURE_CSS = """
text { font-family: "Routed Gothic Narrow", sans-serif; fill: INK; }
.o { fill: none; stroke: INK; stroke-width: 0.5; stroke-linejoin: round; stroke-linecap: round; }
.of { fill: PAPER; stroke: INK; stroke-width: 0.5; stroke-linejoin: round; }
.box { fill: PAPER; stroke: INK; stroke-width: 0.5; }
.w { fill: none; stroke: INK; stroke-width: 0.35; stroke-linejoin: round; }
.wa { fill: none; stroke: INK; stroke-width: 0.35; stroke-linejoin: round; marker-end: url(#ad-arrow); }
.hid { fill: none; stroke: INK; stroke-width: 0.25; stroke-dasharray: 1.4 0.7; }
.panel { fill: none; stroke: INK; stroke-width: 0.25; stroke-dasharray: 2 1; }
.t { fill: none; stroke: INK; stroke-width: 0.18; stroke-linecap: round; }
.cl { fill: none; stroke: INK; stroke-width: 0.18; stroke-dasharray: 5 0.8 0.9 0.8; }
.cut { fill: none; stroke: INK; stroke-width: 0.5; stroke-dasharray: 5 1 1 1; }
.ld { fill: none; stroke: INK; stroke-width: 0.18; marker-end: url(#ad-leader); }
.dim { fill: none; stroke: INK; stroke-width: 0.18; marker-start: url(#ad-dim); }
.ev { fill: none; stroke: INK; stroke-width: 0.18; stroke-dasharray: 1 0.7; }
.grid { fill: none; stroke: INK; stroke-width: 0.13; }
.hatch { fill: url(#ad-hatch); stroke: INK; stroke-width: 0.35; }
.grain { fill: url(#ad-dots); stroke: INK; stroke-width: 0.35; }
.gap { fill: PAPER; stroke: INK; stroke-width: 0.35; stroke-dasharray: 0.6 0.5; }
.solid { fill: INK; stroke: INK; stroke-width: 0.35; }
.dot { fill: INK; }
.knock { fill: PAPER; }
.lbl { font-size: 3px; }
.lbl-s { font-size: 2.82px; }
.ttl { font-size: 3.2px; font-family: "Routed Gothic", sans-serif; }
.inv { fill: PAPER; }
.code { font-family: "Letter Gothic Code", monospace; }
"""


def figure_css(ink: str, paper: str, transparent: bool) -> str:
    css = FIGURE_CSS
    if transparent:  # no card behind a box: the page shows through
        for cls in (".of", ".box", ".gap"):
            css = re.sub(rf"^\{cls} {{ fill: PAPER;", f"{cls} {{ fill: none;", css, flags=re.M)
    return css.replace("INK", ink).replace("PAPER", paper)


FONTS = (
    ("Routed Gothic Narrow", "routed-gothic-narrow.ttf"),
    ("Routed Gothic", "routed-gothic.ttf"),
    ("Letter Gothic Code", "LetterGothicCode-R.ttf"),
)


def font_face(family: str, path: Path, text: str) -> str:
    """One @font-face rule holding only the glyphs the figure uses, as WOFF2 or TTF data."""
    font = TTFont(path, recalcTimestamp=False)
    options = subset.Options()
    options.name_IDs = ["*"]
    options.notdef_outline = True
    sub = subset.Subsetter(options)
    sub.populate(text=text + " ")
    sub.subset(font)
    buf = io.BytesIO()
    font.save(buf)
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    return f'@font-face {{ font-family: "{family}"; src: url(data:font/ttf;base64,{data}) format("truetype"); }}'


def export(
    src: Path, out: Path, variant_dir: Path, defs_svg: Path, theme: str = "light", transparent: bool = False
) -> None:
    ink, paper = THEMES[theme]
    svg = src.read_text(encoding="utf-8")
    view = re.search(r'viewBox="([\d.\s-]+)"', svg)
    if not view:
        raise SystemExit(f"{src}: no viewBox")
    x, y, w, h = (float(v) for v in view.group(1).split())
    text = "".join(re.findall(r">([^<>]+)</t", svg))
    faces = "\n".join(font_face(fam, variant_dir / "fonts" / file, text) for fam, file in FONTS)
    defs = re.search(r"<defs>(.*?)</defs>", defs_svg.read_text(encoding="utf-8"), re.S)
    markers = defs.group(1) if defs else ""
    for old, token in (("#000000", "@INK@"), ("#ffffff", "@PAPER@"), ("#000", "@INK@"), ("#fff", "@PAPER@")):
        markers = markers.replace(old, token)
    markers = markers.replace("@INK@", ink).replace("@PAPER@", paper)
    sheet = "" if transparent else f'<rect x="{x - 4}" y="{y - 4}" width="{w + 8}" height="{h + 8}" fill="{paper}"/>\n'
    head = f"<style>\n{faces}\n{figure_css(ink, paper, transparent)}</style>\n<defs>{markers}</defs>\n{sheet}"
    open_tag = re.search(r"<svg\b[^>]*>", svg)
    if not open_tag:
        raise SystemExit(f"{src}: no <svg> element")
    tag = open_tag.group(0)
    tag = re.sub(r'\s(width|height)="[^"]*"', "", tag)
    tag = tag.replace(view.group(0), f'viewBox="{x - 4} {y - 4} {w + 8} {h + 8}"')
    tag = tag[:-1] + f' width="{(w + 8) * 4:.0f}" height="{(h + 8) * 4:.0f}">'
    body = svg[open_tag.end() :]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(tag + "\n" + head + body, encoding="utf-8")
    print(f"wrote {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant-dir", type=Path, required=True, help="tech-docs assets/variants/apollo folder")
    ap.add_argument("--theme", choices=sorted(THEMES), default="light", help="light: black ink; dark: white ink")
    ap.add_argument("--transparent", action="store_true", help="leave out the paper sheet")
    ap.add_argument("pairs", nargs="+", help="SRC.svg:OUT.svg")
    args = ap.parse_args()
    defs_svg = args.variant_dir.parent.parent / "defs.svg"
    for pair in args.pairs:
        src, out = pair.split(":", 1)
        export(Path(src), Path(out), args.variant_dir, defs_svg, args.theme, args.transparent)


if __name__ == "__main__":
    main()
