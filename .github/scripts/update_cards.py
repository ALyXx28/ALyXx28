import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timedelta
from xml.sax.saxutils import escape

USER = os.environ.get("GITHUB_REPOSITORY_OWNER", "ALyXx28")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
PLACEHOLDER = os.environ.get("PLACEHOLDER") == "1"
OUT = os.environ.get("OUT_DIR", "profile")
DATA_FILE = os.environ.get("STATS_DATA_FILE", "")

# Topografi Minimalis Palette (transparent canvas, blends seamlessly with GitHub Dark)
WHITE = "#F8FAFC"
MINT = "#6EE7B7"
SILVER = "#CBD5E1"
SLATE = "#94A3B8"
SLATE_MID = "#64748B"
SLATE_BAR = "#525D70"
SLATE_DARK = "#475569"
TRACK = "#2A303C"

LANG_COLORS = [WHITE, MINT, SILVER, SLATE, SLATE_MID, SLATE_DARK]

MONO = "'JetBrains Mono', 'Fira Code', Consolas, 'Courier New', monospace"
SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, Ubuntu, 'Helvetica Neue', Arial, sans-serif"


def api(path, extra_headers=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "alyxx28-profile-cards",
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
        "User-Agent": "alyxx28-profile-cards",
    }
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request("https://api.github.com/graphql", data=payload, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def safe_count(path, extra_headers=None):
    try:
        return int(api(path, extra_headers=extra_headers).get("total_count", 0))
    except Exception as exc:
        print(f"[warn] safe_count failed for {path}: {exc}", file=sys.stderr)
        return 0


def fmt_short_date(dt_str):
    try:
        return datetime.strptime(dt_str, "%Y-%m-%d").strftime("%b %d, %Y")
    except Exception:
        return dt_str


def fmt_range_compact(start_str, end_str):
    if not start_str or not end_str:
        return "-"
    try:
        s = datetime.strptime(start_str, "%Y-%m-%d")
        e = datetime.strptime(end_str, "%Y-%m-%d")
        if s.year == e.year:
            return f"{s.strftime('%b %d')} – {e.strftime('%b %d, %Y')}"
        return f"{s.strftime('%b %d, %Y')} – {e.strftime('%b %d, %Y')}"
    except Exception:
        return f"{start_str} – {end_str}"


def compute_streaks(all_days):
    # Sort chronologically and deduplicate by date
    by_date = {}
    for dt_str, cnt in all_days:
        by_date[dt_str] = max(by_date.get(dt_str, 0), int(cnt))
    ordered = sorted(by_date.items(), key=lambda kv: kv[0])

    total = sum(c for _, c in ordered)
    first_active = next((dt for dt, c in ordered if c > 0), ordered[0][0] if ordered else "")

    longest = 0
    longest_start = ""
    longest_end = ""
    cur_run = 0
    cur_start = ""

    for dt_str, cnt in ordered:
        if cnt > 0:
            if cur_run == 0:
                cur_start = dt_str
            cur_run += 1
            if cur_run >= longest:
                longest = cur_run
                longest_start = cur_start
                longest_end = dt_str
        else:
            cur_run = 0

    # Current streak: allow today to have 0 commits if yesterday had commits
    today_str = datetime.utcnow().strftime("%Y-%m-%d")
    current = 0
    current_start = ""
    current_end = ""
    idx = len(ordered) - 1
    if idx >= 0 and ordered[idx][0] == today_str and ordered[idx][1] == 0:
        idx -= 1
    while idx >= 0 and ordered[idx][1] > 0:
        if current == 0:
            current_end = ordered[idx][0]
        current_start = ordered[idx][0]
        current += 1
        idx -= 1

    return {
        "total": total,
        "total_range": f"{fmt_short_date(first_active)} – Present" if first_active else "Present",
        "current": current,
        "current_range": fmt_range_compact(current_start, current_end) if current > 0 else "No active streak",
        "longest": longest,
        "longest_range": fmt_range_compact(longest_start, longest_end) if longest > 0 else "-",
    }


def get_contribution_history(created_at=None):
    all_days = []
    now_year = datetime.utcnow().year
    start_year = now_year
    if created_at:
        try:
            start_year = int(created_at[:4])
        except Exception:
            start_year = now_year

    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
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
        for yr in range(start_year, now_year + 1):
            res = graphql(
                query,
                {
                    "login": USER,
                    "from": f"{yr}-01-01T00:00:00Z",
                    "to": f"{yr}-12-31T23:59:59Z",
                },
            )
            weeks = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
            for w in weeks:
                for d in w["contributionDays"]:
                    all_days.append((d["date"], int(d["contributionCount"])))
    except Exception as exc:
        print(f"[warn] GraphQL contributions fetch failed: {exc}", file=sys.stderr)

    if not all_days:
        today = datetime.utcnow().date()
        all_days = [((today - timedelta(days=30 - i)).strftime("%Y-%m-%d"), 0) for i in range(31)]

    # Deduplicate and keep sorted
    by_date = {}
    for dt_str, cnt in all_days:
        by_date[dt_str] = max(by_date.get(dt_str, 0), int(cnt))
    ordered = sorted(by_date.items(), key=lambda kv: kv[0])
    # Trim any future dates returned by the year-end window
    today_str = datetime.utcnow().strftime("%Y-%m-%d")
    ordered = [(dt, c) for dt, c in ordered if dt <= today_str] or ordered[-31:]
    return ordered[-31:], compute_streaks(ordered)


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

    own = [r for r in repos if not r.get("fork")]
    stars = sum(int(r.get("stargazers_count", 0)) for r in own)
    langs = {}
    for r in own:
        try:
            data = api("/repos/%s/%s/languages" % (USER, r["name"]))
            for name, size in data.items():
                langs[name] = langs.get(name, 0) + int(size)
        except Exception as exc:
            print(f"[warn] languages fetch failed for {r.get('name')}: {exc}", file=sys.stderr)

    commits = safe_count(
        "/search/commits?q=author:%s&per_page=1" % USER,
        extra_headers={"Accept": "application/vnd.github.cloak-preview+json"},
    )
    prs = safe_count("/search/issues?q=author:%s+type:pr&per_page=1" % USER)
    days_31, streak = get_contribution_history(profile.get("created_at"))

    return {
        "stars": stars,
        "commits": commits,
        "prs": prs,
        "followers": int(profile.get("followers", 0)),
        "repos": int(profile.get("public_repos", len(own))),
        "langs": langs,
        "days": days_31,
        "streak": streak,
    }


def fmt_num(n):
    if n is None:
        return "-"
    if n >= 10000:
        return f"{n / 1000.0:.1f}k"
    return f"{n:,}"


def arc_point(cx, cy, r, deg):
    rad = math.radians(deg)
    return cx + r * math.cos(rad), cy - r * math.sin(rad)


def semi_arc_path(cx, cy, r, ratio=1.0):
    ratio = max(0.0, min(1.0, ratio))
    if ratio <= 0.001:
        return ""
    start_x, start_y = cx - r, cy
    end_deg = 180.0 - 180.0 * ratio
    end_x, end_y = arc_point(cx, cy, r, end_deg)
    return f"M {start_x:.2f},{start_y:.2f} A {r:.2f},{r:.2f} 0 0,1 {end_x:.2f},{end_y:.2f}"


def make_sine_wave(width, base_y, amp, freq, phase, steps=86):
    pts = []
    for i in range(steps + 1):
        x = (width * i) / steps
        y = base_y + amp * math.sin((i / steps) * freq * 2.0 * math.pi + phase)
        pts.append(f"{'M' if i == 0 else 'L'} {x:.1f},{y:.1f}")
    return " ".join(pts)


def streak_svg(d):
    st = (d or {}).get("streak")
    if st is None:
        total_str, total_rng = "-", "–"
        cur_val, cur_str, cur_rng = 0, "-", "–"
        lng_val, lng_str, lng_rng = 0, "-", "–"
    else:
        total_str = fmt_num(int(st.get("total", 0)))
        total_rng = escape(str(st.get("total_range", "–")))
        cur_val = int(st.get("current", 0))
        cur_str = str(cur_val)
        cur_rng = escape(str(st.get("current_range", "–")))
        lng_val = int(st.get("longest", 0))
        lng_str = str(lng_val)
        lng_rng = escape(str(st.get("longest_range", "–")))

    ratio = min(cur_val / max(lng_val, 1), 1.0) if lng_val > 0 else 0.0
    r_hero = 46.0
    circ = 2.0 * math.pi * r_hero
    ring_offset = circ * (1.0 - max(ratio, 0.08 if cur_val > 0 else 0.0))
    bar_w = 136.0
    bar_fill = bar_w * ratio
    is_pb = cur_val > 0 and cur_val >= lng_val
    badge_txt = "PERSONAL BEST" if is_pb else f"{int(round(ratio * 100))}% OF BEST"

    wave_a = make_sine_wave(860, 96, 11.0, 1.6, 0.4)
    wave_b = make_sine_wave(860, 96, 7.5, 1.6, 3.6)

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="860" height="176" viewBox="0 0 860 176">',
        '  <defs>',
        '    <linearGradient id="stRing" x1="0" y1="0" x2="1" y2="1">',
        f'      <stop offset="0%" stop-color="{WHITE}"/>',
        f'      <stop offset="100%" stop-color="{MINT}"/>',
        '    </linearGradient>',
        '    <linearGradient id="stLineL" x1="0" y1="0" x2="1" y2="0">',
        f'      <stop offset="0%" stop-color="{SILVER}" stop-opacity="0"/>',
        f'      <stop offset="100%" stop-color="{SILVER}" stop-opacity="0.45"/>',
        '    </linearGradient>',
        '    <linearGradient id="stLineR" x1="0" y1="0" x2="1" y2="0">',
        f'      <stop offset="0%" stop-color="{SILVER}" stop-opacity="0.45"/>',
        f'      <stop offset="100%" stop-color="{SILVER}" stop-opacity="0"/>',
        '    </linearGradient>',
        '    <linearGradient id="waveFade" x1="0" y1="0" x2="1" y2="0">',
        f'      <stop offset="0%" stop-color="{SILVER}" stop-opacity="0"/>',
        f'      <stop offset="25%" stop-color="{SILVER}" stop-opacity="0.22"/>',
        f'      <stop offset="75%" stop-color="{MINT}" stop-opacity="0.22"/>',
        f'      <stop offset="100%" stop-color="{MINT}" stop-opacity="0"/>',
        '    </linearGradient>',
        '  </defs>',
        '  <style>',
        f'    @keyframes drawStRing {{ from {{ stroke-dashoffset: {circ:.2f}; }} to {{ stroke-dashoffset: {ring_offset:.2f}; }} }}',
        '    @keyframes pulseSt { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }',
        '    @keyframes flameBob { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-2px); } }',
        '    @keyframes driftStA { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-2px); } }',
        '    @keyframes driftStB { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(2px); } }',
        f'    .st-ring {{ stroke-dasharray: {circ:.2f}; stroke-dashoffset: {ring_offset:.2f}; animation: drawStRing 1.3s cubic-bezier(0.22, 1, 0.36, 1) 0.1s backwards; }}',
        '    .st-dot { animation: pulseSt 2.3s ease-in-out infinite; }',
        '    .st-flame { animation: flameBob 2.6s ease-in-out infinite; }',
        '    .st-wa { animation: driftStA 7.5s ease-in-out infinite; }',
        '    .st-wb { animation: driftStB 9s ease-in-out infinite; }',
        '  </style>',
        '',
        '  <!-- Subtle Floating Topographic Contour Horizon -->',
        f'  <path d="{wave_a}" fill="none" stroke="url(#waveFade)" stroke-width="0.9" class="st-wa"/>',
        f'  <path d="{wave_b}" fill="none" stroke="url(#waveFade)" stroke-width="0.7" opacity="0.7" class="st-wb"/>',
        '',
        '  <!-- Minimal Eyebrow Header with Fading Hairlines -->',
        f'  <line x1="40" y1="20" x2="322" y2="20" stroke="url(#stLineL)" stroke-width="1"/>',
        f'  <line x1="538" y1="20" x2="820" y2="20" stroke="url(#stLineR)" stroke-width="1"/>',
        f'  <circle cx="346" cy="20" r="2.6" fill="{MINT}" class="st-dot"/>',
        f'  <text x="436" y="23.5" text-anchor="middle" font-family="{MONO}" font-size="9.6" font-weight="700" letter-spacing="2.2" fill="{SLATE}">CONTRIBUTION STREAK</text>',
        '',
        '  <!-- Left Metric: Total Contributions (floating, open) -->',
        f'  <line x1="68" y1="68" x2="68" y2="122" stroke="{MINT}" stroke-width="2" stroke-linecap="round" opacity="0.8"/>',
        f'  <text x="86" y="101" font-family="{MONO}" font-size="38" font-weight="800" fill="{WHITE}">{total_str}</text>',
        f'  <text x="86" y="121" font-family="{MONO}" font-size="9.2" font-weight="700" letter-spacing="1.6" fill="{MINT}">TOTAL CONTRIBUTIONS</text>',
        f'  <text x="86" y="139" font-family="{MONO}" font-size="9.6" fill="{SLATE}">{total_rng}</text>',
        '',
        '  <!-- Subtle Vertical Hairline Separators -->',
        f'  <line x1="304" y1="54" x2="304" y2="146" stroke="{TRACK}" stroke-width="1"/>',
        f'  <line x1="556" y1="54" x2="556" y2="146" stroke="{TRACK}" stroke-width="1"/>',
        '',
        '  <!-- Center Focal Compass: Current Streak -->',
        f'  <circle cx="430" cy="92" r="56" fill="none" stroke="{SILVER}" stroke-width="0.7" stroke-dasharray="2 5" opacity="0.28"/>',
        f'  <circle cx="430" cy="92" r="{r_hero:.0f}" fill="none" stroke="{TRACK}" stroke-width="6"/>',
        f'  <circle cx="430" cy="92" r="{r_hero:.0f}" fill="none" stroke="url(#stRing)" stroke-width="6" stroke-linecap="round" transform="rotate(-90 430 92)" class="st-ring"/>',
        '  <g class="st-flame">',
        f'    <circle cx="430" cy="46" r="10" fill="#0D1117"/>',
        f'    <path d="M 430,38.5 C 433.2,42.2 435.5,45.2 435.5,48.1 C 435.5,51.2 433.1,53.3 430,53.3 C 426.9,53.3 424.5,51.2 424.5,48.1 C 424.5,46.0 425.7,44.0 427.1,42.4 C 427.2,44.2 428.3,45.0 429.2,44.1 C 429.8,42.2 429.8,40.3 430,38.5 Z" fill="{MINT}"/>',
        '  </g>',
        f'  <text x="430" y="99" text-anchor="middle" font-family="{MONO}" font-size="33" font-weight="800" fill="{WHITE}">{cur_str}</text>',
        f'  <text x="430" y="114" text-anchor="middle" font-family="{MONO}" font-size="8.2" font-weight="700" letter-spacing="1.6" fill="{MINT}">DAYS</text>',
        f'  <text x="430" y="156" text-anchor="middle" font-family="{MONO}" font-size="9.5" font-weight="700" letter-spacing="1.5" fill="{WHITE}">CURRENT STREAK</text>',
        f'  <text x="430" y="170" text-anchor="middle" font-family="{MONO}" font-size="9" fill="{SLATE}">{cur_rng}</text>',
        '',
        '  <!-- Right Metric: Longest Streak + Progress Comparison Bar -->',
        f'  <text x="774" y="101" text-anchor="end" font-family="{MONO}" font-size="38" font-weight="800" fill="{WHITE}">{lng_str}</text>',
        f'  <text x="774" y="121" text-anchor="end" font-family="{MONO}" font-size="9.2" font-weight="700" letter-spacing="1.6" fill="{SILVER}">LONGEST STREAK</text>',
        f'  <text x="774" y="139" text-anchor="end" font-family="{MONO}" font-size="9.6" fill="{SLATE}">{lng_rng}</text>',
        f'  <rect x="{774 - bar_w:.0f}" y="150" width="{bar_w:.0f}" height="3" rx="1.5" fill="{TRACK}"/>',
        f'  <rect x="{774 - bar_w:.0f}" y="150" width="{bar_fill:.1f}" height="3" rx="1.5" fill="{MINT}"/>',
        f'  <text x="774" y="166" text-anchor="end" font-family="{MONO}" font-size="7.8" font-weight="700" letter-spacing="1.3" fill="{MINT if is_pb else SLATE_MID}">{badge_txt}</text>',
        f'  <line x1="792" y1="68" x2="792" y2="122" stroke="{SILVER}" stroke-width="2" stroke-linecap="round" opacity="0.5"/>',
        '</svg>',
    ]
    return "\n".join(parts)


