"""Render the profile card SVGs for github.com/ashwanth2007.

Pulls live numbers from the GitHub GraphQL API, turns the avatar into
coloured ASCII, and writes card-dark.svg, card-light.svg, oss-dark.svg
and oss-light.svg to the output folder.

Usage: GITHUB_TOKEN=... python scripts/card.py --output dist
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import io
import json
import os
import pathlib
import urllib.request

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config" / "profile.json").read_text(encoding="utf-8"))
USER = CONFIG["username"]

THEMES = {
    "dark": {
        "bg": "#0D1117", "panel": "#161B22", "line": "#30363D",
        "text": "#E6EDF3", "muted": "#8B949E", "accent": "#58A6FF",
        "key": "#FFA657", "good": "#3FB950", "warn": "#D29922",
    },
    "light": {
        "bg": "#FFFFFF", "panel": "#F6F8FA", "line": "#D0D7DE",
        "text": "#1F2328", "muted": "#59636E", "accent": "#0969DA",
        "key": "#BC4C00", "good": "#1A7F37", "warn": "#9A6700",
    },
}
MONO = "ui-monospace, 'JetBrains Mono', SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
ASCII_RAMP = " .:-=+*#%@"


def gql(query: str, variables: dict | None = None) -> dict:
    token = os.environ.get("PROFILE_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("set GITHUB_TOKEN")
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-card"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read())
    if data.get("errors"):
        raise SystemExit(json.dumps(data["errors"])[:500])
    return data["data"]


def fetch_stats() -> dict:
    q = """
    query($login: String!) {
      user(login: $login) {
        avatarUrl(size: 160)
        createdAt
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          totalPullRequestReviewContributions
          totalIssueContributions
          restrictedContributionsCount
          contributionCalendar { totalContributions weeks { contributionDays { contributionCount date } } }
        }
        repositoriesContributedTo(first: 1, contributionTypes: [COMMIT, PULL_REQUEST]) { totalCount }
        pullRequests(first: 100, orderBy: {field: CREATED_AT, direction: DESC}) {
          totalCount
          nodes {
            title url state createdAt reviewDecision
            latestReviews(first: 20) { nodes { state } }
            repository { nameWithOwner stargazerCount owner { login } }
          }
        }
      }
    }"""
    u = gql(q, {"login": USER})["user"]
    merged = gql(
        'query($q: String!) { search(query: $q, type: ISSUE, first: 1) { issueCount } }',
        {"q": f"author:{USER} is:pr is:merged -user:{USER}"},
    )["search"]["issueCount"]
    days = [d for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    streak = 0
    for d in reversed(days):
        if d["contributionCount"] > 0:
            streak += 1
        elif d["date"] != dt.date.today().isoformat():
            break
    upstream = [p for p in u["pullRequests"]["nodes"] if p["repository"]["owner"]["login"].lower() != USER.lower()]
    return {"user": u, "merged": merged, "streak": streak, "upstream": upstream}


def avatar_ascii(url: str, cols: int = 30, rows: int = 17) -> list[list[tuple[str, str]]]:
    req = urllib.request.Request(url, headers={"User-Agent": "profile-card"})
    with urllib.request.urlopen(req, timeout=60) as r:
        img = Image.open(io.BytesIO(r.read())).convert("RGB").resize((cols, rows), Image.NEAREST)
    out = []
    for y in range(rows):
        row = []
        for x in range(cols):
            r_, g, b = img.getpixel((x, y))
            lum = (0.299 * r_ + 0.587 * g + 0.114 * b) / 255
            if lum > 0.93:
                row.append((" ", ""))  # paper background stays empty in both themes
            else:
                row.append(("█", f"#{r_:02x}{g:02x}{b:02x}"))
        out.append(row)
    return out


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def fmt(n: int) -> str:
    return f"{n:,}"


def style(t: dict) -> str:
    return f"""<style>
  text {{ font-family: {MONO}; font-size: 14px; fill: {t['text']}; }}
  .m {{ fill: {t['muted']}; }} .a {{ fill: {t['accent']}; font-weight: 700; }}
  .k {{ fill: {t['key']}; font-weight: 700; }} .g {{ fill: {t['good']}; }} .w {{ fill: {t['warn']}; }}
  .ascii text {{ font-size: 15px; letter-spacing: -0.5px; }}
  .ln {{ }}
  .cur {{ animation: blink 1s steps(1) infinite; }}
  @keyframes in {{ from {{ opacity: 0; transform: translateX(-6px); }} to {{ opacity: 1; transform: none; }} }}
  @keyframes blink {{ 50% {{ opacity: 0; }} }}
  @media (prefers-reduced-motion: reduce) {{ .ln {{ animation: none; opacity: 1; }} .cur {{ animation: none; }} }}
