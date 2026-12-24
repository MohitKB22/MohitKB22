"""Builds every static panel in assets/ plus the README.

    pip install -r scripts/requirements.txt
    python scripts/build.py

Edit profile.json, run this, commit. The stats, charts and activity panels are separate: see activity.py.
"""
import base64, html, io, json, random
from pathlib import Path

import cv2
import numpy as np
from fontTools import subset
from fontTools.ttLib import TTFont

HERE = Path(__file__).parent
ROOT = HERE.parent
OUT = ROOT / "assets"
CFG = json.loads((HERE / "profile.json").read_text())
ICONS = json.loads((HERE / "icons.json").read_text())

W = 880
BG, INK, DIM, SOFT, HOT = "#e4e6e8", "#111416", "#565c61", "#33383c", "#ff5a1f"
FONTS = {"Bar": "barlow-condensed-800.woff2", "M4": "jetbrains-mono-400.woff2", "M7": "jetbrains-mono-700.woff2"}


def font_css(used):
    """Embed only the glyphs a panel uses, so it renders the same everywhere."""
    css = ""
    for name, chars in sorted(used.items()):
        font = TTFont(HERE / "fonts" / FONTS[name])
        opts = subset.Options(flavor="woff2", layout_features=["kern"], notdef_outline=True)
        sub = subset.Subsetter(opts)
        sub.populate(text="".join(sorted(chars)))
        sub.subset(font)
        font.flavor = "woff2"
        buf = io.BytesIO()
        font.save(buf)
        css += f"@font-face{{font-family:{name};src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()})}}"
    return css


