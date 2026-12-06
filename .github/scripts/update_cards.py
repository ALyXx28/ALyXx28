import json
import os
import urllib.request
from datetime import datetime
from xml.sax.saxutils import escape

USER = os.environ.get("GITHUB_REPOSITORY_OWNER", "ALyXx28")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
PLACEHOLDER = os.environ.get("PLACEHOLDER") == "1"
OUT = os.environ.get("OUT_DIR", "profile")

BG = "#2B2E33"
BORDER = "#4A4F57"
TRACK = "#16181B"
ACCENT = "#F4F5F7"
TEXT = "#D5D8DC"
MUTED = "#A0A5AC"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
SERIF = "Georgia, 'Times New Roman', serif"

GRAYS = ["#F4F5F7", "#D2D5DA", "#B0B4BB", "#8E939B", "#6E737C", "#545860"]


def api(path, extra_headers=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-cards",
    }
    if extra_headers:
        headers.update(extra_headers)
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    req = urllib.request.Request("https://api.github.com" + path, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def graphql(query, variables):
    if not TOKEN:
        return {}
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + TOKEN,
        "Content-Type": "application/json",
        "User-Agent": "profile-cards",
    }
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request("https://api.github.com/graphql", data=payload, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def safe_count(path, extra_headers=None):
    try:
        return api(path, extra_headers=extra_headers).get("total_count", 0)
    except Exception:
        return 0


def get_contributions():
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """
    try:
        res = graphql(query, {"login": USER})
        weeks = (
            res.get("data", {})
            .get("user", {})
            .get("contributionsCollection", {})
            .get("contributionCalendar", {})
            .get("weeks", [])
        )
        days = []
        for w in weeks:
            for d in w.get("contributionDays", []):
                days.append((d["date"], d["contributionCount"]))
        return days[-31:]
    except Exception:
        return []


def collect():
    profile = api("/users/" + USER)
    repos = []
    page = 1
    while True:
        chunk = api("/users/%s/repos?per_page=100&type=owner&page=%d" % (USER, page))
        if not chunk:
            break
        repos.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1
    own = [r for r in repos if not r["fork"]]
    stars = sum(r["stargazers_count"] for r in own)
    langs = {}
    for r in own:
        try:
            data = api("/repos/%s/%s/languages" % (USER, r["name"]))
        except Exception:
            continue
        for name, size in data.items():
            langs[name] = langs.get(name, 0) + size

    commits = safe_count(
        "/search/commits?q=author:%s&per_page=1" % USER,
        extra_headers={"Accept": "application/vnd.github.cloak-preview+json"},
    )
    prs = safe_count("/search/issues?q=author:%s+type:pr&per_page=1" % USER)

    return {
        "stars": stars,
        "commits": commits,
        "prs": prs,
        "followers": profile.get("followers", 0),
        "repos": profile.get("public_repos", 0),
        "langs": langs,
        "days": get_contributions(),
    }


def stats_svg(d):
    def val(key):
        return "-" if d is None else str(d[key])

    rows = [
        ("Total Stars", val("stars")),
        ("Total Commits", val("commits")),
        ("Total PRs", val("prs")),
        ("Followers", val("followers")),
    ]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="420" height="200" viewBox="0 0 420 200">',
        '<rect x="0.5" y="0.5" width="419" height="199" rx="14" fill="%s" stroke="%s"/>' % (BG, BORDER),
        '<text x="28" y="42" font-family="%s" font-size="19" font-weight="700" fill="#ffffff">%s\'s GitHub Stats</text>' % (SERIF, escape(USER)),
        '<rect x="28" y="52" width="36" height="3" rx="1.5" fill="%s"/>' % ACCENT,
    ]
    y = 88
    for label, value in rows:
        parts.append('<circle cx="32" cy="%d" r="3.5" fill="%s"/>' % (y - 5, ACCENT))
        parts.append('<text x="44" y="%d" font-family="%s" font-size="14" fill="%s">%s</text>' % (y, FONT, MUTED, label))
        parts.append('<text x="190" y="%d" font-family="%s" font-size="14" font-weight="700" fill="#ffffff">%s</text>' % (y, FONT, value))
        y += 27
    repos = "-" if d is None else str(d["repos"])
    parts.append('<circle cx="340" cy="112" r="42" fill="none" stroke="%s" stroke-width="8"/>' % TRACK)
    parts.append('<circle cx="340" cy="112" r="42" fill="none" stroke="%s" stroke-width="8" stroke-linecap="round" stroke-dasharray="190 74" transform="rotate(-90 340 112)"/>' % ACCENT)
    parts.append('<text x="340" y="119" text-anchor="middle" font-family="%s" font-size="22" font-weight="700" fill="#ffffff">%s</text>' % (FONT, repos))
    parts.append('<text x="340" y="172" text-anchor="middle" font-family="%s" font-size="12" fill="%s">Public Repos</text>' % (FONT, MUTED))
    parts.append("</svg>")
    return "\n".join(parts)


def langs_svg(d):
    items = []
    if d is not None and d["langs"]:
        total = sum(d["langs"].values())
        ranked = sorted(d["langs"].items(), key=lambda kv: kv[1], reverse=True)[:6]
        for i, (name, size) in enumerate(ranked):
            items.append((name, size * 100.0 / total, GRAYS[i]))
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="420" height="200" viewBox="0 0 420 200">',
        '<defs><clipPath id="bar"><rect x="28" y="70" width="364" height="10" rx="5"/></clipPath></defs>',
        '<rect x="0.5" y="0.5" width="419" height="199" rx="14" fill="%s" stroke="%s"/>' % (BG, BORDER),
        '<text x="28" y="42" font-family="%s" font-size="19" font-weight="700" fill="#ffffff">Most Used Languages</text>' % SERIF,
        '<rect x="28" y="52" width="36" height="3" rx="1.5" fill="%s"/>' % ACCENT,
        '<rect x="28" y="70" width="364" height="10" rx="5" fill="%s"/>' % TRACK,
    ]
    if items:
        shown = sum(p for _, p, _ in items)
        x = 28.0
        parts.append('<g clip-path="url(#bar)">')
        for name, pct, color in items:
            w = 364.0 * pct / shown
            parts.append('<rect x="%.2f" y="70" width="%.2f" height="10" fill="%s" stroke="%s" stroke-width="1"/>' % (x, w, color, BG))
            x += w
        parts.append("</g>")
        for i, (name, pct, color) in enumerate(items):
            col = i % 2
            row = i // 2
            cx = 28 + col * 190
            cy = 114 + row * 30
            parts.append('<circle cx="%d" cy="%d" r="5" fill="%s"/>' % (cx + 5, cy - 4, color))
            parts.append('<text x="%d" y="%d" font-family="%s" font-size="13" font-weight="600" fill="%s">%s</text>' % (cx + 18, cy, FONT, TEXT, escape(name)))
            parts.append('<text x="%d" y="%d" text-anchor="end" font-family="%s" font-size="13" fill="%s">%.1f%%</text>' % (cx + 165, cy, FONT, MUTED, pct))
    else:
        parts.append('<text x="28" y="118" font-family="%s" font-size="13" fill="%s">Belum ada kode di repository publik.</text>' % (FONT, MUTED))
    parts.append("</svg>")
    return "\n".join(parts)


def activity_svg(d):
    days = d.get("days", []) if d else []
    if not days:
        days = [("2026-01-%02d" % i, 0) for i in range(1, 32)]

    w, h = 860, 230
    pad_l, pad_r, pad_t, pad_b = 54, 32, 74, 42
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    max_val = max((c for _, c in days), default=0)
    top_val = max(max_val, 4)
    if top_val % 2 != 0:
        top_val += 1

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (w, h, w, h),
        '<defs>',
        '<linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">',
        '<stop offset="0%%" stop-color="%s" stop-opacity="0.28"/>' % ACCENT,
        '<stop offset="100%%" stop-color="%s" stop-opacity="0.0"/>' % ACCENT,
        '</linearGradient>',
        '</defs>',
        '<rect x="0.5" y="0.5" width="%d" height="%d" rx="14" fill="%s" stroke="%s"/>' % (w - 1, h - 1, BG, BORDER),
        '<text x="28" y="40" font-family="%s" font-size="19" font-weight="700" fill="#ffffff">Contribution Activity (Last 31 Days)</text>' % SERIF,
        '<rect x="28" y="50" width="36" height="3" rx="1.5" fill="%s"/>' % ACCENT,
    ]

    # Grid & Y-axis labels
    for step in range(3):
        val = int(round(top_val * (2 - step) / 2.0))
        gy = pad_t + (plot_h * step / 2.0)
        parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s" stroke-width="1" stroke-dasharray="3 3"/>' % (pad_l, gy, w - pad_r, gy, BORDER))
        parts.append('<text x="%d" y="%.1f" text-anchor="end" font-family="%s" font-size="11" fill="%s">%d</text>' % (pad_l - 10, gy + 4, FONT, MUTED, val))

    n = len(days)
    pts = []
    for i, (dt_str, cnt) in enumerate(days):
        px = pad_l + (plot_w * i / max(n - 1, 1))
        py = pad_t + plot_h - (plot_h * cnt / top_val)
        pts.append((px, py, dt_str, cnt))

    line_coords = " ".join("%.1f,%.1f" % (x, y) for x, y, _, _ in pts)
    area_coords = "%.1f,%.1f %s %.1f,%.1f" % (
        pts[0][0],
        pad_t + plot_h,
        line_coords,
        pts[-1][0],
        pad_t + plot_h,
    )

    parts.append('<polygon points="%s" fill="url(#areaGrad)"/>' % area_coords)
    parts.append('<polyline fill="none" stroke="%s" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" points="%s"/>' % (ACCENT, line_coords))

    for i, (px, py, dt_str, cnt) in enumerate(pts):
        if cnt > 0:
            parts.append('<circle cx="%.1f" cy="%.1f" r="3.5" fill="#ffffff" stroke="%s" stroke-width="1.5"/>' % (px, py, BG))
        else:
            parts.append('<circle cx="%.1f" cy="%.1f" r="2.2" fill="%s"/>' % (px, py, MUTED))

        if i % 5 == 0 or i == n - 1:
            try:
                label = datetime.strptime(dt_str, "%Y-%m-%d").strftime("%d %b")
            except Exception:
                label = dt_str[-5:]
            parts.append('<text x="%.1f" y="%d" text-anchor="middle" font-family="%s" font-size="11" fill="%s">%s</text>' % (px, h - 14, FONT, MUTED, label))

    parts.append("</svg>")
    return "\n".join(parts)


def main():
    data = None if PLACEHOLDER else collect()
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "stats.svg"), "w", encoding="utf-8") as f:
        f.write(stats_svg(data))
    with open(os.path.join(OUT, "top-langs.svg"), "w", encoding="utf-8") as f:
        f.write(langs_svg(data))
    with open(os.path.join(OUT, "activity-graph.svg"), "w", encoding="utf-8") as f:
        f.write(activity_svg(data))


if __name__ == "__main__":
    main()