def stats_svg(d):
    repos = None if d is None else int(d.get("repos", 0))
    commits = None if d is None else int(d.get("commits", 0))
    stars = None if d is None else int(d.get("stars", 0))
    prs = None if d is None else int(d.get("prs", 0))
    followers = None if d is None else int(d.get("followers", 0))

    if repos is None or repos == 0:
        gauge_ratio = 0.0
    else:
        gauge_ratio = min(max(repos / 20.0, 0.12), 1.0)

    r_main = 72.0
    semi_len = math.pi * r_main
    target_offset = semi_len * (1.0 - gauge_ratio)
    tip_x, tip_y = arc_point(210.0, 120.0, r_main, 180.0 - 180.0 * gauge_ratio)

    metrics = [
        (64, "COMMITS", fmt_num(commits)),
        (164, "STARS", fmt_num(stars)),
        (256, "PRS", fmt_num(prs)),
        (354, "FOLLOWERS", fmt_num(followers)),
    ]

    ticks = []
    for deg in (0, 30, 60, 90, 120, 150, 180):
        x1, y1 = arc_point(210.0, 120.0, 84.0, deg)
        x2, y2 = arc_point(210.0, 120.0, 89.0 if deg % 90 == 0 else 87.0, deg)
        op = "0.5" if deg % 90 == 0 else "0.24"
        ticks.append(
            f'  <line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
            f'stroke="{SILVER}" stroke-width="0.9" opacity="{op}"/>'
        )

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="420" height="205" viewBox="0 0 420 205">',
        '  <defs>',
        '    <linearGradient id="semiGrad" x1="0" y1="0" x2="1" y2="0">',
        f'      <stop offset="0%" stop-color="{WHITE}"/>',
        f'      <stop offset="100%" stop-color="{MINT}"/>',
        '    </linearGradient>',
        '    <linearGradient id="stripLine" x1="0" y1="0" x2="1" y2="0">',
        f'      <stop offset="0%" stop-color="{SILVER}" stop-opacity="0"/>',
        f'      <stop offset="50%" stop-color="{SILVER}" stop-opacity="0.38"/>',
        f'      <stop offset="100%" stop-color="{SILVER}" stop-opacity="0"/>',
        '    </linearGradient>',
        '  </defs>',
        '  <style>',
        f'    @keyframes drawGauge {{ from {{ stroke-dashoffset: {semi_len:.2f}; }} to {{ stroke-dashoffset: {target_offset:.2f}; }} }}',
        '    @keyframes livePulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }',
        '    @keyframes fadeUp { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }',
        f'    .gauge-fill {{ stroke-dasharray: {semi_len:.2f}; stroke-dashoffset: {target_offset:.2f}; animation: drawGauge 1.25s cubic-bezier(0.22, 1, 0.36, 1) 0.1s backwards; }}',
        '    .live-dot { animation: livePulse 2.4s ease-in-out infinite; }',
        '    .metric-val { animation: fadeUp 0.7s ease-out backwards; }',
        '  </style>',
        '',
        '  <!-- Centered Header + Live Telemetry Dot -->',
        f'  <text x="214" y="22" text-anchor="middle" font-family="{MONO}" font-size="9.8" font-weight="700" letter-spacing="2" fill="{SLATE}">GITHUB METRICS</text>',
        f'  <circle cx="151" cy="18.6" r="2.6" fill="{MINT}" class="live-dot"/>',
        '',
        '  <!-- Topographic Outer Contour Arc & Rim Ticks -->',
        f'  <path d="{semi_arc_path(210.0, 120.0, 86.0, 1.0)}" fill="none" stroke="{SILVER}" stroke-width="0.6" opacity="0.22"/>',
        *ticks,
        f'  <path d="{semi_arc_path(210.0, 120.0, r_main, 1.0)}" fill="none" stroke="{TRACK}" stroke-width="7" stroke-linecap="round"/>',
    ]

    if gauge_ratio > 0:
        parts.append(
            f'  <path d="{semi_arc_path(210.0, 120.0, r_main, 1.0)}" fill="none" stroke="url(#semiGrad)" '
            f'stroke-width="7" stroke-linecap="round" class="gauge-fill"/>'
        )
        parts.append(f'  <circle cx="{tip_x:.2f}" cy="{tip_y:.2f}" r="3.4" fill="{MINT}"/>')
        parts.append(f'  <circle cx="{tip_x:.2f}" cy="{tip_y:.2f}" r="6.2" fill="none" stroke="{MINT}" stroke-width="0.8" opacity="0.4"/>')

    repo_str = "-" if repos is None else str(repos)
    parts.extend([
        '',
        '  <!-- Center Big Number -->',
        f'  <text x="210" y="102" text-anchor="middle" font-family="{MONO}" font-size="38" font-weight="800" fill="{WHITE}">{repo_str}</text>',
        f'  <text x="210" y="122" text-anchor="middle" font-family="{MONO}" font-size="9.2" font-weight="600" letter-spacing="1.6" fill="{MINT}">PUBLIC REPOS</text>',
        '',
        f'  <line x1="20" y1="138" x2="400" y2="138" stroke="url(#stripLine)" stroke-width="1"/>',
        '',
        '  <!-- 4-Column Centered Metrics (floating, no boxes) -->',
    ])

    for i, (cx, label, val_str) in enumerate(metrics):
        font_sz = 16 if len(val_str) >= 5 else 18
        delay = 0.12 * i
        parts.append(
            f'  <text x="{cx}" y="166" text-anchor="middle" font-family="{MONO}" font-size="{font_sz}" '
            f'font-weight="800" fill="{WHITE}" class="metric-val" style="animation-delay:{delay:.2f}s">{val_str}</text>'
        )
        parts.append(
            f'  <text x="{cx}" y="184" text-anchor="middle" font-family="{MONO}" font-size="8.8" '
            f'letter-spacing="0.9" fill="{SLATE}">{label}</text>'
        )
        if i < len(metrics) - 1:
            div_x = (118, 210, 302)[i]
            parts.append(f'  <line x1="{div_x}" y1="152" x2="{div_x}" y2="184" stroke="{TRACK}" stroke-width="1"/>')

    parts.append('</svg>')
    return "\n".join(parts)