</style>"""


def card_svg(stats: dict, art, theme: str) -> str:
    t = THEMES[theme]
    u = stats["user"]
    c = u["contributionsCollection"]
    w = 900
    h = 46 + 21 * (len(CONFIG["about"]) + 9) + 30
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(CONFIG["host"])}">',
             style(t),
             f'<rect width="{w}" height="{h}" rx="12" fill="{t["bg"]}" stroke="{t["line"]}"/>']
    # ascii avatar
    parts.append('<g class="ascii">')
    for y, row in enumerate(art):
        spans = "".join(f'<tspan fill="{col}">{esc(ch)}</tspan>' if col else " " for ch, col in row)
        parts.append(f'<text x="28" y="{(h - len(art) * 17) // 2 + 12 + y * 17}" xml:space="preserve">{spans}</text>')
    parts.append("</g>")
    # facts
    x, y, step = 320, 46, 21
    lines: list[str] = []
    host = CONFIG["host"]
    lines.append(f'<tspan class="a">{esc(host)}</tspan>')
    lines.append(f'<tspan class="m">{"-" * len(host)}</tspan>')
    for k, v in CONFIG["about"]:
        lines.append(f'<tspan class="k">{esc(k)}</tspan><tspan class="m">: </tspan>{esc(v)}')
    lines.append("")
    year = c["contributionCalendar"]["totalContributions"]
    stat_rows = [
        ("Contributions", f"{fmt(year)} in the last year"),
        ("Commits", fmt(c["totalCommitContributions"] + c["restrictedContributionsCount"])),
        ("Pull requests", f"{fmt(u['pullRequests']['totalCount'])} opened, {fmt(stats['merged'])} merged upstream"),
        ("Reviews", fmt(c["totalPullRequestReviewContributions"])),
        ("Repos touched", fmt(u["repositoriesContributedTo"]["totalCount"])),
        ("Streak", f"{stats['streak']} day" + ("" if stats["streak"] == 1 else "s")),
    ]
    for k, v in stat_rows:
        lines.append(f'<tspan class="k">{esc(k)}</tspan><tspan class="m">: </tspan>{esc(v)}')
    for i, body in enumerate(lines):
        if body:
            parts.append(f'<text class="ln" style="animation-delay:{i * 0.06:.2f}s" x="{x}" y="{y + i * step}" xml:space="preserve">{body}</text>')
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    parts.append(f'<text class="m" x="{x}" y="{h - 18}">updated {stamp}<tspan class="cur a"> _</tspan></text>')
    parts.append("</svg>")
    return "\n".join(parts)


def oss_svg(stats: dict, theme: str) -> str:
    t = THEMES[theme]
    repos: dict[str, dict] = {}
    for p in stats["upstream"]:
        r = p["repository"]
        e = repos.setdefault(r["nameWithOwner"], {"stars": r["stargazerCount"], "merged": 0, "open": 0, "approved": 0, "last": p})
        if p["state"] == "MERGED":
            e["merged"] += 1
        elif p["state"] == "OPEN":
            e["open"] += 1
            if p["reviewDecision"] == "APPROVED" or any(r["state"] == "APPROVED" for r in p["latestReviews"]["nodes"]):
                e["approved"] += 1
    top = sorted(repos.items(), key=lambda kv: (-kv[1]["stars"]))[: CONFIG.get("ossRows", 6)]
    w = 900
    h = 70 + 30 * max(1, len(top)) + 20
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="open source contributions">',
             style(t),
             f'<rect width="{w}" height="{h}" rx="12" fill="{t["bg"]}" stroke="{t["line"]}"/>',
             f'<text x="28" y="38"><tspan class="a">$</tspan> gh pr list --author {esc(USER)} --upstream</text>',
             f'<text class="m" x="28" y="62">repository</text><text class="m" x="470" y="62">stars</text><text class="m" x="580" y="62">status</text>']
    for i, (name, e) in enumerate(top):
        y = 92 + i * 30
        bits = []
        if e["merged"]:
            bits.append(f'<tspan class="g">{e["merged"]} merged</tspan>')
        if e["approved"]:
            bits.append(f'<tspan class="g">{e["approved"]} approved</tspan>')
        waiting = e["open"] - e["approved"]
        if waiting:
            bits.append(f'<tspan class="w">{waiting} in review</tspan>')
        status = '<tspan class="m">, </tspan>'.join(bits) or '<tspan class="m">closed</tspan>'
        stars = f"{e['stars'] / 1000:.1f}k" if e["stars"] >= 1000 else str(e["stars"])
        parts.append(f'<g class="ln" style="animation-delay:{i * 0.08:.2f}s"><text x="28" y="{y}" class="k">{esc(name)}</text>'
                     f'<text x="470" y="{y}">{stars}</text><text x="580" y="{y}">{status}</text></g>')
    if not top:
        parts.append(f'<text class="m" x="28" y="92">no upstream pull requests yet</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default="dist")
    ap.add_argument("--stats-json", help="write the fetched stats here too")
    a = ap.parse_args()
    out = pathlib.Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    stats = fetch_stats()
    art = avatar_ascii(stats["user"]["avatarUrl"])
    for theme in THEMES:
        (out / f"card-{theme}.svg").write_text(card_svg(stats, art, theme), encoding="utf-8")
        (out / f"oss-{theme}.svg").write_text(oss_svg(stats, theme), encoding="utf-8")
    if a.stats_json:
        pathlib.Path(a.stats_json).write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print("wrote", sorted(p.name for p in out.glob("*.svg")))


if __name__ == "__main__":
    main()
