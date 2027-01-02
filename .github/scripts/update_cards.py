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

# Topografi Minimalis Palette (transparent canvas, blends with GitHub Dark)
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
        weeks = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        days = [(d["date"], int(d["contributionCount"])) for w in weeks for d in w["contributionDays"]]
        return days[-31:]
    except Exception as exc:
        print(f"[warn] GraphQL contributions fetch failed: {exc}", file=sys.stderr)
        today = datetime.utcnow().date()
        return [((today - timedelta(days=30 - i)).strftime("%Y-%m-%d"), 0) for i in range(31)]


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

    return {
        "stars": stars,
        "commits": commits,
        "prs": prs,
        "followers": int(profile.get("followers", 0)),
        "repos": int(profile.get("public_repos", len(own))),
        "langs": langs,
        "days": get_contributions(),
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
    # Semi-circle runs from left (180°) clockwise over the top to right (0°)
    start_x, start_y = cx - r, cy
    end_deg = 180.0 - 180.0 * ratio
    end_x, end_y = arc_point(cx, cy, r, end_deg)
    return f"M {start_x:.2f},{start_y:.2f} A {r:.2f},{r:.2f} 0 0,1 {end_x:.2f},{end_y:.2f}"


def stats_svg(d):
    repos = None if d is None else int(d.get("repos", 0))
    commits = None if d is None else int(d.get("commits", 0))
    stars = None if d is None else int(d.get("stars", 0))
    prs = None if d is None else int(d.get("prs", 0))
    followers = None if d is None else int(d.get("followers", 0))

    # Scale semicircle gauge gracefully (full at 20 public repos, min 8% when > 0)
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

    # Subtle topographic contour ticks along the outer rim (every 30 deg)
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
            # Normalize visually so the #1 language fills ~92% of the semicircle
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


def make_sine_wave(width, base_y, amp, freq, phase, steps=86):
    pts = []
    for i in range(steps + 1):
        x = (width * i) / steps
        y = base_y + amp * math.sin((i / steps) * freq * 2.0 * math.pi + phase)
        pts.append(f"{'M' if i == 0 else 'L'} {x:.1f},{y:.1f}")
    return " ".join(pts)


def activity_svg(d):
    days = d.get("days", []) if d else []
    if not days:
        today = datetime.utcnow().date()
        days = [((today - timedelta(days=30 - i)).strftime("%Y-%m-%d"), 0) for i in range(31)]

    w, h = 860, 232
    center_y = 132.0
    max_half_h = 56.0
    pad_l, pad_r = 56.5, 56.5
    plot_w = w - pad_l - pad_r

    counts = [int(c) for _, c in days]
    total_31 = sum(counts)
    active_days = sum(1 for c in counts if c > 0)
    avg_day = total_31 / max(len(days), 1)
    max_val = max(counts, default=0)

    peak_idx = 0
    for i, c in enumerate(counts):
        if c >= counts[peak_idx]:
            peak_idx = i

    wave_a = make_sine_wave(w, center_y, 13.5, 1.45, 0.35)
    wave_b = make_sine_wave(w, center_y, 9.2, 1.45, 3.55)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        '  <defs>',
        '    <linearGradient id="horizon" x1="0" y1="0" x2="1" y2="0">',
        f'      <stop offset="0%" stop-color="{SILVER}" stop-opacity="0"/>',
        f'      <stop offset="18%" stop-color="{SILVER}" stop-opacity="0.35"/>',
        f'      <stop offset="82%" stop-color="{SILVER}" stop-opacity="0.35"/>',
        f'      <stop offset="100%" stop-color="{SILVER}" stop-opacity="0"/>',
        '    </linearGradient>',
        '  </defs>',
        '  <style>',
        '    @keyframes driftSlow { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-2.5px); } }',
        '    @keyframes driftAlt { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(2.5px); } }',
        '    @keyframes radarPing { 0% { r: 3; opacity: 0.9; } 100% { r: 12; opacity: 0; } }',
        '    .wave-a { animation: driftSlow 7s ease-in-out infinite; }',
        '    .wave-b { animation: driftAlt 8.5s ease-in-out infinite; }',
        '    .peak-ring { animation: radarPing 2.2s ease-out infinite; }',
        '  </style>',
        '',
        '  <!-- Centered Header & Telemetry Subtitle -->',
        f'  <text x="430" y="24" text-anchor="middle" font-family="{MONO}" font-size="10" font-weight="700" letter-spacing="2" fill="{SLATE}">CONTRIBUTION WAVEFORM • LAST 31 DAYS</text>',
        f'  <text x="430" y="45" text-anchor="middle" font-family="{MONO}" font-size="11.5" font-weight="700" fill="{MINT}">'
        f'{total_31:,} Contributions <tspan fill="{SLATE}" font-weight="500">  •  {active_days} Active Days  •  Avg {avg_day:.1f}/day</tspan></text>',
        '',
        '  <!-- Subtle Floating Topographic Waves -->',
        f'  <path d="{wave_a}" fill="none" stroke="{SILVER}" stroke-width="0.7" opacity="0.16" class="wave-a"/>',
        f'  <path d="{wave_b}" fill="none" stroke="{MINT}" stroke-width="0.7" opacity="0.14" class="wave-b"/>',
        '',
        '  <!-- Center Horizon Line -->',
        f'  <line x1="24" y1="{center_y:.1f}" x2="836" y2="{center_y:.1f}" stroke="url(#horizon)" stroke-width="1"/>',
        '',
        '  <!-- Mirrored Waveform Bars -->',
    ]

    n = len(days)
    bar_coords = []
    for i, (dt_str, cnt) in enumerate(days):
        x = pad_l + (plot_w * i / max(n - 1, 1))
        if max_val > 0 and cnt > 0:
            norm = cnt / float(max_val)
            # Blended curve keeps moderate days visible while letting peaks stand tall
            blended = 0.45 * norm + 0.55 * math.sqrt(norm)
            half_h = max(4.2, blended * max_half_h)
        else:
            half_h = 2.5

        if i == peak_idx and cnt > 0:
            color = MINT
            sw = 4.4
            op = "1"
        elif cnt > 0 and max_val > 0 and cnt >= max_val * 0.15:
            color = WHITE
            sw = 3.0
            op = "0.95"
        elif cnt > 0:
            color = SILVER
            sw = 2.8
            op = "0.78"
        else:
            color = SLATE_BAR
            sw = 2.6
            op = "0.65"

        parts.append(
            f'  <line x1="{x:.1f}" y1="{center_y - half_h:.1f}" x2="{x:.1f}" y2="{center_y + half_h:.1f}" '
            f'stroke="{color}" stroke-width="{sw}" stroke-linecap="round" opacity="{op}"/>'
        )
        bar_coords.append((x, center_y - half_h, dt_str, cnt))

    # Smart Peak Highlight Label (flips left when peak is on right side)
    if max_val > 0:
        px, py, pdt, pcnt = bar_coords[peak_idx]
        try:
            p_label = datetime.strptime(pdt, "%Y-%m-%d").strftime("%d %b")
        except Exception:
            p_label = pdt[-5:]
        parts.append('')
        parts.append('  <!-- Peak Highlight Label -->')
        parts.append(f'  <circle cx="{px:.1f}" cy="{py - 2:.1f}" r="3" fill="none" stroke="{MINT}" stroke-width="1.2" class="peak-ring"/>')
        parts.append(f'  <circle cx="{px:.1f}" cy="{py - 2:.1f}" r="3" fill="{MINT}"/>')
        if peak_idx > n * 0.65:
            parts.append(
                f'  <text x="{px - 12:.1f}" y="{py + 1.5:.1f}" text-anchor="end" font-family="{MONO}" '
                f'font-size="9.5" font-weight="700" fill="{MINT}">Peak: {pcnt} • {p_label}</text>'
            )
        else:
            parts.append(
                f'  <text x="{px + 12:.1f}" y="{py + 1.5:.1f}" font-family="{MONO}" '
                f'font-size="9.5" font-weight="700" fill="{MINT}">Peak: {pcnt} • {p_label}</text>'
            )

    parts.append('')
    parts.append('  <!-- Date Labels -->')
    for i, (x, _, dt_str, _) in enumerate(bar_coords):
        if i % 5 == 0 or i == n - 1:
            try:
                lbl = datetime.strptime(dt_str, "%Y-%m-%d").strftime("%d %b")
            except Exception:
                lbl = dt_str[-5:]
            parts.append(
                f'  <text x="{x:.1f}" y="{h - 16}" text-anchor="middle" font-family="{MONO}" '
                f'font-size="9.6" fill="{SLATE}">{lbl}</text>'
            )

    parts.append('</svg>')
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
    with open(os.path.join(OUT, "stats.svg"), "w", encoding="utf-8") as f:
        f.write(stats_svg(data) + "\n")
    with open(os.path.join(OUT, "top-langs.svg"), "w", encoding="utf-8") as f:
        f.write(langs_svg(data) + "\n")
    with open(os.path.join(OUT, "activity-graph.svg"), "w", encoding="utf-8") as f:
        f.write(activity_svg(data) + "\n")


if __name__ == "__main__":
    main()