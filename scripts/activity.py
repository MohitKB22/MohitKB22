"""Draws stats.svg, charts.svg and activity.svg from live GitHub data. Standard library only.

    GITHUB_TOKEN=... python scripts/activity.py dist
"""
import datetime as dt
import html
import json
import os
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
LOGIN = json.loads((HERE / "profile.json").read_text())["handle"]
FONTS = json.loads((HERE / "activity-fonts.json").read_text())
BG, INK, DIM, HOT = "#e4e6e8", "#111416", "#565c61", "#ff5a1f"
LEVELS = {"NONE": "#cfd3d6", "FIRST_QUARTILE": "#a3a9ae", "SECOND_QUARTILE": "#5f666b", "THIRD_QUARTILE": "#22272a", "FOURTH_QUARTILE": "#ff5a1f"}
BAR = ["#ff5a1f", "#111416", "#5f666b", "#9aa0a5", "#ffb08f", "#c3c8cc"]
QUERY = """query($login:String!){user(login:$login){
followers{totalCount}
repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC){totalCount nodes{isFork languages(first:20){edges{size node{name}}}}}
contributionsCollection{totalCommitContributions totalPullRequestContributions
contributionCalendar{totalContributions weeks{contributionDays{date weekday contributionCount contributionLevel}}}}}}"""


