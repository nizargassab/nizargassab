"""Refresh the GitHub profile calendars, stats and activity panels."""
from collections import Counter
import json
import os
import sys
import urllib.request
from datetime import date
from html import escape
from pathlib import Path

USER = "nizargassab"
OUT = Path(__file__).resolve().parents[1] / "assets" / "generated"
COLORS = {
    "NONE": "#1d2a3a",
    "FIRST_QUARTILE": "#105537",
    "SECOND_QUARTILE": "#16804b",
    "THIRD_QUARTILE": "#2ebc65",
    "FOURTH_QUARTILE": "#6aeb8e",
}
QUERY = """
query Activity($login: String!) {
  user(login: $login) {
    login
    repositories(first: 100, privacy: PUBLIC, isFork: false, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      nodes { primaryLanguage { name } }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount contributionLevel } }
      }
    }
  }
}
"""


def fetch_data():
    token = os.getenv("GH_TOKEN") or os.environ["GITHUB_TOKEN"]
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USER}}).encode(),
        headers={
            "Authorization": "Bearer " + token,
            "User-Agent": "nizar-profile-calendar",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError(result["errors"])
    return result["data"]["user"]


def text(x, y, label, size=14, color="#aabfd3", weight=400, anchor="start"):
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(label))}</text>'
    )


def square(x, y, color, title=""):
    label = f"<title>{escape(title)}</title>" if title else ""
    return f'<rect x="{x}" y="{y}" width="13" height="13" rx="2.6" fill="{color}">{label}</rect>'


def week_grid(weeks, top, left, mobile):
    parts = []
    size = 15 if mobile else 14
    for row, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        parts.append(text(left - 11, top + row * 16 + 12, label, size, anchor="end"))

    previous_month = None
    for col, week in enumerate(weeks):
        x = left + col * 16
        days = week["contributionDays"]
        first = date.fromisoformat(days[0]["date"])
        # Only label a month when it has room for a three-letter abbreviation.
        if first.month != previous_month and col + 1 < len(weeks):
            following = date.fromisoformat(weeks[col + 1]["contributionDays"][0]["date"])
            if following.month == first.month:
                parts.append(text(x, top - 11, first.strftime("%b"), size))
        previous_month = first.month
        for day in days:
            y = top + 16 * day["weekday"]
            count = day["contributionCount"]
            label = f'{day["date"]} · {count} contribution' + ("" if count == 1 else "s")
            parts.append(square(x, y, COLORS[day["contributionLevel"]], label))
    return parts


def render(calendar, mobile=False):
    weeks = [w for w in calendar["weeks"] if w["contributionDays"]]
    days = [d for week in weeks for d in week["contributionDays"]]
    if not days:
        raise ValueError("GitHub returned an empty contribution calendar")
    first = date.fromisoformat(days[0]["date"])
    last = date.fromisoformat(days[-1]["date"])
    total = calendar["totalContributions"]
    active = sum(d["contributionCount"] > 0 for d in days)
    period = f"{first:%b %d, %Y} – {last:%b %d, %Y}"
    heading = f"{total:,} contribution" + ("" if total == 1 else "s") + " in the last year"
    columns = (len(weeks) + 1) // 2 if mobile else len(weeks)
    left, margin = (60, 19) if mobile else (69, 26)
    width = left + columns * 16 - 3 + margin
    height = 429 if mobile else 234
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" font-family="Arial,Helvetica,sans-serif">',
        f"<title>{heading} · {period}</title>",
        "<desc>Each square is one day. Brighter green indicates more contributions.</desc>",
        f'<rect x=".5" y=".5" width="{width-1}" height="{height-1}" rx="13" '
        'fill="#0d1724" stroke="#26384a"/>',
        text(margin, 36, heading, 22, "#f5f9fc", 600),
    ]
    if mobile:
        parts.append(text(margin, 62, period, 16))
        parts.extend(week_grid(weeks[:columns], 105, left, True))
        parts.extend(week_grid(weeks[columns:], 262, left, True))
    else:
        parts.append(text(width - margin, 35, period, 15, anchor="end"))
        parts.extend(week_grid(weeks, 79, left, False))

    baseline = height - 19
    size = 16 if mobile else 14
    active_label = f"{active} active day" + ("" if active == 1 else "s")
    parts.append(text(margin, baseline, active_label, size))
    key_start = width - margin - 126
    parts.append(text(key_start - 10, baseline, "Less", size, anchor="end"))
    for index, color in enumerate(COLORS.values()):
        parts.append(square(key_start + index * 17, baseline - 12, color))
    parts.append(text(width - margin, baseline, "More", size, anchor="end"))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


BLUE, GREEN, INK = "#75c4ff", "#5edd91", "#d6e4f9"


def save_panel(filename, width, height, title, body):
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" font-family="Arial,Helvetica,sans-serif">'
        f'<title>{escape(title)}</title>'
        f'<rect x=".5" y=".5" width="{width-1}" height="{height-1}" rx="12" '
        'fill="#05132e" stroke="#203856"/>'
        + "\n".join(body) + "</svg>\n"
    )
    (OUT / filename).write_text(svg, encoding="utf-8")