class Panel:
    def __init__(self, h, w=W, x0=0):
        self.h, self.w, self.x0 = h, w, x0
        self.parts, self.used, self.css = [], {}, ""

    def add(self, s):
        self.parts.append(s)

    def rect(self, x, y, w, h, fill="none", stroke=None, sw=2.5, extra=""):
        s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"{s}{extra}/>')

    def line(self, x1, y1, x2, y2, sw=2.5):
        self.add(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{INK}" stroke-width="{sw}"/>')

    def text(self, x, y, s, size, font="M4", fill=INK, anchor="start", ls=0):
        self.used.setdefault(font, set()).update(s)
        fam = {"Bar": "Bar,Impact,sans-serif"}.get(font, f"{font},monospace")
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        l = f' letter-spacing="{ls}"' if ls else ""
        self.add(f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" fill="{fill}"{a}{l}>{html.escape(s)}</text>')

    def icon(self, key, x, y, size):
        self.add(f'<path transform="translate({x} {y}) scale({size / 24})" d="{ICONS[key]}" fill="{INK}"/>')

    def arrow(self, x, y, size=18):
        self.add(f'<path d="M{x} {y}l{size}-{size}m-{size * .78:.1f} 0h{size * .78:.1f}v{size * .78:.1f}" stroke="{INK}" stroke-width="3" fill="none"/>')

    def bar(self, title, note=""):
        self.rect(12, 12, 856, 38, INK)
        self.text(28, 38, title, 21, "Bar", BG, ls=1.5)
        if note:
            self.text(852, 36, note, 12.5, "M7", BG, "end")

    def save(self, name, label):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{self.x0} 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" aria-label="{html.escape(label)}">'
               f"<style>{font_css(self.used)}{self.css}</style>" + "".join(self.parts) + "</svg>")
        path = OUT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(svg)


def label(h, top=True, bottom=True):
    """A sheet of label stock. Open-ended pieces stack into one panel."""
    p = Panel(h)
    y0, y1 = (0 if top else -20), (h if bottom else h + 20)
    p.add(f'<rect x="0" y="{y0}" width="880" height="{y1 - y0}" rx="6" fill="{BG}"/>')
    fy0, fy1 = (12 if top else -20), (h - 12 if bottom else h + 20)
    p.rect(12, fy0, 856, fy1 - fy0, stroke=INK)
    return p


def portrait(p, x0, y0, cols, rows, c, box):
    """Halftone: cut the figure out, then size each dot by how dark the photo is."""
    im = cv2.imread(str(HERE / "portrait.jpg"))
    m = np.full(im.shape[:2], cv2.GC_PR_BGD, np.uint8)
    m[:70] = 0
    m[:560, :270] = 0
    m[:560, 650:] = 0
    likely = [[350, 130], [570, 130], [590, 260], [540, 380], [640, 480], [740, 600], [770, 1099], [70, 1099], [90, 800], [170, 540], [330, 430], [345, 380], [330, 250]]
    sure = [[370, 190], [540, 130], [560, 250], [530, 420], [660, 540], [720, 900], [720, 1099], [120, 1099], [180, 600], [350, 480], [370, 370]]
    cv2.fillPoly(m, [np.array(likely)], cv2.GC_PR_FGD)
    cv2.fillPoly(m, [np.array(sure)], cv2.GC_FGD)
    cv2.setRNGSeed(1)
    cv2.grabCut(im, m, None, np.zeros((1, 65)), np.zeros((1, 65)), 6, cv2.GC_INIT_WITH_MASK)
    figure = ((m == 1) | (m == 3)).astype(np.float32)
    lum = (im @ np.array([.2, .4, .4])).astype(np.uint8)
    lum = cv2.createCLAHE(3.2, (6, 6)).apply(lum).astype(np.float32) / 255
    x, y, w, h = box
    small = lambda a: cv2.resize(a[y:y + h, x:x + w], (cols, rows), interpolation=cv2.INTER_AREA)
    tone, fig = small(lum), small(figure)
    dots = {HOT: [], INK: []}
    for j in range(rows):
        for i in range(cols):
            cx, cy = x0 + (i + .5 * (j % 2)) * c, y0 + j * c * .87
            if fig[j, i] < .5:
                if ((i - cols * .5) ** 2 + (j - rows * .4) ** 2) ** .5 < cols * .4:
                    dots[HOT].append((cx, cy, c * .40))
                continue
            r = (1 - min(1, tone[j, i] * 1.15)) ** .6 * c * .62
            if r > .4:
                dots[INK].append((cx, cy, r))
    for col, pts in dots.items():
        d = "".join(f"M{a - r:.1f} {b:.1f}a{r:.1f} {r:.1f} 0 1 0 {2 * r:.1f} 0a{r:.1f} {r:.1f} 0 1 0-{2 * r:.1f} 0" for a, b, r in pts)
        p.add(f'<path fill="{col}" d="{d}"/>')


def hero():
    p = label(470)
    portrait(p, 496, 34, 90, 118, 4.12, (130, 60, 680, 756))
    p.rect(12, 12, 856, 446, stroke=INK)
    p.line(490, 12, 490, 458)
    p.rect(12, 12, 478, 40, INK)
    p.text(28, 39, "FORWARD DEPLOYED", 21, "Bar", BG, ls=1.5)
    p.text(474, 37, f"HANDLE: {CFG['handle'].upper()}", 12.5, "M7", BG, "end")
    first, last = CFG["name"].upper().split()
    p.text(26, 152, first, 122, "Bar")
    p.text(26, 246, last, 122, "Bar")
    p.line(12, 266, 490, 266)
    p.text(28, 288, "CONTENTS", 11.5, "M7", DIM)
    for i, s in enumerate(CFG["contents"]):
        p.text(28, 310 + 20 * i, s, 14)
    p.line(12, 348, 490, 348)
    p.rect(250, 348, 240, 110, HOT, INK)
    for x, k, col in ((28, "from", DIM), (266, "to", INK)):
        p.text(x, 371, f"SHIP {k.upper()}", 11.5, "M7", col)
        p.text(x, 404, CFG[k][0], 30, "Bar")
        p.text(x, 431, CFG[k][1], 13, "M7" if k == "to" else "M4")
    p.save("hero.svg", CFG["alt"])


def projects():
    """Header, then two images per row: the row opens the repo, the badge opens the demo."""
    n = len(CFG["projects"])
    h = label(50, bottom=False)
    h.bar("MANIFEST", f"{n} ITEMS SHIPPED")
    h.save("manifest/top.svg", f"Manifest: {n} projects shipped")
    split, tags = 742, []
    for i, q in enumerate(CFG["projects"]):
        final = i == n - 1
        ht = 74 if final else 62
        slug = q["name"].lower().replace(" ", "-")
        for part, x0, w in (("repo", 0, split), ("demo", split, W - split)):
            p = label(ht, top=False, bottom=final)
            p.x0, p.w = x0, w
            if not final:
                p.line(12, 61.25, 868, 61.25, 1.5)
            if part == "repo":
                p.text(28, 41, q["name"].upper(), 29, "Bar")
                p.text(232, 37, q["about"], 12, fill=SOFT)
                p.save(f"manifest/{slug}.svg", f"{q['name']}: {q['about']}")
            else:
                live = q["badge"] == "LIVE"
                p.rect(752, 18, 100, 27, HOT if live else "none", INK, 2)
                p.text(764, 37, q["badge"], 13, "M7")
                p.arrow(832, 36.5, 9)
                p.save(f"manifest/{slug}-{q['badge'].lower()}.svg", f"{q['name']}, {q['badge'].lower()}")
        tags.append((q["repo"], f"manifest/{slug}.svg", f"{q['name']}: {q['about']}", split))
        tags.append((q["link"], f"manifest/{slug}-{q['badge'].lower()}.svg", f"Open {q['name']} ({q['badge'].lower()})", W - split))
    return tags


def tracking():
    rows = CFG["tracking"]
    n = len(rows)
    h = 66 + n * 30 + 52
    p = label(h)
    p.bar("TRACKING", "LATEST FIRST")
    p.line(36, 76, 36, 76 + (n - 1) * 30)
    for i, (what, when) in enumerate(rows):
        y = 80 + i * 30
        p.rect(29, y - 11, 14, 14, HOT if i == 0 else BG, INK)
        p.text(60, y, what, 13.5, "M7" if i == 0 else "M4")
        p.text(852, y, when, 12.5, "M4", DIM, "end")
    y = h - 52
    p.line(12, y, 868, y)
    p.text(28, y + 27, "CERTIFIED", 21, "Bar")
    p.text(136, y + 25, CFG["certified"], 12.5)
    p.save("tracking.svg", "Tracking. " + " ".join(f"{a} ({b})." for a, b in rows) + " Certified: " + CFG["certified"])


def stack():
    p = label(188)
    p.bar("PACKED WITH")
    for i, (group, items) in enumerate(CFG["stack"].items()):
        y = 74 + i * 40
        p.text(28, y + 4, group.upper(), 21, "Bar")
        for k, (name, key) in enumerate(items):
            p.icon(key, 136 + k * 182, y - 13, 18)
            p.text(163 + k * 182, y + 2, name, 14)
        if i < 2:
            p.line(12, y + 19, 868, y + 19, 1)
    p.save("stack.svg", "Packed with. " + " ".join(f"{g}: {', '.join(n for n, _ in it)}." for g, it in CFG["stack"].items()))


def contact():
    p = label(112, bottom=False)
    rng, x = random.Random(5), 30
    while x < 440:
        w = rng.choice([1.5, 1.5, 3, 4.5])
        p.rect(round(x, 1), 28, w, 58, INK)
        x += w + rng.choice([1.5, 3, 3, 4.5])
    p.css = ("@keyframes s{0%,55%{transform:translateX(0);opacity:0}58%{opacity:1}92%{opacity:1}95%,100%{transform:translateX(414px);opacity:0}}"
             ".s{animation:s 6s linear infinite}@media (prefers-reduced-motion:reduce){.s{animation:none;opacity:0}}")
    p.rect(28, 22, 3, 70, HOT, extra=' class="s" opacity="0"')
    p.line(464, 12, 464, 112)
    p.text(484, 38, "RETURN ADDRESS", 11.5, "M7", DIM)
    p.text(484, 67, CFG["ask"], 25.5, "Bar")
    p.text(484, 92, CFG["email"], 13.5, "M7")
    p.save("contact/top.svg", f"{CFG['ask']} {CFG['email']}")
    tags = []
    for i, (name, url) in enumerate(CFG["links"]):
        p = label(80, top=False)
        p.x0, p.w = i * 220, 220
        a, b = max(12, i * 220), min(868, (i + 1) * 220)
        p.rect(a, 1.25, b - a, 66.75, HOT if i == 0 else BG, INK)
        p.rect(12, -20, 856, 88, stroke=INK)
        p.text(a + 16, 45, name.upper(), 29, "Bar", ls=1)
        p.arrow(b - 34, 43, 16)
        p.save(f"contact/{name.lower()}.svg", name)
        tags.append((url, f"contact/{name.lower()}.svg", name, 220))
    return tags


def img(src, alt, width="100%"):
    return f'<img align="top" src="{src}" alt="{html.escape(alt)}" width="{width}">'


def readme(rows, links):
    pct = lambda w: f"{int(w / W * 10000) / 100}%"
    alt = lambda f: html.unescape((OUT / f).read_text().split('aria-label="')[1].split('"')[0])
    whole = lambda f: img(f"assets/{f}", alt(f))
    linked = lambda t: "".join(f'<a href="{u}">{img("assets/" + f, a, pct(w))}</a>' for u, f, a, w in t)
    live = f"https://raw.githubusercontent.com/{CFG['handle']}/{CFG['handle']}/output"
    pairs = [rows[i:i + 2] for i in range(0, len(rows), 2)]
    blocks = [
        whole("hero.svg"),
        whole("manifest/top.svg") + "<br>" + "<br>".join(linked(p) for p in pairs),
        whole("tracking.svg"),
        whole("stack.svg"),
        f'<a href="https://github.com/{CFG["handle"]}?tab=repositories">{img(live + "/stats.svg", "GitHub stats: contributions, commits, pull requests, repos, followers and languages, updated daily")}</a>',
        f'<a href="https://github.com/{CFG["handle"]}">{img(live + "/charts.svg", "Contributions by month, by weekday and over the last 30 days, updated daily")}</a>',
        f'<a href="https://github.com/{CFG["handle"]}">{img(live + "/activity.svg", "GitHub contributions over the last 12 months, updated daily")}</a>',
        whole("contact/top.svg") + "<br>" + linked(links),
    ]
    views = f"https://komarev.com/ghpvc/?username={CFG['handle']}&label=PROFILE+VIEWS&color=ff5a1f&style=for-the-badge"
    footer = f'<p align="center"><img src="{html.escape(views)}" alt="Profile views" height="30"></p>'
    (ROOT / "README.md").write_text("<!-- Generated by scripts/build.py. Edit scripts/profile.json instead. -->\n"
                                    + "\n\n".join([f"<p>{b}</p>" for b in blocks] + [footer]) + "\n")


if __name__ == "__main__":
    hero()
    tracking()
    stack()
    readme(projects(), contact())
