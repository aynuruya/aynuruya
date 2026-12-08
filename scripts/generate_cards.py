#!/usr/bin/env python3
"""Generate moon-themed GitHub stats, languages and streak cards as animated SVGs.

Runs inside a GitHub Action using the built-in GITHUB_TOKEN, so the cards are
self-hosted and use your real data (no third-party image services).

Usage:  GITHUB_TOKEN=... GITHUB_USER=name OUT_DIR=dist python3 scripts/generate_cards.py
Demo:   DEMO=1 OUT_DIR=preview python3 scripts/generate_cards.py   (sample numbers only)
"""
import json
import math
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta
from html import escape

NS = 'xmlns="http://www.w3.org/2000/svg"'
SANS = "'Segoe UI','Helvetica Neue',Arial,sans-serif"
SERIF = "Georgia,'Palatino Linotype','Times New Roman',serif"
MONO = "'SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace"

DEFS = '''<style>
@keyframes fadein{from{opacity:0}to{opacity:1}}
@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
.fi{animation:fadein .9s ease both}
.gr{transform-box:fill-box;transform-origin:left center;animation:grow 1.4s cubic-bezier(.16,1,.3,1) both}
@media (prefers-reduced-motion:reduce){.fi,.gr{animation:none}}
</style>
<defs>
<linearGradient id="bd" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#A9D6FF"/><stop offset=".6" stop-color="#2A3A5C"/><stop offset="1" stop-color="#A9D6FF" stop-opacity=".3"/></linearGradient>
<linearGradient id="cb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#101C36"/><stop offset="1" stop-color="#080D1A"/></linearGradient>
<linearGradient id="ac" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".6" stop-color="#BFE0FF"/><stop offset="1" stop-color="#7FA8D9"/></linearGradient>
<linearGradient id="bar" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#4F6A99"/><stop offset="1" stop-color="#DCEBFF"/></linearGradient>
<linearGradient id="sw" x1="0" x2="1"><stop offset="0" stop-color="#BFE0FF" stop-opacity="0"/><stop offset=".5" stop-color="#BFE0FF" stop-opacity=".13"/><stop offset="1" stop-color="#BFE0FF" stop-opacity="0"/></linearGradient>
<radialGradient id="gl"><stop offset="0" stop-color="#BFE0FF" stop-opacity=".45"/><stop offset="1" stop-color="#BFE0FF" stop-opacity="0"/></radialGradient>
<radialGradient id="mg" cx=".38" cy=".35" r=".8"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".55" stop-color="#DCEBFF"/><stop offset="1" stop-color="#8FA9CC"/></radialGradient>
</defs>'''


# ---------------------------------------------------------------- helpers
def phase(cx, cy, r, k, fill="#DCEBFF"):
    if k == 0:
        return ""
    if k == 4:
        return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"/>'
    f = max(abs(math.cos(k * math.pi / 4)) * r, 0.01)
    top, bot = f"{cx} {cy - r}", f"{cx} {cy + r}"
    if k in (1, 2, 3):
        outer, sw = f"M{top} A{r} {r} 0 0 1 {bot}", (0 if k == 1 else 1)
    else:
        outer, sw = f"M{top} A{r} {r} 0 0 0 {bot}", (1 if k == 7 else 0)
    return f'<path d="{outer} A{f:.2f} {r} 0 0 {sw} {top} Z" fill="{fill}"/>'


def twinkle(n, x0, x1, y0, y1, seed=1):
    import random
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        r = rnd.choice([.6, .8, 1, 1.2])
        d, b = rnd.uniform(2.4, 6.5), rnd.uniform(0, 6)
        lo = rnd.choice([.1, .2, .3])
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="#E6F1FF"><animate attributeName="opacity" '
                   f'values="{lo};1;{lo}" dur="{d:.1f}s" begin="-{b:.1f}s" repeatCount="indefinite"/></circle>')
    return "".join(out)


