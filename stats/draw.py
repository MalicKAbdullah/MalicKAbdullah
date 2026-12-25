"""Draws the charts on the profile page from GitHub's own data.

Usage: GH_TOKEN=... python3 stats/draw.py OUT_DIR
Writes <name>-light.svg and <name>-dark.svg for every picture.
"""
import base64
import collections
import datetime as dt
import json
import math
import os
import pathlib
import sys
import urllib.request

LOGIN = "MalicKAbdullah"
HERE = pathlib.Path(__file__).parent
THEMES = {
    "light": dict(ink="#16181d", dim="#5b616e", line="#d5d9e0", soft="#e9ecf1", accent="#2563eb", paper="#ffffff"),
    "dark": dict(ink="#f0f2f5", dim="#9aa3af", line="#30363d", soft="#21262d", accent="#60a5fa", paper="#0d1117"),
}
QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection { contributionCalendar {
      totalContributions
      weeks { contributionDays { date contributionCount } }
    } }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      nodes {
        name stargazerCount
        releases(first: 100) { totalCount pageInfo { hasNextPage }
          nodes { publishedAt releaseAssets(first: 30) { pageInfo { hasNextPage } nodes { downloadCount } } } }
      }
    }
  }
}
"""


def call(path, body=None, accept="application/vnd.github+json"):
    request = urllib.request.Request(
        "https://api.github.com/" + path,
        body and json.dumps(body).encode(),
        {"Authorization": "bearer " + os.environ["GH_TOKEN"], "User-Agent": "profile-stats", "Accept": accept},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def star_dates(repo):
    """REST, because a workflow's token may not read stargazers over GraphQL."""
    dates = []
    for page in range(1, math.ceil(repo["stargazerCount"] / 100) + 1):
        stars = call(f"repos/{LOGIN}/{repo['name']}/stargazers?per_page=100&page={page}", accept="application/vnd.github.star+json")
        dates += [star["starred_at"][:10] for star in stars]
    return dates


def fetch():
    body = call("graphql", {"query": QUERY, "variables": {"login": LOGIN}})
    if "errors" in body:
        sys.exit(json.dumps(body["errors"]))
    return body["data"]["user"]


def month(stamp):
    return int(stamp[:4]) * 12 + int(stamp[5:7]) - 1


def month_name(index):
    return dt.date(2000, index % 12 + 1, 1).strftime("%b")


def read(user):
    repos = user["repositories"]["nodes"]
    for repo in repos:
        # A second page would make every total below wrong.
        assert not repo["releases"]["pageInfo"]["hasNextPage"], "page the releases"
        for release in repo["releases"]["nodes"]:
            assert not release["releaseAssets"]["pageInfo"]["hasNextPage"], "page the release files"
    calendar = user["contributionsCollection"]["contributionCalendar"]
    stars = sorted(day for repo in repos for day in star_dates(repo))
    releases = [release for repo in repos for release in repo["releases"]["nodes"]]
    downloads, count = collections.Counter(), collections.Counter()
    for release in releases:
        at = month(release["publishedAt"])
        count[at] += 1
        downloads[at] += sum(asset["downloadCount"] for asset in release["releaseAssets"]["nodes"])
    return dict(weeks=calendar["weeks"], contributions=calendar["totalContributions"],
                stars=stars, releases=count, downloads=downloads)


def style(t):
    fonts = "".join(
        "@font-face{font-family:B;font-weight:%s;src:url(data:font/woff2;base64,%s)}"
        % (weight, base64.b64encode((HERE / "fonts" / f"{weight}.woff2").read_bytes()).decode())
        for weight in (400, 700))
    return f"""<style>{fonts}
text{{font-family:B,system-ui,sans-serif;fill:{t['dim']};font-size:15px}}
.h{{font-weight:700;fill:{t['ink']}}}
.bar{{fill:{t['accent']};transform-box:fill-box;transform-origin:bottom;animation:up .9s cubic-bezier(.2,.8,.2,1) backwards}}
.draw{{stroke-dasharray:1;animation:draw 1.6s ease-out backwards}}
.late{{animation:show .5s ease-out 1.3s backwards}}
@keyframes up{{from{{transform:scaleY(0)}}}}
@keyframes draw{{from{{stroke-dashoffset:1}}to{{stroke-dashoffset:0}}}}
@keyframes show{{from{{opacity:0}}}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}.move{{display:none}}}}
</style>"""


def svg(t, w, h, label, body, frame=True):
    # GitHub sets images on consecutive lines with no space between them.
    gap = 8 if frame else 0
    border = f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="14" fill="none" stroke="{t["line"]}"/>' if frame else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h + gap}" width="{w}" height="{h + gap}" role="img" aria-label="{label}">'
            f"{style(t)}{border}{body}</svg>")


W, H, LEFT, RIGHT, TOP, BASE = 415, 250, 24, 391, 118, 212


def heading(number, title):
    return f'<text class="h" x="{LEFT}" y="58" font-size="42" style="font-size:42px;letter-spacing:-1.2px">{number}</text><text x="{LEFT}" y="84" style="font-size:16px">{title}</text>'