def langs_svg(d):
    items = []
    if d is not None and d.get("langs"):
        total = float(sum(d["langs"].values()))
        if total > 0:
            ranked = sorted(d["langs"].items(), key=lambda kv: kv[1], reverse=True)[:6]
            for i, (name, size) in enumerate(ranked):
                items.append((name, size * 100.0 / total, LANG_COLORS[i]))

    radii = [82.0, 70.0, 58.0, 46.0, 34.0, 22.0]
    cx, cy = 210.0, 126.0

    css_rules = []
    arc_lines = []
    if items:
        max_pct = max(p for _, p, _ in items)
        for i, (name, pct, color) in enumerate(items):
            r = radii[i]
            ratio = max(0.02, min(0.96, (pct / max_pct) * 0.92))
            arc_len = math.pi * r * ratio
            full_len = math.pi * r
            arc_lines.append(
                f'  <path d="{semi_arc_path(cx, cy, r, 1.0)}" fill="none" stroke="{TRACK}" '
                f'stroke-width="4.5" stroke-linecap="round" opacity="0.55"/>'
            )
            css_rules.append(
                f'    @keyframes arcIn{i} {{ from {{ stroke-dashoffset: {full_len:.2f}; }} '
                f'to {{ stroke-dashoffset: {full_len - arc_len:.2f}; }} }}'
            )
            arc_lines.append(
                f'  <path d="{semi_arc_path(cx, cy, r, 1.0)}" fill="none" stroke="{color}" '
                f'stroke-width="4.5" stroke-linecap="round" '
                f'style="stroke-dasharray:{full_len:.2f};stroke-dashoffset:{full_len - arc_len:.2f};'
                f'animation:arcIn{i} 1.0s cubic-bezier(0.22,1,0.36,1) {0.08 * i:.2f}s backwards;"/>'
            )
            if i < 2:
                tx, ty = arc_point(cx, cy, r, 180.0 - 180.0 * ratio)
                arc_lines.append(f'  <circle cx="{tx:.2f}" cy="{ty:.2f}" r="2.6" fill="{color}"/>')
    else:
        for r in radii[:4]:
            arc_lines.append(
                f'  <path d="{semi_arc_path(cx, cy, r, 1.0)}" fill="none" stroke="{TRACK}" '
                f'stroke-width="4.5" stroke-linecap="round" opacity="0.45"/>'
            )

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="420" height="205" viewBox="0 0 420 205">',
        '  <defs>',
        '    <linearGradient id="lLine" x1="0" y1="0" x2="1" y2="0">',
        f'      <stop offset="0%" stop-color="{SILVER}" stop-opacity="0"/>',
        f'      <stop offset="50%" stop-color="{SILVER}" stop-opacity="0.38"/>',
        f'      <stop offset="100%" stop-color="{SILVER}" stop-opacity="0"/>',
        '    </linearGradient>',
        '  </defs>',
        '  <style>',
        *css_rules,
        '  </style>',
        '',
        f'  <text x="210" y="22" text-anchor="middle" font-family="{MONO}" font-size="9.8" font-weight="700" letter-spacing="2" fill="{SLATE}">MOST USED LANGUAGES</text>',
        '',
        '  <!-- Concentric Topographic Language Arcs -->',
        *arc_lines,
        f'  <circle cx="{cx:.0f}" cy="{cy:.0f}" r="2.2" fill="{SLATE}" opacity="0.5"/>',
        '',
        f'  <line x1="20" y1="138" x2="400" y2="138" stroke="url(#lLine)" stroke-width="1"/>',
        '',
    ]

    if items:
        parts.append('  <!-- Balanced 2-row Inline Legend -->')
        col_xs = [34, 162, 286]
        row_ys = [159, 183]
        for i, (name, pct, color) in enumerate(items):
            col = i % 3
            row = i // 3
            lx = col_xs[col]
            ly = row_ys[row]
            disp_name = name if len(name) <= 11 else name[:10] + "."
            parts.append(f'  <circle cx="{lx}" cy="{ly - 3.5:.1f}" r="3" fill="{color}"/>')
            parts.append(
                f'  <text x="{lx + 9}" y="{ly}" font-family="{SANS}" font-size="11" font-weight="600" fill="{WHITE}">'
                f'{escape(disp_name)} <tspan font-family="{MONO}" font-size="10" fill="{SILVER}">{pct:.1f}%</tspan></text>'
            )
    else:
        parts.append(
            f'  <text x="210" y="169" text-anchor="middle" font-family="{MONO}" font-size="11" fill="{SLATE}">'
            f'Belum ada data bahasa di repository publik.</text>'
        )

    parts.append('</svg>')
    return "\n".join(parts)


