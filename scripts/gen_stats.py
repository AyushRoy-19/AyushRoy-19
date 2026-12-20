#!/usr/bin/env python3
"""Draws assets/stats.svg: comic-style GitHub stats (squares and bars only, no circles).

Live mode (used by the GitHub Action):  GH_LOGIN=AyushRoy-19 GH_TOKEN=... python scripts/gen_stats.py
Offline mode:                           python scripts/gen_stats.py --from-json seed.json
"""
import json, math, os, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "stats.svg")

INK, PAPER = "#000000", "#FFF4D6"
YEL, YEL2, RED, TEAL, PINK, BLUE = "#FFD93B", "#FFC21A", "#E63946", "#2EC4B6", "#FF5FA2", "#3A86FF"
LEVELS = ["#F1E5C3", "#FFE066", "#FFAA33", "#FF5A36", "#B3122B"]
DISPLAY = "'Bangers','Impact','Haettenschweiler','Arial Narrow Bold','Arial Black',sans-serif"
BODY = "'Comic Sans MS','Chalkboard SE','Comic Neue','Marker Felt','Trebuchet MS',sans-serif"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    allRepos: repositories(privacy: PUBLIC, ownerAffiliations: OWNER) { totalCount }
    own: repositories(first: 100, privacy: PUBLIC, ownerAffiliations: OWNER, isFork: false) {
      nodes { stargazerCount languages(first: 8, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } }
    }
    contributionsCollection {
      totalCommitContributions totalPullRequestContributions totalIssueContributions
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def fetch_live(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "comic-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if "errors" in payload:
        raise SystemExit(f"GraphQL error: {payload['errors']}")
    u = payload["data"]["user"]
    cc = u["contributionsCollection"]
    days = [(d["date"], d["contributionCount"]) for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    langs = {}
    for repo in u["own"]["nodes"]:
        for e in repo["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1])[:5]
    return {
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"],
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "repos": u["allRepos"]["totalCount"],
        "followers": u["followers"]["totalCount"],
        "days": days,
        "languages": [(n, round(100 * s / total)) for n, s in top],
    }


# ------------------------------------------------------------------ helpers
def fmt(v):
    return "--" if v is None else f"{v:,}"


def sfx(text, x, y, size, length, rot=0, fill=YEL, sw=9, anchor="middle", font=DISPLAY):
    tr = f' transform="rotate({rot} {x} {y})"' if rot else ""
    c = (f'x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="900" text-anchor="{anchor}" '
         f'textLength="{length}" lengthAdjust="spacingAndGlyphs"{tr}')
    t = escape(text)
    return (f'<text {c} fill="{INK}" stroke="{INK}" stroke-width="{sw}" stroke-linejoin="round">{t}</text>'
            f'<text {c} fill="{fill}">{t}</text>')


def caption(x, y, w, h, text, size=19, fill=PAPER):
    return (f'<rect x="{x + 4}" y="{y + 4}" width="{w}" height="{h}" fill="{INK}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{INK}" stroke-width="4"/>'
            f'<text x="{x + w / 2}" y="{y + h / 2 + size * 0.36}" font-family="{BODY}" font-size="{size}" font-weight="800" '
            f'text-anchor="middle" textLength="{w - 24}" lengthAdjust="spacingAndGlyphs" fill="{INK}">{escape(text)}</text>')


def panel(x, y, w, h, fill="#fff"):
    return (f'<rect x="{x + 7}" y="{y + 7}" width="{w}" height="{h}" fill="{INK}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{INK}" stroke-width="6"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="url(#dots)"/>')


def levels_for(counts):
    nz = sorted(c for c in counts if c > 0)
    if not nz:
        return lambda c: 0
    q = lambda p: nz[min(len(nz) - 1, int(p * len(nz)))]
    q1, q2, q3 = q(0.25), q(0.5), q(0.75)
    return lambda c: 0 if c == 0 else 1 if c <= q1 else 2 if c <= q2 else 3 if c <= q3 else 4


def streaks(days):
    longest = run = 0
    for _, c in days:
        run = run + 1 if c > 0 else 0
        longest = max(longest, run)
    seq = list(days)
    if seq and seq[-1][1] == 0:  # today may not have activity yet
        seq = seq[:-1]
    cur = 0
    for _, c in reversed(seq):
        if c > 0:
            cur += 1
        else:
            break
    return cur, longest


# ------------------------------------------------------------------ render
def render(d):
    days = sorted((date.fromisoformat(k), int(c)) for k, c in d["days"])
    cur, longest = streaks([(k.isoformat(), c) for k, c in days])
    active = sum(1 for _, c in days if c > 0)
    best = max(days, key=lambda kc: kc[1]) if days else (None, 0)
    lvl = levels_for([c for _, c in days])
    W, H = 1000, 744

    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
         f'aria-label="GitHub power stats: {fmt(d["contributions"])} contributions, {fmt(d["commits"])} commits, '
         f'{fmt(d["prs"])} pull requests, {fmt(d["issues"])} issues in the last year. Current streak {cur} days, longest {longest} days.">',
         '<defs><pattern id="dots" width="13" height="13" patternUnits="userSpaceOnUse" patternTransform="rotate(28)">'
         '<circle cx="6.5" cy="6.5" r="2.4" fill="#000" fill-opacity=".07"/></pattern></defs>',
         f'<rect width="{W}" height="{H}" fill="{PAPER}"/>']

    # header
    s.append(sfx("POWER STATS!", 48, 88, 58, 340, rot=-3, anchor="start", fill=RED, sw=11))
    s.append(caption(716, 40, 262, 38, "LAST 12 MONTHS, LIVE FROM GITHUB", 17, fill=YEL))

    # stat boxes
    boxes = [("CONTRIBUTIONS", d["contributions"], YEL), ("COMMITS", d["commits"], TEAL), ("PULL REQUESTS", d["prs"], PINK),
             ("ISSUES", d["issues"], BLUE), ("PUBLIC REPOS", d["repos"], "#FF9F43"), ("FOLLOWERS", d["followers"], "#fff")]
    bw, gap, x0, y0, bh = 146, 16, 22, 112, 118
    for i, (label, val, col) in enumerate(boxes):
        x = x0 + i * (bw + gap)
        rot = -1.6 if i % 2 == 0 else 1.6
        s.append(f'<g transform="rotate({rot} {x + bw / 2} {y0 + bh / 2})">')
        s.append(panel(x, y0, bw, bh, col))
        s.append(f'<text x="{x + bw / 2}" y="{y0 + 33}" font-family="{BODY}" font-size="14" font-weight="900" text-anchor="middle" '
                 f'textLength="{bw - 26}" lengthAdjust="spacingAndGlyphs" fill="{INK}">{escape(label)}</text>')
        num = fmt(val)
        s.append(sfx(num, x + bw / 2, y0 + 92, 58, min(bw - 30, 34 * len(num) + 8), fill="#fff", sw=10))
        s.append("</g>")

    # contribution calendar
    py, ph = 262, 222
    s.append(panel(20, py, 960, ph))
    s.append(caption(38, py - 16, 290, 36, "CONTRIBUTION CALENDAR", 18, fill=PAPER))
    if days:
        first = days[0][0]
        start = first - timedelta(days=(first.weekday() + 1) % 7)  # back up to Sunday
        gx, gy, cell, step = 86, py + 74, 13, 16
        last_month, last_col = None, -9
        for k, c in days:
            col = (k - start).days // 7
            row = (k.weekday() + 1) % 7
            x, y = gx + col * step, gy + row * step
            s.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" fill="{LEVELS[lvl(c)]}" stroke="#2b2b2b" stroke-width="1.3"/>')
            if row == 0 and k.month != last_month and col - last_col >= 3:
                s.append(f'<text x="{x}" y="{gy - 10}" font-family="{BODY}" font-size="13" font-weight="800" fill="{INK}">'
                         f'{k.strftime("%b").upper()}</text>')
                last_month, last_col = k.month, col
        for r, name in ((1, "MON"), (3, "WED"), (5, "FRI")):
            s.append(f'<text x="38" y="{gy + r * step + 11}" font-family="{BODY}" font-size="12" font-weight="800" fill="{INK}">{name}</text>')
        ly = py + ph - 34
        s.append(f'<text x="{gx}" y="{ly + 11}" font-family="{BODY}" font-size="13" font-weight="800" fill="{INK}">QUIET</text>')
        for i, colr in enumerate(LEVELS):
            s.append(f'<rect x="{gx + 56 + i * 20}" y="{ly}" width="14" height="14" fill="{colr}" stroke="#2b2b2b" stroke-width="1.3"/>')
        s.append(f'<text x="{gx + 56 + 5 * 20 + 6}" y="{ly + 11}" font-family="{BODY}" font-size="13" font-weight="800" fill="{INK}">KA-POW</text>')
        s.append(f'<text x="962" y="{ly + 12}" font-family="{BODY}" font-size="15" font-weight="900" text-anchor="end" fill="{INK}">'
                 f'{fmt(d["contributions"])} CONTRIBUTIONS IN THE LAST YEAR</text>')

    # languages
    by, bph = 512, 212
    s.append(panel(20, by, 560, bph))
    s.append(caption(38, by - 16, 220, 36, "TOP LANGUAGES", 18))
    langs = d["languages"][:5]
    cols = [RED, TEAL, YEL, PINK, BLUE]
    for i, (name, pct) in enumerate(langs):
        y = by + 44 + i * 33
        s.append(f'<text x="40" y="{y + 18}" font-family="{BODY}" font-size="17" font-weight="900" fill="{INK}">{escape(name)}</text>')
        bar = max(6, int(300 * pct / 100 * (100 / max(1, langs[0][1])) * 0.85))
        s.append(f'<rect x="170" y="{y}" width="{bar}" height="24" fill="{cols[i % 5]}" stroke="{INK}" stroke-width="3.5"/>')
        s.append(f'<text x="{170 + bar + 10}" y="{y + 19}" font-family="{BODY}" font-size="16" font-weight="900" fill="{INK}">{pct}%</text>')

    # streaks and records
    s.append(panel(604, by, 376, bph))
    s.append(caption(622, by - 16, 250, 36, "STREAKS AND RECORDS", 18))
    rows = [("CURRENT STREAK", f"{cur} DAYS"), ("LONGEST STREAK", f"{longest} DAYS"), ("ACTIVE DAYS", f"{active}"),
            ("BEST DAY", f"{best[1]}")]
    for i, (lab, val) in enumerate(rows):
        y = by + 62 + i * 41
        s.append(f'<text x="628" y="{y}" font-family="{BODY}" font-size="16" font-weight="900" fill="{INK}">{lab}</text>')
        s.append(sfx(val, 956, y + 4, 34, max(40, 19 * len(val)), anchor="end", fill=[RED, TEAL, "#FF9F43", PINK][i], sw=7))
        if i < len(rows) - 1:
            s.append(f'<line x1="628" y1="{y + 16}" x2="956" y2="{y + 16}" stroke="{INK}" stroke-width="2" stroke-dasharray="2 6" stroke-linecap="square"/>')

    s.append(f'<text x="980" y="{H - 6}" font-family="{BODY}" font-size="11" font-weight="800" text-anchor="end" fill="#7a6a3a">'
             f'UPDATED {datetime.now(timezone.utc).strftime("%d %b %Y").upper()}</text>')
    s.append("</svg>")
    return "\n".join(s)


def main():
    if "--from-json" in sys.argv:
        data = json.load(open(sys.argv[sys.argv.index("--from-json") + 1]))
    else:
        login, token = os.environ.get("GH_LOGIN"), os.environ.get("GH_TOKEN")
        if not login or not token:
            raise SystemExit("Set GH_LOGIN and GH_TOKEN, or pass --from-json FILE")
        data = fetch_live(login, token)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(render(data))
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
