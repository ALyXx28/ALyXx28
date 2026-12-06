import json
import os
import urllib.request
from xml.sax.saxutils import escape

USER = os.environ.get("GITHUB_REPOSITORY_OWNER", "ALyXx28")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
PLACEHOLDER = os.environ.get("PLACEHOLDER") == "1"
OUT = os.environ.get("OUT_DIR", "profile")

BG = "#0d1117"
BORDER = "#1f2a37"
ACCENT = "#00e5a0"
TEXT = "#c9d1d9"
MUTED = "#8b949e"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"

COLORS = {
    "Java": "#e8a33d",
    "PHP": "#8892bf",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Blade": "#f7523f",
    "Python": "#3572a5",
    "Go": "#00add8",
    "C": "#7a7a7a",
    "C++": "#f34b7d",
    "Shell": "#89e051",
    "Dart": "#00b4ab",
    "Kotlin": "#a97bff",
    "Vue": "#41b883",
    "Svelte": "#ff3e00",
}
FALLBACK = ["#00e5a0", "#38bdf8", "#f472b6", "#fbbf24", "#a78bfa", "#fb7185"]


def api(path):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-cards",
    }
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    req = urllib.request.Request("https://api.github.com" + path, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def safe_count(path):
    try:
        return api(path).get("total_count", 0)
    except Exception:
        return 0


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
    commits = safe_count("/search/commits?q=author:%s&per_page=1" % USER)
    prs = safe_count("/search/issues?q=author:%s+type:pr&per_page=1" % USER)
    return {
        "stars": stars,
        "commits": commits,
        "prs": prs,
        "followers": profile.get("followers", 0),
        "repos": profile.get("public_repos", 0),
        "langs": langs,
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
        '<text x="28" y="42" font-family="%s" font-size="18" font-weight="700" fill="%s">%s\'s GitHub Stats</text>' % (FONT, ACCENT, escape(USER)),
        '<rect x="28" y="52" width="36" height="3" rx="1.5" fill="%s"/>' % ACCENT,
    ]
    y = 88
    for label, value in rows:
        parts.append('<circle cx="32" cy="%d" r="3.5" fill="%s"/>' % (y - 5, ACCENT))
        parts.append('<text x="44" y="%d" font-family="%s" font-size="14" fill="%s">%s</text>' % (y, FONT, MUTED, label))
        parts.append('<text x="190" y="%d" font-family="%s" font-size="14" font-weight="700" fill="#ffffff">%s</text>' % (y, FONT, value))
        y += 27
    repos = "-" if d is None else str(d["repos"])
    parts.append('<circle cx="340" cy="112" r="42" fill="none" stroke="%s" stroke-width="8"/>' % BORDER)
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
            items.append((name, size * 100.0 / total, COLORS.get(name, FALLBACK[i % len(FALLBACK)])))
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="420" height="200" viewBox="0 0 420 200">',
        '<defs><clipPath id="bar"><rect x="28" y="70" width="364" height="10" rx="5"/></clipPath></defs>',
        '<rect x="0.5" y="0.5" width="419" height="199" rx="14" fill="%s" stroke="%s"/>' % (BG, BORDER),
        '<text x="28" y="42" font-family="%s" font-size="18" font-weight="700" fill="%s">Most Used Languages</text>' % (FONT, ACCENT),
        '<rect x="28" y="52" width="36" height="3" rx="1.5" fill="%s"/>' % ACCENT,
        '<rect x="28" y="70" width="364" height="10" rx="5" fill="%s"/>' % BORDER,
    ]
    if items:
        shown = sum(p for _, p, _ in items)
        x = 28.0
        parts.append('<g clip-path="url(#bar)">')
        for name, pct, color in items:
            w = 364.0 * pct / shown
            parts.append('<rect x="%.2f" y="70" width="%.2f" height="10" fill="%s"/>' % (x, w, color))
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
        parts.append('<text x="28" y="118" font-family="%s" font-size="13" fill="%s">Data bahasa akan muncul setelah workflow pertama selesai.</text>' % (FONT, MUTED))
    parts.append("</svg>")
    return "\n".join(parts)


def main():
    data = None if PLACEHOLDER else collect()
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "stats.svg"), "w", encoding="utf-8") as f:
        f.write(stats_svg(data))
    with open(os.path.join(OUT, "top-langs.svg"), "w", encoding="utf-8") as f:
        f.write(langs_svg(data))


if __name__ == "__main__":
    main()