def iso_box(cx, base_y, w_half, depth_dx, depth_dy, height, top_fill, left_fill, right_fill, stroke="none", sw=0.0):
    lx = cx - w_half
    ly = base_y - 2.2
    rx = cx + w_half
    ry = base_y

    fl_x, fl_y = lx, ly - height
    fr_x, fr_y = rx, ry - height
    br_x, br_y = rx + depth_dx, ry - depth_dy - height
    bl_x, bl_y = lx + depth_dx, ly - depth_dy - height
    bbr_x, bbr_y = rx + depth_dx, ry - depth_dy

    left_pts = f"{lx:.1f},{ly:.1f} {rx:.1f},{ry:.1f} {fr_x:.1f},{fr_y:.1f} {fl_x:.1f},{fl_y:.1f}"
    right_pts = f"{rx:.1f},{ry:.1f} {bbr_x:.1f},{bbr_y:.1f} {br_x:.1f},{br_y:.1f} {fr_x:.1f},{fr_y:.1f}"
    top_pts = f"{fl_x:.1f},{fl_y:.1f} {fr_x:.1f},{fr_y:.1f} {br_x:.1f},{br_y:.1f} {bl_x:.1f},{bl_y:.1f}"

    st = f' stroke="{stroke}" stroke-width="{sw:.1f}" stroke-linejoin="round"' if stroke != "none" else ""
    return [
        f'    <polygon points="{left_pts}" fill="{left_fill}"{st}/>',
        f'    <polygon points="{right_pts}" fill="{right_fill}"{st}/>',
        f'    <polygon points="{top_pts}" fill="{top_fill}"{st}/>',
    ], (lx, ly, rx, ry, fl_x, fl_y, fr_x, fr_y, br_x, br_y, bl_x, bl_y)


