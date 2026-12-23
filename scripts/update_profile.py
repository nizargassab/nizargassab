"""Build the profile's wide and narrow contribution calendars from GitHub."""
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


def main():
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")) if len(sys.argv) > 1 else fetch_data()
    if data["login"] != USER:
        raise ValueError("Unexpected GitHub account")
    calendar = data["contributionsCollection"]["contributionCalendar"]
    OUT.mkdir(parents=True, exist_ok=True)
    for path, mobile in [("calendar.svg", False), ("calendar-mobile.svg", True)]:
        (OUT / path).write_text(render(calendar, mobile), encoding="utf-8")


if __name__ == "__main__":
    main()
