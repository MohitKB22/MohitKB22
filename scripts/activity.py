"""Draws activity.svg and stats.svg from live GitHub data. Standard library only.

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
BG, INK, DIM = "#e4e6e8", "#111416", "#565c61"
LEVELS = {"NONE": "#cfd3d6", "FIRST_QUARTILE": "#a3a9ae", "SECOND_QUARTILE": "#5f666b", "THIRD_QUARTILE": "#22272a", "FOURTH_QUARTILE": "#ff5a1f"}
BAR = ["#ff5a1f", "#111416", "#5f666b", "#9aa0a5", "#ffb08f", "#c3c8cc"]
QUERY = """query($login:String!){user(login:$login){
followers{totalCount}
repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC){totalCount nodes{isFork languages(first:20){edges{size node{name}}}}}
contributionsCollection{totalCommitContributions totalPullRequestContributions
contributionCalendar{totalContributions weeks{contributionDays{date weekday contributionLevel}}}}}}"""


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
    (out_dir / "stats.svg").write_text(draw_stats(data))