def axis(t):
    return f'<path d="M{LEFT} {BASE + .5}H{RIGHT}" stroke="{t["line"]}"/>'


def bar(x, width, height, delay):
    r = min(4, width / 2, height)
    return (f'<path class="bar" style="animation-delay:{delay:.2f}s" d="M{x:.1f} {BASE}V{BASE - height + r:.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}'
            f'H{x + width - r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}V{BASE}Z"/>')


def month_bars(t, counts, number, title, label):
    months = range(min(counts), max(counts) + 1)
    slot = (RIGHT - LEFT) / len(months)
    width = min(34, slot - 6)
    top = max(counts.values())
    best = max(months, key=lambda m: counts[m])
    body = heading(number, title) + axis(t)
    for i, m in enumerate(months):
        x = LEFT + slot * i + (slot - width) / 2
        height = counts[m] / top * (BASE - TOP - 20)
        if counts[m]:
            body += bar(x, width, height, i * .06)
        body += f'<text x="{x + width / 2:.1f}" y="{BASE + 22}" text-anchor="middle">{month_name(m)}</text>'
        if m == best:
            body += f'<text class="h late" x="{x + width / 2:.1f}" y="{BASE - height - 8:.1f}" text-anchor="middle">{counts[m]:,}</text>'
    return svg(t, W, H, label, body)


def contributions(t, data):
    weeks = [sum(day["contributionCount"] for day in week["contributionDays"]) for week in data["weeks"]]
    slot = (RIGHT - LEFT) / len(weeks)
    top = max(weeks)
    body = heading(f"{data['contributions']:,}", "contributions in the last year") + axis(t)
    for i, total in enumerate(weeks):
        x = LEFT + slot * i + 1
        height = total / top * (BASE - TOP - 20)
        if total:
            body += bar(x, slot - 2, height, i * .012)
    last = None
    for i, week in enumerate(data["weeks"]):
        m = month(week["contributionDays"][0]["date"])
        if m != last and last is not None and m % 3 == 0 and i < len(weeks) - 3:
            body += f'<text x="{LEFT + slot * i:.1f}" y="{BASE + 22}">{month_name(m)}</text>'
        last = m
    best = weeks.index(top)
    x = LEFT + slot * (best + .5)
    body += f'<text class="h late" x="{min(x, RIGHT):.1f}" y="{BASE - (BASE - TOP - 20) - 8:.1f}" text-anchor="{"end" if x > RIGHT - 60 else "middle"}">{top} in a week</text>'
    return svg(t, W, H, f"{data['contributions']} contributions in the last year, drawn week by week", body)