def shell(w, h, title, sub, k, body, label, seed):
    return (f'<svg {NS} viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(label)}">{DEFS}'
            f'<clipPath id="cp"><rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22"/></clipPath>'
            f'<rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="url(#cb)" stroke="url(#bd)" stroke-width="1.4"/>'
            f'<g clip-path="url(#cp)"><circle cx="{w-60}" cy="{h-40}" r="{h*0.55:.0f}" fill="url(#gl)"><animate attributeName="r" '
            f'values="{h*0.48:.0f};{h*0.62:.0f};{h*0.48:.0f}" dur="7s" repeatCount="indefinite"/></circle>'
            f'<rect y="2" width="150" height="{h-4}" fill="url(#sw)"><animate attributeName="x" values="-170;{w}" dur="8s" repeatCount="indefinite"/></rect>'
            f'{twinkle(14, w*0.4, w-12, 10, h-10, seed)}</g>'
            f'<circle cx="38" cy="38" r="13" fill="#13203A" stroke="#A9D6FF"/>{phase(38, 38, 9, k)}'
            f'<text x="62" y="43" font-family="{MONO}" font-size="12" letter-spacing="3" fill="#BFE0FF">{title}</text>'
            f'<text x="{w-26}" y="43" text-anchor="end" font-family="{MONO}" font-size="11" letter-spacing="2" fill="#6C8EBF">{sub}</text>'
            f'{body}</svg>')


def fmt(n):
    return f"{n:,}"


def fdate(d):
    return d.strftime("%b %-d, %Y")