def activity_svg(d):
    days = d.get("days", []) if d else []
    if not days:
        today = datetime.utcnow().date()
        days = [((today - timedelta(days=30 - i)).strftime("%Y-%m-%d"), 0) for i in range(31)]

    w, h = 860, 276
    pad_l, pad_r = 44.0, 54.0
    plot_w = w - pad_l - pad_r
    base_y = 208.0
    max_b_h = 108.0

    counts = [int(c) for _, c in days]
    total_31 = sum(counts)
    active_days = sum(1 for c in counts if c > 0)
    avg_day = total_31 / max(len(days), 1)
    max_val = max(counts, default=0)

    peak_idx = 0
    for i, c in enumerate(counts):
        if c >= counts[peak_idx]:
            peak_idx = i

    parsed_dates = []
    for dt_str, _ in days:
        try:
            parsed_dates.append(datetime.strptime(dt_str, "%Y-%m-%d"))
        except Exception:
            parsed_dates.append(None)

    peak_lbl = parsed_dates[peak_idx].strftime("%d %b") if parsed_dates[peak_idx] else days[peak_idx][0][-5:]

    n = len(days)
    step_x = plot_w / max(n - 1, 1)
    w_half = 8.4
    depth_dx = 7.6
    depth_dy = 6.2
    peak_cx = pad_l + peak_idx * step_x

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        '  <defs>',
        '    <linearGradient id="nightSky" x1="0" y1="0" x2="0" y2="1">',
        '      <stop offset="0%" stop-color="#070B12"/>',
        '      <stop offset="58%" stop-color="#0C1420"/>',
        '      <stop offset="100%" stop-color="#111C2C"/>',
        '    </linearGradient>',
        '    <radialGradient id="moonGlow" cx="50%" cy="50%" r="50%">',
        f'      <stop offset="0%" stop-color="{SILVER}" stop-opacity="0.28"/>',
        f'      <stop offset="100%" stop-color="{SILVER}" stop-opacity="0"/>',
        '    </radialGradient>',
        '    <radialGradient id="cityAura" cx="50%" cy="62%" r="48%">',
        f'      <stop offset="0%" stop-color="{MINT}" stop-opacity="0.22"/>',
        '      <stop offset="48%" stop-color="#0EA5E9" stop-opacity="0.07"/>',
        '      <stop offset="100%" stop-color="#070B12" stop-opacity="0"/>',
        '    </radialGradient>',
        '    <linearGradient id="deckTop" x1="0" y1="0" x2="1" y2="0">',
        '      <stop offset="0%" stop-color="#0F1722" stop-opacity="0.88"/>',
        '      <stop offset="50%" stop-color="#1A2637" stop-opacity="0.96"/>',
        '      <stop offset="100%" stop-color="#0F1722" stop-opacity="0.88"/>',
        '    </linearGradient>',
        '    <linearGradient id="deckEdge" x1="0" y1="0" x2="1" y2="0">',
        f'      <stop offset="0%" stop-color="{SILVER}" stop-opacity="0"/>',
        f'      <stop offset="16%" stop-color="{SILVER}" stop-opacity="0.32"/>',
        f'      <stop offset="50%" stop-color="{MINT}" stop-opacity="0.68"/>',
        f'      <stop offset="84%" stop-color="{SILVER}" stop-opacity="0.32"/>',
        f'      <stop offset="100%" stop-color="{SILVER}" stop-opacity="0"/>',
        '    </linearGradient>',
        '    <linearGradient id="peakLeft" x1="0" y1="0" x2="0" y2="1">',
        '      <stop offset="0%" stop-color="#6EE7B7"/>',
        '      <stop offset="48%" stop-color="#10B981"/>',
        '      <stop offset="100%" stop-color="#065F46"/>',
        '    </linearGradient>',
        '    <linearGradient id="peakRight" x1="0" y1="0" x2="0" y2="1">',
        '      <stop offset="0%" stop-color="#0F766E"/>',
        '      <stop offset="100%" stop-color="#031D1C"/>',
        '    </linearGradient>',
        '    <linearGradient id="actLeft" x1="0" y1="0" x2="0" y2="1">',
        '      <stop offset="0%" stop-color="#4B5B73"/>',
        '      <stop offset="100%" stop-color="#1A2332"/>',
        '    </linearGradient>',
        '    <linearGradient id="actRight" x1="0" y1="0" x2="0" y2="1">',
        '      <stop offset="0%" stop-color="#222E42"/>',
        '      <stop offset="100%" stop-color="#0C121C"/>',
        '    </linearGradient>',
        '    <linearGradient id="shootGrad" x1="0" y1="0" x2="1" y2="0">',
        f'      <stop offset="0%" stop-color="{WHITE}" stop-opacity="0"/>',
        f'      <stop offset="100%" stop-color="{WHITE}" stop-opacity="0.85"/>',
        '    </linearGradient>',
        '    <linearGradient id="cityReflMint" x1="0" y1="0" x2="0" y2="1">',
        f'      <stop offset="0%" stop-color="{MINT}" stop-opacity="0.28"/>',
        f'      <stop offset="100%" stop-color="{MINT}" stop-opacity="0"/>',
        '    </linearGradient>',
        '    <linearGradient id="cityReflDark" x1="0" y1="0" x2="0" y2="1">',
        '      <stop offset="0%" stop-color="#02050A" stop-opacity="0.65"/>',
        '      <stop offset="100%" stop-color="#02050A" stop-opacity="0"/>',
        '    </linearGradient>',
        '    <filter id="peakGlowNight" x="-80%" y="-40%" width="260%" height="180%">',
        '      <feGaussianBlur stdDeviation="4.5" result="blur"/>',
        '      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>',
        '    </filter>',
        f'    <clipPath id="cardClip"><rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="14"/></clipPath>',
        '  </defs>',
        '  <style>',
        '    @keyframes beaconNight { 0%, 100% { opacity: 1; } 50% { opacity: 0.22; } }',
        '    @keyframes ringNight { 0% { r: 2.6; opacity: 0.9; } 100% { r: 10; opacity: 0; } }',
        '    @keyframes twinkleNight { 0%, 100% { opacity: 0.9; } 50% { opacity: 0.18; } }',
        '    @keyframes liftNight { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }',
        '    @keyframes shootStar { 0% { opacity: 0; transform: translate(-48px, -16px); } 12% { opacity: 0.9; } 30% { opacity: 0; transform: translate(56px, 20px); } 100% { opacity: 0; transform: translate(56px, 20px); } }',
        '    @keyframes moonBreathe { 0%, 100% { opacity: 0.82; transform: scale(1); } 50% { opacity: 1; transform: scale(1.06); } }',
        '    @keyframes auraBreathe { 0%, 100% { opacity: 0.72; } 50% { opacity: 1; } }',
        '    @keyframes winFlicker { 0%, 100% { opacity: 0.86; } 45% { opacity: 0.32; } 60% { opacity: 0.92; } }',
        '    @keyframes reflShimmer { 0%, 100% { opacity: 0.75; } 50% { opacity: 0.35; } }',
        '    .beacon-n { animation: beaconNight 1.8s ease-in-out infinite; }',
        '    .ring-n { animation: ringNight 2.2s ease-out infinite; }',
        '    .star-n { animation: twinkleNight 3.4s ease-in-out infinite; }',
        '    .iso-n { animation: liftNight 0.7s cubic-bezier(0.22, 1, 0.36, 1) backwards; }',
        '    .shoot-star { animation: shootStar 6.5s ease-in-out infinite; }',
        '    .moon-glow { transform-box: fill-box; transform-origin: center; animation: moonBreathe 5.5s ease-in-out infinite; }',
        '    .city-aura { animation: auraBreathe 6s ease-in-out infinite; }',
        '    .win-live { animation: winFlicker 4.8s ease-in-out infinite; }',
        '    .refl-live { animation: reflShimmer 3.8s ease-in-out infinite; }',
        '  </style>',
        '',
        '  <!-- Midnight Sky Rounded Canvas -->',
        f'  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="14" fill="url(#nightSky)" stroke="{TRACK}" stroke-width="1"/>',
        '',
        '  <g clip-path="url(#cardClip)">',
        '  <!-- Twinkling Starfield -->',
    ]

    stars = [
        (48, 72, 1.0, 0.0), (88, 94, 0.85, 0.6), (124, 64, 1.25, 1.2), (174, 86, 0.8, 1.9),
        (216, 68, 1.0, 0.4), (264, 98, 0.85, 2.3), (308, 62, 1.15, 0.9), (354, 84, 0.8, 1.5),
        (398, 66, 1.0, 2.7), (446, 92, 0.9, 0.3), (492, 62, 1.2, 1.1), (542, 82, 0.85, 2.0),
        (588, 68, 1.0, 0.7), (636, 96, 0.8, 1.6), (682, 64, 1.15, 2.5), (722, 88, 0.85, 0.2),
        (764, 108, 0.8, 1.4), (824, 72, 1.05, 0.8), (808, 118, 0.75, 2.2), (32, 118, 0.8, 1.7),
    ]
    for sx, sy, sr, sd in stars:
        parts.append(
            f'  <circle cx="{sx}" cy="{sy}" r="{sr}" fill="{WHITE}" class="star-n" style="animation-delay:{sd:.1f}s"/>'
        )
    # Subtle shooting star across the midnight sky
    parts.append('  <g class="shoot-star">')
    parts.append('    <line x1="582" y1="64" x2="638" y2="84" stroke="url(#shootGrad)" stroke-width="1.2" stroke-linecap="round"/>')
    parts.append(f'    <circle cx="638" cy="84" r="1.5" fill="{WHITE}"/>')
    parts.append('  </g>')

    # Glowing crescent moon in upper right sky
    parts.extend([
        '  <circle cx="792" cy="78" r="26" fill="url(#moonGlow)" class="moon-glow"/>',
        f'  <path d="M 790,66 A 11,11 0 1,0 803,81 A 8.6,8.6 0 1,1 790,66 Z" fill="{WHITE}" opacity="0.86"/>',
        '',
        '  <!-- Soft Midnight City Aura behind peak tower -->',
        f'  <ellipse cx="{peak_cx:.1f}" cy="{base_y - 54:.1f}" rx="235" ry="86" fill="url(#cityAura)" class="city-aura"/>',
        '',
        '  <!-- Distant Background Night Skyline Shadow Silhouette -->',
    ])

    bg_heights = [28, 42, 24, 52, 34, 30, 56, 38, 26, 46, 32, 54, 28, 40, 24, 48, 34, 42, 30, 50, 26, 36]
    bg_w = plot_w / len(bg_heights)
    for bi, bh in enumerate(bg_heights):
        bx = pad_l - 8 + bi * bg_w
        parts.append(
            f'  <rect x="{bx:.1f}" y="{base_y - bh - 4:.1f}" width="{bg_w - 1.5:.1f}" height="{bh + 4:.1f}" '
            f'fill="#070C14" opacity="0.72"/>'
        )

    # Clean UI Header Bar
    parts.extend([
        '',
        '  <!-- UI Header Bar: Left Title + Right KPI Pills -->',
        f'  <circle cx="34" cy="25" r="3" fill="{MINT}" class="beacon-n"/>',
        f'  <text x="45" y="29" font-family="{SANS}" font-size="14" font-weight="700" fill="{WHITE}">Contribution Skyline</text>',
        f'  <rect x="190" y="16" width="76" height="17" rx="8.5" fill="#131D2A" stroke="{TRACK}" stroke-width="0.9"/>',
        f'  <text x="228" y="27.5" text-anchor="middle" font-family="{MONO}" font-size="8" font-weight="700" letter-spacing="0.6" fill="{SLATE}">LAST 31 DAYS</text>',
        '',
        f'  <rect x="526" y="13" width="102" height="24" rx="7" fill="#0E1722" stroke="{TRACK}" stroke-width="0.9"/>',
        f'  <text x="538" y="28.5" font-family="{MONO}" font-size="10.2" font-weight="800" fill="{MINT}">{total_31:,} <tspan fill="{SLATE}" font-size="8.4" font-weight="600">TOTAL</tspan></text>',
        f'  <rect x="636" y="13" width="96" height="24" rx="7" fill="#0E1722" stroke="{TRACK}" stroke-width="0.9"/>',
        f'  <text x="648" y="28.5" font-family="{MONO}" font-size="10.2" font-weight="800" fill="{WHITE}">{active_days} <tspan fill="{SLATE}" font-size="8.4" font-weight="600">ACTIVE</tspan></text>',
        f'  <rect x="740" y="13" width="90" height="24" rx="7" fill="#0E1722" stroke="{TRACK}" stroke-width="0.9"/>',
        f'  <text x="752" y="28.5" font-family="{MONO}" font-size="10.2" font-weight="800" fill="{WHITE}">{avg_day:.1f} <tspan fill="{SLATE}" font-size="8.4" font-weight="600">/DAY</tspan></text>',
        f'  <line x1="28" y1="48" x2="{w - 28}" y2="48" stroke="{TRACK}" stroke-width="0.9" opacity="0.8"/>',
    ])

    # 3D Isometric Ground Platform Deck
    deck_fl_x, deck_fl_y = pad_l - 16, base_y + 5
    deck_fr_x, deck_fr_y = pad_l + plot_w + 18, base_y + 5
    deck_br_x, deck_br_y = deck_fr_x + 20, deck_fr_y - 15
    deck_bl_x, deck_bl_y = deck_fl_x + 20, deck_fl_y - 15
    parts.extend([
        '',
        '  <!-- 3D Night Ground Deck -->',
        f'  <polygon points="{deck_fl_x:.1f},{deck_fl_y:.1f} {deck_fr_x:.1f},{deck_fr_y:.1f} {deck_br_x:.1f},{deck_br_y:.1f} {deck_bl_x:.1f},{deck_bl_y:.1f}" fill="url(#deckTop)" stroke="{TRACK}" stroke-width="0.9"/>',
        f'  <polygon points="{deck_fl_x:.1f},{deck_fl_y:.1f} {deck_fr_x:.1f},{deck_fr_y:.1f} {deck_fr_x:.1f},{deck_fr_y + 6:.1f} {deck_fl_x:.1f},{deck_fl_y + 6:.1f}" fill="#05090F" stroke="{TRACK}" stroke-width="0.7"/>',
        f'  <line x1="{deck_fl_x:.1f}" y1="{deck_fl_y:.1f}" x2="{deck_fr_x:.1f}" y2="{deck_fr_y:.1f}" stroke="url(#deckEdge)" stroke-width="1.3"/>',
        '',
        '  <!-- Reflected City Night Shadow Under Platform -->',
    ])

    # Cast inverted city shadow / night reflection beneath the deck edge
    for i in range(n):
        _, cnt = days[i]
        cx = pad_l + i * step_x
        if cnt > 0 and max_val > 0:
            norm = cnt / float(max_val)
            rh = min(28.0, (0.42 * norm + 0.58 * math.sqrt(norm)) * 28.0)
            r_fill = "url(#cityReflMint)" if i == peak_idx else "url(#cityReflDark)"
            parts.append(
                f'  <rect x="{cx - w_half:.1f}" y="{deck_fl_y + 6:.1f}" width="{w_half * 2:.1f}" height="{rh:.1f}" rx="1" fill="{r_fill}" class="refl-live" style="animation-delay:{(i % 5) * 0.4:.1f}s"/>'
            )

    parts.append('')
    parts.append('  <!-- Extruded 3D Isometric Night Skyline Towers -->')
    zero_profile = [8, 12, 7, 11, 14, 9, 13, 8, 11, 10, 7, 13, 9, 12, 8, 11, 14, 9, 12, 7, 10]

    for i in range(n - 1, -1, -1):
        dt_str, cnt = days[i]
        cx = pad_l + i * step_x
        is_peak = i == peak_idx and cnt > 0
        delay = 0.01 * i

        if cnt > 0 and max_val > 0:
            norm = cnt / float(max_val)
            blended = 0.42 * norm + 0.58 * math.sqrt(norm)
            bh = max(26.0, blended * max_b_h)

            # Diagonal cast city shadow across the platform toward bottom-right
            parts.append(
                f'  <polygon points="{cx + w_half:.1f},{base_y:.1f} {cx + w_half + min(22.0, bh * 0.24):.1f},{base_y + 4.5:.1f} '
                f'{cx + w_half + min(28.0, bh * 0.28):.1f},{base_y - 2.5:.1f} {cx + w_half + depth_dx:.1f},{base_y - depth_dy:.1f}" '
                f'fill="#020408" opacity="0.58"/>'
            )

            if is_peak:
                box_svg, (_, __, ___, ____, fl_x, fl_y, fr_x, fr_y, br_x, br_y, bl_x, bl_y) = iso_box(
                    cx, base_y, w_half + 1.1, depth_dx + 1.0, depth_dy + 0.8, bh,
                    top_fill="#A7F3D0", left_fill="url(#peakLeft)", right_fill="url(#peakRight)",
                    stroke="#064E3B", sw=0.7
                )
                parts.append(f'  <g class="iso-n" filter="url(#peakGlowNight)" style="animation-delay:{delay:.3f}s">')
                parts.extend(box_svg)

                win_rows = int((bh - 12) / 9.4)
                for wr in range(win_rows):
                    wy = base_y - bh + 7 + wr * 9.4
                    for ci, wc in enumerate((-5.6, -1.6, 2.4)):
                        parts.append(
                            f'    <rect x="{cx + wc:.1f}" y="{wy + ci * 0.42:.1f}" width="2.6" height="4.0" rx="0.4" '
                            f'fill="#ECFDF5" opacity="0.92"/>'
                        )
                    if wr % 2 == 0:
                        parts.append(
                            f'    <polygon points="{fr_x + 2.0:.1f},{wy + 0.5:.1f} {fr_x + 5.2:.1f},{wy - 2.0:.1f} '
                            f'{fr_x + 5.2:.1f},{wy + 1.8:.1f} {fr_x + 2.0:.1f},{wy + 4.3:.1f}" '
                            f'fill="{MINT}" opacity="0.48"/>'
                        )

                crown_svg, (__, ___, ____, _____, cfl_x, cfl_y, cfr_x, cfr_y, cbr_x, cbr_y, cbl_x, cbl_y) = iso_box(
                    cx + 1.7, fl_y - 1.2, 5.5, 5.2, 4.2, 11.5,
                    top_fill=WHITE, left_fill=MINT, right_fill="#0F766E",
                    stroke="#065F46", sw=0.6
                )
                parts.extend(crown_svg)

                tip_x = (cfl_x + cbr_x) / 2.0
                tip_y = (cfl_y + cbr_y) / 2.0
                parts.append(
                    f'    <line x1="{tip_x:.1f}" y1="{tip_y:.1f}" x2="{tip_x:.1f}" y2="{tip_y - 13:.1f}" '
                    f'stroke="{MINT}" stroke-width="1.3" stroke-linecap="round"/>'
                )
                parts.append(f'    <circle cx="{tip_x:.1f}" cy="{tip_y - 14.5:.1f}" r="2.6" fill="none" stroke="{MINT}" stroke-width="1.1" class="ring-n"/>')
                parts.append(f'    <circle cx="{tip_x:.1f}" cy="{tip_y - 14.5:.1f}" r="2.6" fill="{MINT}" class="beacon-n"/>')
                parts.append('  </g>')

                pill_w = 104.0
                px = cx - pill_w - 22.0 if peak_idx > n * 0.65 else cx + 26.0
                py = tip_y - 24.0
                lx_end = px + pill_w if peak_idx > n * 0.65 else px
                parts.append(
                    f'  <line x1="{tip_x:.1f}" y1="{tip_y - 14.5:.1f}" x2="{lx_end:.1f}" y2="{py + 9.5:.1f}" '
                    f'stroke="{MINT}" stroke-width="0.8" stroke-dasharray="2 2" opacity="0.65"/>'
                )
                parts.append(
                    f'  <rect x="{px:.1f}" y="{py:.1f}" width="{pill_w:.1f}" height="19" rx="6" '
                    f'fill="#0B141D" stroke="{MINT}" stroke-width="0.95"/>'
                )
                parts.append(
                    f'  <text x="{px + pill_w / 2:.1f}" y="{py + 12.6:.1f}" text-anchor="middle" font-family="{MONO}" '
                    f'font-size="8.4" font-weight="800" fill="{MINT}">PEAK {cnt} • {peak_lbl}</text>'
                )
            else:
                is_high = cnt >= max_val * 0.15
                top_f = WHITE if is_high else SILVER
                win_c = MINT if is_high else "#FDE68A"  # warm subtle night apartment window glow
                box_svg, (_, __, ___, ____, fl_x, fl_y, fr_x, fr_y, br_x, br_y, bl_x, bl_y) = iso_box(
                    cx, base_y, w_half, depth_dx, depth_dy, bh,
                    top_fill=top_f, left_fill="url(#actLeft)", right_fill="url(#actRight)",
                    stroke="#0A101A", sw=0.6
                )
                parts.append(f'  <g class="iso-n" style="animation-delay:{delay:.3f}s">')
                parts.extend(box_svg)
                win_rows = int((bh - 10) / 9.0)
                for wr in range(win_rows):
                    wy = base_y - bh + 6 + wr * 9.0
                    for ci, wc in enumerate((-5.2, -0.4)):
                        if (i + wr + ci) % 3 == 0:
                            continue
                        win_attr = f' class="win-live" style="animation-delay:{((i + wr) % 7) * 0.6:.1f}s"' if (i + wr + ci) % 4 == 0 else ""
                        parts.append(
                            f'    <rect x="{cx + wc:.1f}" y="{wy + ci * 0.6:.1f}" width="2.8" height="3.8" rx="0.4" '
                            f'fill="{win_c}" opacity="0.82"{win_attr}/>'
                        )
                    if (i + wr) % 2 == 0:
                        parts.append(
                            f'    <polygon points="{fr_x + 1.8:.1f},{wy + 0.5:.1f} {fr_x + 4.8:.1f},{wy - 1.8:.1f} '
                            f'{fr_x + 4.8:.1f},{wy + 1.8:.1f} {fr_x + 1.8:.1f},{wy + 4.1:.1f}" '
                            f'fill="{win_c}" opacity="0.32"/>'
                        )
                parts.append('  </g>')
        else:
            bh = zero_profile[i % len(zero_profile)]
            box_svg, _ = iso_box(
                cx, base_y, w_half, depth_dx, depth_dy, bh,
                top_fill="#222C3D", left_fill="#161F2D", right_fill="#0E141E",
                stroke="#080C14", sw=0.55
            )
            parts.append('  <g>')
            parts.extend(box_svg)
            parts.append('  </g>')

    # Clean 5-day interval dates
    parts.append('')
    parts.append('  <!-- Clean 5-Day Interval Date Axis -->')
    for i, dt_obj in enumerate(parsed_dates):
        if i % 5 == 0 or i == n - 1:
            cx = pad_l + i * step_x
            lbl = dt_obj.strftime("%d %b") if dt_obj else days[i][0][-5:]
            parts.append(f'  <line x1="{cx:.1f}" y1="{deck_fl_y + 6:.1f}" x2="{cx:.1f}" y2="{deck_fl_y + 10:.1f}" stroke="{SLATE_MID}" stroke-width="0.9"/>')
            parts.append(
                f'  <text x="{cx:.1f}" y="{deck_fl_y + 23:.1f}" text-anchor="middle" font-family="{MONO}" '
                f'font-size="9.2" fill="{SLATE}">{lbl}</text>'
            )

    # Clear Bottom UX Legend
    ly = h - 14
    parts.extend([
        '',
        '  <!-- Minimal Scannable Legend -->',
        f'  <rect x="652" y="{ly - 2.5:.1f}" width="8" height="8" rx="2" fill="#222C3D"/>',
        f'  <text x="665" y="{ly + 4.5:.1f}" font-family="{MONO}" font-size="8.0" fill="{SLATE_MID}">Inactive</text>',
        f'  <rect x="716" y="{ly - 2.5:.1f}" width="8" height="8" rx="2" fill="{SILVER}"/>',
        f'  <text x="729" y="{ly + 4.5:.1f}" font-family="{MONO}" font-size="8.0" fill="{SLATE_MID}">Active</text>',
        f'  <rect x="774" y="{ly - 2.5:.1f}" width="8" height="8" rx="2" fill="{MINT}"/>',
        f'  <text x="787" y="{ly + 4.5:.1f}" font-family="{MONO}" font-size="8.0" fill="{MINT}">Peak</text>',
        '  </g>',
        '</svg>',
    ])
    return "\n".join(parts)

def main():
    if PLACEHOLDER:
        data = None
    elif DATA_FILE and os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = collect()

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "streak.svg"), "w", encoding="utf-8") as f:
        f.write(streak_svg(data) + "\n")
    with open(os.path.join(OUT, "stats.svg"), "w", encoding="utf-8") as f:
        f.write(stats_svg(data) + "\n")
    with open(os.path.join(OUT, "top-langs.svg"), "w", encoding="utf-8") as f:
        f.write(langs_svg(data) + "\n")
    with open(os.path.join(OUT, "activity-graph.svg"), "w", encoding="utf-8") as f:
        f.write(activity_svg(data) + "\n")


if __name__ == "__main__":
    main()
