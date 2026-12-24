"""Draws activity.svg from the real GitHub contribution calendar. Standard library only.

    GITHUB_TOKEN=... python scripts/activity.py dist/activity.svg
    python scripts/activity.py --empty dist/activity.svg    # blank panel, before the first sync
"""
import datetime as dt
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
QUERY = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
totalContributions weeks{contributionDays{date weekday contributionLevel}}}}}}"""


def fetch():
    req = urllib.request.Request("https://api.github.com/graphql",
                                 json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
                                 {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": LOGIN})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        sys.exit(f"GitHub API error: {body['errors']}")
    return body["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def empty():
    today = dt.date.today()
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)
    days = [start + dt.timedelta(days=i) for i in range((today - start).days + 1)]
    cells = [{"date": d.isoformat(), "weekday": (d.weekday() + 1) % 7, "contributionLevel": "NONE"} for d in days]
    return {"totalContributions": None, "weeks": [{"contributionDays": cells[i:i + 7]} for i in range(0, len(cells), 7)]}


def draw(cal):
    total, weeks = cal["totalContributions"], cal["weeks"]
    out = []

    def text(x, y, s, size, font, fill, anchor="start", ls=0):
        fam = "Bar,Impact,sans-serif" if font == "Bar" else f"{font},monospace"
        out.append(f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" letter-spacing="{ls}">{s}</text>')

    out.append(f'<rect width="880" height="222" rx="6" fill="{BG}"/><rect x="12" y="12" width="856" height="198" fill="none" stroke="{INK}" stroke-width="2.5"/><rect x="12" y="12" width="856" height="38" fill="{INK}"/>')
    text(28, 38, "ACTIVITY", 21, "Bar", BG, ls=1.5)
    text(852, 36, "WAITING FOR FIRST SYNC" if total is None else f"{total:,} CONTRIBUTIONS IN 12 MONTHS", 12.5, "M7", BG, "end")
    step = (824 + 3) / len(weeks)
    # Label each month where it starts, dropping one with under three weeks showing.
    names = [dt.date.fromisoformat(w["contributionDays"][0]["date"]).strftime("%b").upper() for w in weeks]
    starts = [i for i in range(len(names)) if i == 0 or names[i] != names[i - 1]]
    for i, following in zip(starts, starts[1:] + [len(names)]):
        if following - i >= 3:
            text(f"{28 + i * step:.1f}", 71, names[i], 11, "M4", DIM)
    for i, week in enumerate(weeks):
        x = 28 + i * step
        for d in week["contributionDays"]:
            out.append(f'<rect x="{x:.1f}" y="{80 + d["weekday"] * 15:.1f}" width="{step - 3:.1f}" height="12" fill="{LEVELS[d["contributionLevel"]]}"/>')
    text(28, 201, "UPDATED " + dt.date.today().strftime("%d %b %Y").upper(), 11, "M4", DIM)
    text(740, 201, "LESS", 11, "M4", DIM, "end")
    for i, c in enumerate(LEVELS.values()):
        out.append(f'<rect x="{748 + i * 15}" y="191" width="12" height="12" fill="{c}"/>')
    text(827, 201, "MORE", 11, "M4", DIM)
    css = "".join(f"@font-face{{font-family:{k};src:url(data:font/woff2;base64,{v})}}" for k, v in FONTS.items())
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 222" width="880" height="222" role="img" aria-label="GitHub activity"><style>{css}</style>{"".join(out)}</svg>'


if __name__ == "__main__":
    target = Path(sys.argv[-1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(draw(empty() if "--empty" in sys.argv else fetch()))