def render_stats(calendar, days, repos):
    first, last = [date.fromisoformat(d["date"]) for d in (days[0], days[-1])]
    current = longest = active = 0
    for d in days:
        current = current + 1 if d["contributionCount"] else 0
        active += int(current > 0)
        longest = max(current, longest)
    best = max(days, key=lambda d: d["contributionCount"])
    peak = date.fromisoformat(best["date"])
    rows = [
        ("Contributions", f'{calendar["totalContributions"]:,}'),
        ("Active days", active),
        ("Longest streak", f"{longest} day" + ("" if longest == 1 else "s")),
        (f"Busiest day · {peak:%b %d}" if active else "Daily high", best["contributionCount"]),
    ]
    body = [text(24, 36, "GitHub activity", 23, BLUE, 700)]
    for index, (label, value) in enumerate(rows):
        y = 73 + index * 32
        body += [f'<circle cx="28" cy="{y-5}" r="3.5" fill="{GREEN}"/>',
                 text(42, y, label, 17, INK), text(411, y, value, 18, GREEN, 700, "end")]
    body.append(text(24, 206, f"{first:%b %d, %Y} – {last:%b %d, %Y}", 14))
    save_panel("stats.svg", 436, 226, "Contribution statistics for Nizar Gassab", body)

    nodes = repos["nodes"]
    langs = Counter(r["primaryLanguage"]["name"] for r in nodes if r.get("primaryLanguage"))
    body = [text(24, 36, "Public repositories", 23, BLUE, 700),
            text(411, 36, repos["totalCount"], 23, GREEN, 700, "end")]
    for i, (lang, count) in enumerate(sorted(langs.items(), key=lambda pair: (-pair[1], pair[0]))[:4]):
        y = 73 + i * 32
        length = round(179 * count / max(langs.values()))
        body += [text(24, y, lang[:16], 16, INK),
                 f'<rect x="183" y="{y-10}" width="179" height="8" rx="4" fill="#192e50"/>',
                 f'<rect x="183" y="{y-10}" width="{length}" height="8" rx="4" fill="{GREEN}"/>',
                 text(411, y, count, 17, INK, 600, "end")]
    if not langs:
        body.append(text(24, 101, "No primary language detected yet.", 16))
    note = "Primary languages · public non-fork repositories"
    if len(nodes) < repos["totalCount"]:
        note = f"Top languages · {len(nodes)} recently updated repositories"
    body.append(text(24, 206, note, 14))
    save_panel("public-profile.svg", 436, 226, "Public non-fork repositories by primary language", body)


def render_months(days):
    months = Counter()
    for day in days:
        months[day["date"][:7]] += day["contributionCount"]
    scale = max(months.values()) or 1
    width = 60 + 64 * len(months)
    body = [text(30, 38, "Monthly contributions", 23, BLUE, 700),
            text(width - 30, 37, days[0]["date"] + " – " + days[-1]["date"], 15, anchor="end")]
    for index, (month, count) in enumerate(months.items()):
        height = max(2, round(count * 107 / scale))
        x = 62 + index * 64
        label = date.fromisoformat(month + "-01").strftime("%b")
        shade = GREEN if count else "#254465"
        body += [f'<rect x="{x-18}" y="{188-height}" width="36" height="{height}" rx="3" fill="{shade}"/>',
                 text(x, 180-height, str(count), 16, INK, 600, "middle"),
                 text(x, 214, label, 16, anchor="middle")]
    save_panel("activity.svg", width, 236, "Contributions grouped by month", body)


def render_snake(calendar, wide):
    # Follow only real cells, including the partial first and last weeks.
    coords = []
    for row in range(7):
        cells = [(75.5 + 16 * col, 85.5 + 16 * row)
                 for col, w in enumerate(calendar["weeks"])
                 if any(day["weekday"] == row for day in w["contributionDays"])]
        coords.extend(reversed(cells) if row % 2 else cells)
    path = "M " + " L ".join(f"{x},{y}" for x, y in coords)
    motion = (
        '<style>@media (prefers-reduced-motion: reduce) { .runner { display:none } }</style>'
        f'<path class="runner" d="{path}" pathLength="1000" fill="none" stroke="#80bfff" '
        'stroke-width="8" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="14 1000">'
        '<animate attributeName="stroke-dashoffset" from="14" to="-1000" dur="36s" '
        'repeatCount="indefinite"/></path>'
    )
    (OUT / "snake.svg").write_text(wide.replace("</svg>", motion + "</svg>"), encoding="utf-8")


def main():
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")) if len(sys.argv) > 1 else fetch_data()
    if data["login"] != USER:
        raise ValueError("Unexpected GitHub account")
    calendar = data["contributionsCollection"]["contributionCalendar"]
    OUT.mkdir(parents=True, exist_ok=True)
    wide = render(calendar)
    (OUT / "calendar.svg").write_text(wide, encoding="utf-8")
    (OUT / "calendar-mobile.svg").write_text(render(calendar, mobile=True), encoding="utf-8")
    days = [d for w in calendar["weeks"] for d in w["contributionDays"]]
    render_stats(calendar, days, data["repositories"])
    render_months(days)
    render_snake(calendar, wide)


if __name__ == "__main__":
    main()
