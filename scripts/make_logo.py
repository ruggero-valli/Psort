"""Draw Zenith's logo and write every file that shows it (run by the developer after changing the design).

    python scripts/make_logo.py [--font PATH_TO_Lato-Semibold.ttf]

The logo is a Z of stars, brighter the higher they stand, up to the gold star at the zenith. It comes in three
versions, all drawn from the constellation `Z` below:
  docs/logo.svg (= src/zenith_papers/web/logo.svg)   the constellation, where space is limited
  docs/logo-small.svg                               the same for 16-32 px: no middle star, bolder strokes
  docs/logo-full.svg, docs/logo-full-dark.svg        the constellation as the Z of "Zenith" (README)
It also writes the copies drawn inline in the app's top bar (web/index.html, web/pages.js), the window icon
web/logo.png and the installers' icons in packaging/icons (16 and 32 px from the small version).

Needs fontTools and Pillow (pip install fonttools pillow), Inkscape (to render the PNGs) and the Lato font:
the letters of the full logo are stored as outlines, so the SVGs do not depend on any installed font.
"""
import argparse
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DOCS, WEB, ICONS = ROOT / "docs", ROOT / "src/zenith_papers/web", ROOT / "packaging/icons"

# The constellation in a 64x64 box: corners of the Z, plus a star on its diagonal, where the line bends.
Z = dict(TL=(13, 21), TR=(51, 11), mid=(26, 34), BL=(8, 54), BR=(56, 43))
ORDER = ("TL", "TR", "mid", "BL", "BR")  # the line draws the Z
# Grey stars from the lowest up: (name, radius, colour key, opacity in the inline copies). TR is the gold star.
DOTS = [("BL", 3.2, "s1", .4), ("BR", 3.6, "s1", .5), ("mid", 4.2, "s2", .6), ("TL", 4.8, "s3", .75)]
GOLD = "#e0a800"
THEMES = {  # the app's colours (style.css) for text, accent and stars
    "light": dict(fg="#1f2328", accent="#2f5fb3", s1="#8a919a", s2="#7a828c", s3="#5b636d"),
    "dark": dict(fg="#e4e6e9", accent="#7fa7ec", s1="#6f7780", s2="#848c96", s3="#a3abb4"),
}


def num(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def star(cx, cy, r):
    """A five-pointed star of outer radius r, one point up."""
    pts = []
    for i in range(10):
        a, rr = -math.pi / 2 + i * math.pi / 5, r if i % 2 == 0 else r * 0.45
        pts.append(f"{num(cx + rr * math.cos(a))} {num(cy + rr * math.sin(a))}")
    return "M" + "L".join(pts) + "z"


def constellation(theme=None, k=1, ox=0, oy=0, stroke=3, dot=1, star_r=10, mid=True, inline=False):
    """SVG elements of the constellation scaled by k and moved by (ox, oy). inline: grey stars in currentColor."""
    p = {n: (ox + x * k, oy + y * k) for n, (x, y) in Z.items()}
    accent = theme["accent"] if theme else THEMES["light"]["accent"]
    out = [f'<path d="M{" ".join(f"{num(p[n][0])} {num(p[n][1])}" for n in ORDER)}" fill="none" stroke="{accent}" '
           f'stroke-width="{num(stroke * k)}" stroke-linecap="round" stroke-linejoin="round"/>']
    for n, r, c, op in DOTS:
        if n == "mid" and not mid:
            continue
        fill = f'fill="currentColor" opacity="{str(op).lstrip("0")}"' if inline else f'fill="{theme[c]}"'
        out.append(f'<circle cx="{num(p[n][0])}" cy="{num(p[n][1])}" r="{num(r * dot * k)}" {fill}/>')
    out.append(f'<path d="{star(*p["TR"], star_r * k)}" fill="{GOLD}"/>')
    return out


def svg(view_box, comment, elements):
    body = "".join(f"\n  {e}" for e in elements)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}">\n  <!-- {comment} -->{body}\n</svg>\n'