# ---------------------------------------------------------------- data
def gql(token, query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "moon-cards"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.load(r)
    if "errors" in out:
        sys.exit("GitHub API error: " + json.dumps(out["errors"]))
    return out["data"]


PROFILE_Q = """query($login:String!){ user(login:$login){ name createdAt followers{totalCount}
 repositories(ownerAffiliations:OWNER, isFork:false, first:100, privacy:PUBLIC){ totalCount
  nodes{ stargazerCount languages(first:8, orderBy:{field:SIZE,direction:DESC}){ edges{ size node{ name } } } } }
 contributionsCollection{ totalCommitContributions totalPullRequestContributions totalIssueContributions totalPullRequestReviewContributions } } }"""

YEAR_Q = """query($login:String!,$from:DateTime!,$to:DateTime!){ user(login:$login){
 contributionsCollection(from:$from,to:$to){ contributionCalendar{ weeks{ contributionDays{ date contributionCount } } } } } }"""


def fetch(token, login):
    u = gql(token, PROFILE_Q, {"login": login})["user"]
    created = datetime.fromisoformat(u["createdAt"].replace("Z", "+00:00")).date()
    days = {}
    year = created.year
    today = date.today()
    while year <= today.year:
        frm = f"{year}-01-01T00:00:00Z"
        to = f"{year}-12-31T23:59:59Z" if year < today.year else datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        cal = gql(token, YEAR_Q, {"login": login, "from": frm, "to": to})["user"]["contributionsCollection"]["contributionCalendar"]
        for w in cal["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
        year += 1
    langs = {}
    stars = 0
    for repo in u["repositories"]["nodes"]:
        stars += repo["stargazerCount"]
        for e in repo["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    cc = u["contributionsCollection"]
    return {
        "name": u["name"] or login, "login": login, "since": created,
        "stars": stars, "repos": u["repositories"]["totalCount"], "followers": u["followers"]["totalCount"],
        "commits": cc["totalCommitContributions"], "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"], "reviews": cc["totalPullRequestReviewContributions"],
        "days": days, "langs": langs,
    }


def demo():
    today = date.today()
    days = {}
    import random
    rnd = random.Random(5)
    for i in range(420):
        d = today - timedelta(days=i)
        days[d.isoformat()] = 0 if rnd.random() < 0.3 else rnd.randint(1, 6)
    return {"name": "Sample", "login": "sample", "since": today - timedelta(days=420), "stars": 12, "repos": 9, "followers": 5,
            "commits": 184, "prs": 11, "issues": 4, "reviews": 3, "days": days,
            "langs": {"HTML": 52000, "CSS": 31000, "JavaScript": 24000, "Python": 16000, "SQL": 7000}}


def streaks(days):
    ds = sorted(days)
    today = date.today().isoformat()
    total = sum(days.values())
    longest = (0, None, None)
    run, start = 0, None
    prev = None
    for d in ds:
        if days[d] > 0:
            if run == 0 or (prev and (date.fromisoformat(d) - date.fromisoformat(prev)).days != 1):
                run, start = 0, d
            run += 1
            if run > longest[0]:
                longest = (run, start, d)
        else:
            run = 0
        prev = d if days[d] > 0 else prev
    # current streak: walk back from today (today may still be empty)
    cur, cur_end, cur_start = 0, None, None
    d = date.fromisoformat(today)
    if days.get(d.isoformat(), 0) == 0:
        d -= timedelta(days=1)
    while days.get(d.isoformat(), 0) > 0:
        cur += 1
        cur_end = cur_end or d
        cur_start = d
        d -= timedelta(days=1)
    return total, (cur, cur_start, cur_end), longest


# ---------------------------------------------------------------- cards
def stats_card(s):
    items = [("TOTAL STARS", s["stars"], 4), ("COMMITS · THIS YEAR", s["commits"], 3), ("PULL REQUESTS", s["prs"], 5),
             ("ISSUES OPENED", s["issues"], 2), ("CODE REVIEWS", s["reviews"], 6), ("PUBLIC REPOS", s["repos"], 7)]
    body = ""
    for i, (lab, val, k) in enumerate(items):
        col, row = i % 2, i // 2
        x, y = 40 + col * 225, 86 + row * 62
        body += (f'<g class="fi" style="animation-delay:{0.15*i:.2f}s">'
                 f'<circle cx="{x+12}" cy="{y+4}" r="19" fill="#BFE0FF" opacity=".1"><animate attributeName="r" values="16;22;16" dur="{3+i*.4:.1f}s" repeatCount="indefinite"/></circle>'
                 f'<circle cx="{x+12}" cy="{y+4}" r="14" fill="#101A2E" stroke="#3A4F73"/>{phase(x+12, y+4, 10, k)}'
                 f'<text x="{x+40}" y="{y-2}" font-family="{MONO}" font-size="9.5" letter-spacing="2" fill="#6C8EBF">{lab}</text>'
                 f'<text x="{x+40}" y="{y+24}" font-family="{SERIF}" font-size="26" fill="url(#ac)">{fmt(val)}</text></g>')
    return shell(490, 250, "GITHUB STATS", f"@{escape(s['login'])}", 2, body, "GitHub stats", 7)


def lang_card(s):
    total = sum(s["langs"].values()) or 1
    top = sorted(s["langs"].items(), key=lambda kv: -kv[1])[:6]
    body = ""
    if not top:
        body = f'<text x="40" y="120" font-family="{SANS}" font-size="15" fill="#9FB0C8">No public code yet. Languages will appear after you push.</text>'
    for i, (name, size) in enumerate(top):
        pct = size / total * 100
        y = 78 + i * 28
        w = max(4, 250 * size / top[0][1])
        body += (f'<text x="40" y="{y+5}" font-family="{MONO}" font-size="12" fill="#E6F1FF">{escape(name)}</text>'
                 f'<rect x="150" y="{y-4}" width="250" height="10" rx="5" fill="#13203A"/>'
                 f'<rect class="gr" style="animation-delay:{0.15*i:.2f}s" x="150" y="{y-4}" width="{w:.1f}" height="10" rx="5" fill="url(#bar)"/>'
                 f'<text x="452" y="{y+5}" text-anchor="end" font-family="{MONO}" font-size="12" fill="#BFE0FF">{pct:.1f}%</text>')
    return shell(490, 250, "TOP LANGUAGES", "BY CODE SIZE", 5, body, "Top languages", 9)


def streak_card(s):
    total, cur, lon = streaks(s["days"])
    first = min(s["days"]) if s["days"] else date.today().isoformat()
    cur_n, cur_s, cur_e = cur
    lon_n, lon_s, lon_e = lon
    rng = lambda a, b: "—" if not a else (fdate(a) if a == b else f"{fdate(a)} – {fdate(b)}")
    cur_r = rng(cur_s, cur_e)
    lon_r = rng(date.fromisoformat(lon_s) if lon_s else None, date.fromisoformat(lon_e) if lon_e else None)
    body = ""
    for x in (333, 666):
        body += f'<line x1="{x}" y1="76" x2="{x}" y2="176" stroke="#2A3A5C" stroke-dasharray="3 5"/>'
    # left: total
    body += (f'<text x="166" y="128" text-anchor="middle" font-family="{SERIF}" font-size="46" fill="url(#ac)">{fmt(total)}</text>'
             f'<text x="166" y="156" text-anchor="middle" font-family="{MONO}" font-size="10.5" letter-spacing="2.4" fill="#6C8EBF">TOTAL CONTRIBUTIONS</text>'
             f'<text x="166" y="176" text-anchor="middle" font-family="{SANS}" font-size="12" fill="#9FB0C8">since {escape(fdate(date.fromisoformat(first)))}</text>')
    # centre: ring + current streak
    frac = 0 if lon_n == 0 else min(cur_n / lon_n, 1)
    r = 52
    circ = 2 * math.pi * r
    body += (f'<circle cx="500" cy="118" r="{r+16}" fill="url(#gl)"><animate attributeName="r" values="{r+8};{r+22};{r+8}" dur="5s" repeatCount="indefinite"/></circle>'
             f'<circle cx="500" cy="118" r="{r}" fill="#0A1020" stroke="#1B2A47" stroke-width="6"/>'
             f'<circle cx="500" cy="118" r="{r}" fill="none" stroke="#A9D6FF" stroke-width="6" stroke-linecap="round" transform="rotate(-90 500 118)" '
             f'stroke-dasharray="{circ*frac:.1f} {circ:.1f}" style="animation:ringin 1.8s cubic-bezier(.16,1,.3,1) both"/>'
             f'<style>@keyframes ringin{{from{{stroke-dasharray:0 {circ:.1f}}}to{{stroke-dasharray:{circ*frac:.1f} {circ:.1f}}}}}</style>'
             f'<text x="500" y="126" text-anchor="middle" font-family="{SERIF}" font-size="40" fill="#FFFFFF">{cur_n}</text>'
             f'<text x="500" y="146" text-anchor="middle" font-family="{MONO}" font-size="9" letter-spacing="2" fill="#9FB0C8">DAYS</text>'
             f'<text x="500" y="200" text-anchor="middle" font-family="{MONO}" font-size="10.5" letter-spacing="2.4" fill="#BFE0FF">CURRENT STREAK</text>'
             f'<text x="500" y="218" text-anchor="middle" font-family="{SANS}" font-size="12" fill="#9FB0C8">{escape(cur_r)}</text>')
    # right: longest
    body += (f'<text x="833" y="128" text-anchor="middle" font-family="{SERIF}" font-size="46" fill="url(#ac)">{lon_n}</text>'
             f'<text x="833" y="156" text-anchor="middle" font-family="{MONO}" font-size="10.5" letter-spacing="2.4" fill="#6C8EBF">LONGEST STREAK</text>'
             f'<text x="833" y="176" text-anchor="middle" font-family="{SANS}" font-size="12" fill="#9FB0C8">{escape(lon_r)}</text>')
    return shell(1000, 240, "CONTRIBUTION STREAK", "ALL TIME", 4, body, f"Contribution streak: {total} total, {cur_n} current, {lon_n} longest", 13)


def main():
    out = os.environ.get("OUT_DIR", "dist")
    os.makedirs(out, exist_ok=True)
    if os.environ.get("DEMO"):
        data = demo()
    else:
        token = os.environ.get("GITHUB_TOKEN")
        login = os.environ.get("GITHUB_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER")
        if not token or not login:
            sys.exit("GITHUB_TOKEN and GITHUB_USER (or GITHUB_REPOSITORY_OWNER) are required")
        data = fetch(token, login)
    for name, fn in (("stats.svg", stats_card), ("languages.svg", lang_card), ("streak.svg", streak_card)):
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            f.write(fn(data))
        print("wrote", name)


if __name__ == "__main__":
    main()