def fetch():
    req = urllib.request.Request("https://api.github.com/graphql",
                                 json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
                                 {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": LOGIN})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        sys.exit(f"GitHub API error: {body['errors']}")
    return body["data"]["user"]


def text(x, y, s, size, font, fill, anchor="start", ls=0):
    fam = "Bar,Impact,sans-serif" if font == "Bar" else f"{font},monospace"
    return f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" letter-spacing="{ls}">{html.escape(s)}</text>'


def panel(height, title, note, label, parts):
    css = "".join(f"@font-face{{font-family:{k};src:url(data:font/woff2;base64,{v})}}" for k, v in FONTS.items())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 {height}" width="880" height="{height}" role="img" aria-label="{html.escape(label)}"><style>{css}</style>'
            f'<rect width="880" height="{height}" rx="6" fill="{BG}"/><rect x="12" y="12" width="856" height="{height - 24}" fill="none" stroke="{INK}" stroke-width="2.5"/><rect x="12" y="12" width="856" height="38" fill="{INK}"/>'
            + text(28, 38, title, 21, "Bar", BG, ls=1.5) + text(852, 36, note, 12.5, "M7", BG, "end") + "".join(parts) + "</svg>")


def languages(user):
    """Share of code by bytes across public, non-fork repos: top five, then the rest."""
    size = {}
    for repo in user["repositories"]["nodes"]:
        if not repo["isFork"]:
            for e in repo["languages"]["edges"]:
                size[e["node"]["name"]] = size.get(e["node"]["name"], 0) + e["size"]
    total = sum(size.values()) or 1
    ranked = sorted(((n, 100 * v / total) for n, v in size.items()), key=lambda t: -t[1])
    rest = sum(v for _, v in ranked[5:])
    return ranked[:5] + ([("Other", rest)] if rest >= .05 else [])


def draw_stats(user):
    c = user["contributionsCollection"]
    cells = [("CONTRIBUTIONS", c["contributionCalendar"]["totalContributions"]), ("COMMITS", c["totalCommitContributions"]),
             ("PULL REQUESTS", c["totalPullRequestContributions"]), ("PUBLIC REPOS", user["repositories"]["totalCount"]),
             ("FOLLOWERS", user["followers"]["totalCount"])]
    out = []
    w = 856 / len(cells)
    for i, (name, value) in enumerate(cells):
        x = 12 + i * w
        if i == 0:
            out.append(f'<rect x="13.25" y="50" width="{w - 1.25:.1f}" height="84" fill="#ff5a1f"/>')
        else:
            out.append(f'<path d="M{x:.1f} 50V134" stroke="{INK}" stroke-width="2.5"/>')
        out.append(text(f"{x + 16:.1f}", 73, name, 11.5, "M7", INK if i == 0 else DIM))
        out.append(text(f"{x + 16:.1f}", 119, f"{value:,}", 46, "Bar", INK))
    out.append(f'<path d="M12 134H868" stroke="{INK}" stroke-width="2.5"/>')
    out.append(text(28, 164, "LANGUAGES", 21, "Bar", INK))
    langs, x = languages(user), 136.0
    for (name, pct), col in zip(langs, BAR):
        width = 716 * pct / 100
        out.append(f'<rect x="{x:.1f}" y="148" width="{width:.1f}" height="18" fill="{col}"/>')
        x += width
    out.append(f'<rect x="136" y="148" width="716" height="18" fill="none" stroke="{INK}" stroke-width="2"/>')
    x = 28.0
    gap = max(12, (824 - sum(17 + 7.3 * len(f"{n} {p:.1f}%") for n, p in langs)) / max(1, len(langs) - 1))
    for (name, pct), col in zip(langs, BAR):
        s = f"{name} {pct:.1f}%"
        out.append(f'<rect x="{x:.1f}" y="183" width="11" height="11" fill="{col}"/>' + text(f"{x + 17:.1f}", 193, s, 12, "M4", INK))
        x += 17 + 7.3 * len(s) + gap
    label = "GitHub stats. " + ", ".join(f"{n.lower()}: {v}" for n, v in cells) + ". Languages: " + ", ".join(f"{n} {p:.1f}%" for n, p in langs)
    return panel(222, "GITHUB STATS", "ACTIVITY COUNTS: LAST 12 MONTHS", label, out)


def draw_charts(cal):
    """Month columns, weekday bars and a 30-day line. Orange marks the peak in each."""
    days = [(dt.date.fromisoformat(d["date"]), d["contributionCount"]) for w in cal["weeks"] for d in w["contributionDays"]]
    last = days[-1][0]
    out = []
    rule = lambda d: out.append(f'<path d="{d}" stroke="{INK}" stroke-width="2.5" fill="none"/>')
    fill = lambda v, top: HOT if v and v == top else INK

    # By month: the last 12 calendar months, this one included.
    keys = [((last.year * 12 + last.month - 1 - i) // 12, (last.month - 1 - i) % 12 + 1) for i in range(11, -1, -1)]
    months = [sum(n for d, n in days if (d.year, d.month) == k) for k in keys]
    top, base, step = max(months), 214, 508 / 12
    out.append(text(28, 75, "BY MONTH", 11.5, "M7", DIM))
    for i, ((y, m), v) in enumerate(zip(keys, months)):
        mid = 28 + step * (i + .5)
        h = 104 * v / (top or 1)
        if v:
            out.append(f'<rect class="u" style="animation-delay:{i * .05:.2f}s" x="{mid - 12:.1f}" y="{base - h:.1f}" width="24" height="{h:.1f}" fill="{fill(v, top)}"/>')
            out.append(text(f"{mid:.1f}", f"{base - h - 6:.1f}", str(v), 12, "M7", INK, "middle"))
        out.append(text(f"{mid:.1f}", base + 16, dt.date(y, m, 1).strftime("%b").upper(), 11, "M4", DIM, "middle"))
    out.append(f'<path d="M28 {base}H536" stroke="{INK}" stroke-width="1.5"/>')

    # By weekday.
    rule("M552 50V244")
    week = [sum(n for d, n in days if d.weekday() == k) for k in range(7)]
    top = max(week)
    out.append(text(568, 75, "BY WEEKDAY", 11.5, "M7", DIM))
    for k, v in enumerate(week):
        y = 86 + k * 21
        w = 196 * v / (top or 1)
        out.append(text(568, y + 11, ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"][k], 11, "M4", DIM))
        out.append(f'<rect class="r" style="animation-delay:{k * .06:.2f}s" x="604" y="{y}" width="{w:.1f}" height="13" fill="{fill(v, top)}"/>')
        out.append(text(f"{612 + w:.1f}", y + 11, str(v), 12, "M7", INK))

    # Last 30 days.
    rule("M12 244H868")
    recent = days[-30:]
    top, base = max(n for _, n in recent), 374
    out.append(text(28, 269, "LAST 30 DAYS", 11.5, "M7", DIM))
    out.append(text(852, 269, f"{sum(n for _, n in recent)} CONTRIBUTIONS", 11.5, "M7", INK, "end"))
    pts = [(36 + 808 * i / (len(recent) - 1), base - 74 * n / (top or 1)) for i, (_, n) in enumerate(recent)]
    line = "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    out.append(f'<path d="M{pts[0][0]:.1f} {base}L{line}L{pts[-1][0]:.1f} {base}Z" fill="#cfd3d6"/>')
    out.append(f'<path d="M28 {base}H852" stroke="{INK}" stroke-width="1.5"/>')
    out.append(f'<path class="d" pathLength="1" d="M{line}" stroke="{INK}" stroke-width="2" stroke-linejoin="round" fill="none"/>')
    if top:
        i = max(range(len(recent)), key=lambda j: recent[j][1])
        x, y = pts[i]
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{HOT}" stroke="{BG}" stroke-width="2"/>')
        side = "end" if x > 700 else "start"
        out.append(text(f"{x + (-12 if side == 'end' else 12):.1f}", f"{y + 4:.1f}", f"{top} ON {recent[i][0].strftime('%d %b').upper()}", 12, "M7", INK, side))
    for i in (0, 7, 14, 21, len(recent) - 1):
        anchor = "start" if i == 0 else "end" if i == len(recent) - 1 else "middle"
        x = 28 if i == 0 else 852 if anchor == "end" else pts[i][0]
        out.append(text(f"{x:.1f}", base + 16, recent[i][0].strftime("%d %b").upper(), 11, "M4", DIM, anchor))

    motion = ("@keyframes u{from{transform:scaleY(0)}}@keyframes r{from{transform:scaleX(0)}}@keyframes d{from{stroke-dasharray:0 1}to{stroke-dasharray:1 0}}"
              ".u,.r{transform-box:fill-box;animation:u .7s ease-out backwards}.u{transform-origin:bottom}.r{transform-origin:left;animation-name:r}.d{animation:d 1.4s ease-out}"
              "@media (prefers-reduced-motion:reduce){.u,.r,.d{animation:none}}")
    label = "Contributions by month: " + ", ".join(f"{dt.date(y, m, 1):%b} {v}" for (y, m), v in zip(keys, months)) + ". By weekday, Monday first: " + ", ".join(map(str, week))
    return panel(414, "SHIPPING VOLUME", "CONTRIBUTIONS", label, [f"<style>{motion}</style>"] + out)


def draw(cal):
    total, weeks = cal["totalContributions"], cal["weeks"]
    out = []

    step = (824 + 3) / len(weeks)
    # Label each month where it starts, dropping one with under three weeks showing.
    names = [dt.date.fromisoformat(w["contributionDays"][0]["date"]).strftime("%b").upper() for w in weeks]
    starts = [i for i in range(len(names)) if i == 0 or names[i] != names[i - 1]]
    for i, following in zip(starts, starts[1:] + [len(names)]):
        if following - i >= 3:
            out.append(text(f"{28 + i * step:.1f}", 71, names[i], 11, "M4", DIM))
    for i, week in enumerate(weeks):
        x = 28 + i * step
        for d in week["contributionDays"]:
            out.append(f'<rect x="{x:.1f}" y="{80 + d["weekday"] * 15:.1f}" width="{step - 3:.1f}" height="12" fill="{LEVELS[d["contributionLevel"]]}"/>')
    out.append(text(28, 201, "UPDATED " + dt.date.today().strftime("%d %b %Y").upper(), 11, "M4", DIM))
    out.append(text(740, 201, "LESS", 11, "M4", DIM, "end"))
    for i, c in enumerate(LEVELS.values()):
        out.append(f'<rect x="{748 + i * 15}" y="191" width="12" height="12" fill="{c}"/>')
    out.append(text(827, 201, "MORE", 11, "M4", DIM))
    note = f"{total:,} CONTRIBUTIONS IN 12 MONTHS"
    return panel(222, "ACTIVITY", note, f"GitHub activity: {note.lower()}", out)


if __name__ == "__main__":
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    data = fetch()
    (out_dir / "activity.svg").write_text(draw(data["contributionsCollection"]["contributionCalendar"]))
    (out_dir / "charts.svg").write_text(draw_charts(data["contributionsCollection"]["contributionCalendar"]))
    (out_dir / "stats.svg").write_text(draw_stats(data))