def stars(t, data, today):
    days = [dt.date.fromisoformat(day) for day in data["stars"]]
    start = days[0].replace(day=1)
    span = (today - start).days
    at = lambda day: LEFT + (day - start).days / span * (RIGHT - LEFT - 8)
    up = lambda n: BASE - n / len(days) * (BASE - TOP - 12)
    line = f"M{at(days[0]):.1f} {BASE}"
    for n, day in enumerate(days, 1):
        line += f"H{at(day):.1f}V{up(n):.1f}"
    line += f"H{at(today):.1f}"
    end = (at(today), up(len(days)))
    body = (heading(f"{len(days)}", "GitHub stars") + axis(t)
            + f'<path class="late" d="{line}V{BASE}Z" fill="{t["accent"]}" opacity=".12"/>'
            + f'<path class="draw" pathLength="1" d="{line}" fill="none" stroke="{t["accent"]}" stroke-width="2.5" stroke-linejoin="round"/>'
            + f'<circle class="late" cx="{end[0]:.1f}" cy="{end[1]:.1f}" r="5" fill="{t["accent"]}" stroke="{t["paper"]}" stroke-width="2"/>')
    first = start.year * 12 + start.month - 1
    for m in range(first, today.year * 12 + today.month):
        x = at(dt.date(m // 12, m % 12 + 1, 1))
        body += f'<text x="{x:.1f}" y="{BASE + 22}">{month_name(m)}</text>'
    return svg(t, W, H, f"{len(days)} GitHub stars, rising since {start:%B %Y}", body)


def header(t):
    """The name beside a descent into the lowest point of a valley."""
    cx, cy = 640, 128
    rings = "".join(
        f'<ellipse cx="{cx + k * 5}" cy="{cy - k * 3}" rx="{22 + k * 29}" ry="{12 + k * 17}" transform="rotate(-18 {cx} {cy})" fill="none" stroke="{t["accent"]}" stroke-opacity="{.8 - k * .13:.2f}" stroke-width="1.4"/>'
        for k in range(6))
    path = "M792 42C760 60 770 92 736 84S716 128 690 108S668 140 640 128"
    body = f"""{rings}
<path d="{path}" fill="none" stroke="{t['ink']}" stroke-width="2" stroke-dasharray="2 7" stroke-linecap="round"/>
<circle cx="{cx}" cy="{cy}" r="4" fill="{t['ink']}"/>
<circle class="move" r="8" fill="{t['accent']}" stroke="{t['paper']}" stroke-width="2"><animateMotion dur="5s" repeatCount="indefinite" calcMode="spline" keyPoints="0;1;1" keyTimes="0;.8;1" keySplines=".3 0 .2 1;0 0 1 1" path="{path}"/></circle>
<text class="h" x="0" y="112" style="font-size:64px;letter-spacing:-2.4px">Abdullah Malik</text>
<text x="2" y="152" style="font-size:23px">AI engineer building scalable systems</text>
<text x="2" y="182" style="font-size:23px">MPhil in Artificial Intelligence</text>"""
    return svg(t, 840, 240, "Abdullah Malik, AI engineer building scalable systems, doing an MPhil in Artificial Intelligence", body, frame=False)


def network(layers, x0, x1, cy, gap):
    step = (x1 - x0) / (len(layers) - 1)
    return [[(x0 + i * step, cy + (j - (n - 1) / 2) * gap) for j in range(n)] for i, n in enumerate(layers)]


def draw_network(t, nodes, r, routes):
    edges = "".join(f'<path d="M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}" stroke="{t["line"]}"/>'
                    for left, right in zip(nodes, nodes[1:]) for a in left for b in right)
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{t["paper"]}" stroke="{t["accent"]}" stroke-width="2"/>' for layer in nodes for x, y in layer)
    signals = "".join(
        f'<circle class="move" r="{r * .62:.1f}" fill="{t["accent"]}"><animateMotion dur="2.6s" begin="{-k * .87:.2f}s" repeatCount="indefinite" path="M'
        + "L".join(f"{nodes[i][j][0]:.1f} {nodes[i][j][1]:.1f}" for i, j in enumerate(route)) + '"/></circle>'
        for k, route in enumerate(routes))
    return edges + dots + signals


def topic(t, title, body):
    return svg(t, 270, 220, title, body + f'<text class="h" x="135" y="194" text-anchor="middle" style="font-size:18px">{title}</text>')


def on_device(t):
    nodes = network([2, 3, 2], 112, 158, 90, 24)
    return topic(t, "On-device models", f'<rect x="92" y="22" width="86" height="138" rx="16" fill="none" stroke="{t["ink"]}" stroke-width="2"/><path d="M125 33h20" stroke="{t["ink"]}" stroke-width="2.5" stroke-linecap="round"/>'
                 + draw_network(t, nodes, 5, [(0, 1, 0), (1, 2, 1), (0, 0, 1)]))


def reinforcement(t):
    size, x0, y0 = 27, 54, 24
    walls = {(1, 1), (2, 1), (4, 2), (3, 3)}
    route = [(0, 4), (0, 3), (1, 3), (1, 2), (2, 2), (3, 2), (3, 1), (4, 1), (5, 1), (5, 0)]
    cell = lambda c, r: (x0 + c * size, y0 + r * size)
    body = "".join(f'<rect x="{cell(c, r)[0] + 1.5}" y="{cell(c, r)[1] + 1.5}" width="{size - 3}" height="{size - 3}" rx="5" fill="{t["dim"] if (c, r) in walls else t["soft"]}"/>'
                   for c in range(6) for r in range(5))
    goal = cell(*route[-1])
    body += f'<rect x="{goal[0] + 1.5}" y="{goal[1] + 1.5}" width="{size - 3}" height="{size - 3}" rx="5" fill="none" stroke="{t["accent"]}" stroke-width="2.5"/>'
    path = "M" + "L".join(f"{cell(c, r)[0] + size / 2} {cell(c, r)[1] + size / 2}" for c, r in route)
    body += f'<path d="{path}" fill="none" stroke="{t["accent"]}" stroke-width="2" stroke-dasharray="1 6" stroke-linecap="round"/>'
    body += f'<circle class="move" r="7.5" fill="{t["accent"]}"><animateMotion dur="5s" repeatCount="indefinite" calcMode="linear" keyPoints="0;1;1" keyTimes="0;.85;1" path="{path}"/></circle>'
    return topic(t, "Reinforcement learning", body)


def neural(t):
    return topic(t, "Neural networks", draw_network(t, network([3, 5, 5, 2], 52, 218, 90, 28), 7, [(0, 1, 3, 1), (2, 4, 2, 0), (1, 0, 1, 0)]))


def main(out):
    data, today = read(fetch()), dt.datetime.now(dt.timezone.utc).date()
    out.mkdir(parents=True, exist_ok=True)
    released, downloaded = sum(data["releases"].values()), sum(data["downloads"].values())
    for name, t in THEMES.items():
        pictures = {
            "header": header(t),
            "downloads": month_bars(t, data["downloads"], f"{downloaded:,}", "app downloads, by release month", f"{downloaded:,} app downloads, by the month each version was released"),
            "stars": stars(t, data, today),
            "contributions": contributions(t, data),
            "releases": month_bars(t, data["releases"], f"{released}", "versions released", f"{released} versions released, by month"),
            "on-device-models": on_device(t),
            "reinforcement-learning": reinforcement(t),
            "neural-networks": neural(t),
        }
        for picture, text in pictures.items():
            (out / f"{picture}-{name}.svg").write_text(text)
    print(downloaded, len(data["stars"]), data["contributions"], released)


main(pathlib.Path(sys.argv[1]))