def text_outline(font_path, text, size, x, baseline):
    """The outlines of `text` as one SVG path, and the font's cap height at this size."""
    font = TTFont(font_path)
    glyphs, cmap, upm = font.getGlyphSet(), font.getBestCmap(), font["head"].unitsPerEm
    s, cx, d = size / upm, 0, []
    for ch in text:
        name = cmap[ord(ch)]
        pen = SVGPathPen(glyphs)
        glyphs[name].draw(TransformPen(pen, (s, 0, 0, -s, x + cx * s, baseline)))
        d.append(re.sub(r"-?\d+\.\d+", lambda m: f"{float(m.group()):.2f}".rstrip("0").rstrip("."),
                        pen.getCommands()))
        cx += font["hmtx"][name][0]
    return " ".join(d), x + cx * s, font["OS/2"].sCapHeight * s


def full_logo(font_path, theme, dark):
    """The constellation as the capital Z, "enith" after it, on the same baseline."""
    size, baseline = 54, 60
    _, _, cap = text_outline(font_path, "e", size, 0, 0)
    top, bottom = min(Z["TL"][1], Z["TR"][1]), max(Z["BL"][1], Z["BR"][1])
    k = cap / (bottom - top) * 1.08  # a little taller than the capitals: stars stand out of the line
    ox, oy = 7 - Z["BL"][0] * k, baseline - bottom * k + 0.5
    d, end, _ = text_outline(font_path, "enith", size, ox + Z["BR"][0] * k + 7, baseline)
    elements = constellation(theme, k, ox, oy, stroke=4.6, dot=1.15) + [f'<path d="{d}" fill="{theme["fg"]}"/>']
    which = " for dark backgrounds" if dark else ""
    return svg(f"0 6 {math.ceil(end + 4)} 60",
               f"Zenith logo, full version{which}: the Z is the constellation of logo.svg", elements)


def render(src, out, size):
    subprocess.run(["inkscape", str(src), "-o", str(out), "-w", str(size), "-h", str(size)],
                   check=True, capture_output=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--font", help="Lato Semibold (.ttf); found with fc-match if omitted")
    font = ap.parse_args().font or subprocess.run(["fc-match", "-f", "%{file}", "Lato:semibold"],
                                                  capture_output=True, text=True, check=True).stdout
    if "Lato-Semibold" not in Path(font).name:
        raise SystemExit(f"Lato Semibold not found (fc-match gave {font}); pass it with --font")

    light = THEMES["light"]
    logo = svg("0 0 64 64", "Zenith logo: a Z of stars, brighter the higher they stand, up to the gold star "
               "at the zenith", constellation(light))
    (DOCS / "logo.svg").write_text(logo)
    (WEB / "logo.svg").write_text(logo)
    (DOCS / "logo-small.svg").write_text(svg(
        "0 0 64 64", "Zenith logo for 16-32 px (favicon, small icons): logo.svg without its middle star, "
        "with bolder strokes", constellation(light, stroke=5, dot=1.35, star_r=11, mid=False)))
    for name, theme in THEMES.items():
        dark = name == "dark"
        (DOCS / f"logo-full{'-dark' if dark else ''}.svg").write_text(full_logo(font, theme, dark))

    inline = "".join(constellation(inline=True))
    for page in (WEB / "index.html", WEB / "pages.js"):
        text, n = re.subn(r'(<svg[^>]*viewBox="0 0 64 64" aria-hidden="true">).*?(</svg>)',
                          lambda m: m.group(1) + inline + m.group(2), page.read_text(), count=1)
        if n != 1:
            raise SystemExit(f"{page}: the inline logo was not found")
        page.write_text(text)

    with tempfile.TemporaryDirectory() as tmp:
        pngs = {}
        for size in (16, 32, 48, 64, 128, 256, 512):
            pngs[size] = Path(tmp) / f"{size}.png"
            render(DOCS / ("logo-small.svg" if size <= 32 else "logo.svg"), pngs[size], size)
        for size in (16, 32, 64, 128, 256, 512):
            shutil.copy(pngs[size], ICONS / f"zenith-{size}.png")
        shutil.copy(pngs[256], WEB / "logo.png")
        img = {s: Image.open(p).convert("RGBA") for s, p in pngs.items()}
        ico = (16, 32, 48, 64, 128)
        img[256].save(ICONS / "zenith.ico", sizes=[(s, s) for s in ico + (256,)],
                      append_images=[img[s] for s in ico], bitmap_format="png")
        img[512].save(ICONS / "zenith.icns", append_images=[img[s] for s in (16, 32, 64, 128, 256)])
    print("Wrote the logo SVGs (docs/, web/), the inline copies, web/logo.png and packaging/icons/.")


if __name__ == "__main__":
    main()
