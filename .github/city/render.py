"""Draw the last 365 UTC dates from the GitHub contribution calendar.

Run with Python 3.10+ and an authenticated GitHub CLI. The scheduled workflow
uses GitHub's built-in token. An incomplete response leaves the last SVG intact.
"""
import calendar
from datetime import date, datetime, timedelta, timezone
import json
import math
from pathlib import Path
import subprocess
import time
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[1] / "night-shift" / "activity.svg"
QUERY = """
query($login: String!, $start: DateTime!, $end: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $start, to: $end) {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""
DIGITS = (
    "3e63676b73633e", "1838181818187e", "3e6303061c307f", "7e03031e03037e",
    "060e1e36667f06", "7f60607e03037e", "3e60607e63633e", "7f03060c181818",
    "3e63633e63633e", "3e63633f03033e",
)
COLORS = ("ff829f", "ffc78b", "ff97ce", "ffdeb0", "ffbd86")


def fetch(start, end):
    command = [
        "gh", "api", "graphql", "-f", "query=" + QUERY,
        "-f", "login=akashka005",
        "-f", f"start={start}T00:00:00Z", "-f", f"end={end}T23:59:59Z",
    ]
    for attempt in range(3):
        try:
            reply = json.loads(subprocess.check_output(command, timeout=45))
            if reply.get("errors"):
                raise ValueError("GitHub reported GraphQL errors")
            return reply["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        except (subprocess.SubprocessError, ValueError, KeyError, TypeError):
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def weekly_counts(data, start, end):
    days = {}
    for week in data["weeks"]:
        for item in week["contributionDays"]:
            day = date.fromisoformat(item["date"])
            count = item["contributionCount"]
            if day in days or type(count) is not int or count < 0:
                raise ValueError("Invalid day or duplicate contribution data")
            days[day] = count
    expected = {start + timedelta(days=i) for i in range(365)}
    if set(days) != expected or max(days) != end or sum(days.values()) != data["totalContributions"]:
        raise ValueError("Calendar dates or totals do not match. Keeping the previous city.")
    # Sunday starts a GitHub calendar week. Keep the partial weeks at each end.
    first_sunday = start - timedelta(days=(start.weekday() + 1) % 7)
    weeks = [0] * 53
    for day, count in days.items():
        weeks[(day - first_sunday).days // 7] += count
    return first_sunday, weeks


def rect(x, y, width, height, color):
    return (f'<rect x="{x:g}" y="{y:g}" width="{width:g}" '
            f'height="{height:g}" fill="#{color}"/>')


def tower(index, count, columns, pitch):
    x = 15 + 8.5 * index
    height = 6 + math.ceil(count / columns) * pitch
    y = 121 - height
    color = COLORS[index % len(COLORS)]
    parts = [f'<g id="week-{index + 1:02}" data-count="{count}">',
             rect(x, y, 8.5, height, "382059" if count else "271744"),
             rect(x + .5, y + .5, 7.5, height - .5, "1b153c" if count else "1c1534")]
    if count:
        parts.append(rect(x, y, 8.4, .8, color))
    if count >= 5:
        parts.extend([rect(x + 2, y - 2, 4, 2, "251445"),
                      rect(x + 4, y - 7, .8, 7, "251445"),
                      f'<g class="shine{index % 4}">',
                      f'<circle cx="{x+4:g}" cy="{y-7:g}" r="5" fill="url(#glowff4278)"/>',
                      rect(x + 3.65, y - 7, 1, 1, "ffc8c3"), "</g>"])
    # Split busy weeks into multiple columns so windows never cover the header.
    span = 6.4 / columns
    for j in range(count):
        row, col = divmod(j, columns)
        window = rect(x + 1.1 + col * span + span / 8, y + 3 + row * pitch,
                      span * .75, pitch * .51, color)
        parts.append(f'<g class="lit{(index+j) % 5}">{window}</g>')
    return "".join(parts) + "</g>"


def counter(total):
    digits = str(total)
    scale = min(3.1, 184 / (8 * len(digits)))
    parts = []
    for index, digit in enumerate(digits):
        for row, mask in enumerate(bytes.fromhex(DIGITS[int(digit)])):
            for col in range(7):
                if mask & (64 >> col):
                    parts.append(rect(20 + (8 * index + col) * scale, 50.7 - (7 - row) * scale,
                                      scale + .02, scale + .02, "fff5da"))
    number = '<g shape-rendering="crispEdges">' + "".join(parts) + "</g>"
    return number, 20 + len(digits) * 8 * scale + 8


def render(data, end):
    start = end - timedelta(days=364)
    origin, weeks = weekly_counts(data, start, end)
    columns = min(4, max(1, math.ceil(max(weeks) / 16)))
    pitch = min(4.2, 50 / max(1, math.ceil(max(weeks) / columns)))
    towers = "\n".join(tower(i, n, columns, pitch) for i, n in enumerate(weeks))
    ticks = []
    # Show the last 12 month labels, anchored to the week containing the 1st.
    for back in reversed(range(12)):
        year, month = divmod(end.year * 12 + end.month - 1 - back, 12)
        first = date(year, month + 1, 1)
        x = 15 + 8.5 * ((first - origin).days // 7)
        ticks.append(rect(x, 141, .7, 4, "d1a6fb"))
        ticks.append(f'<text x="{x:g}" y="155">{calendar.month_abbr[first.month].upper()}</text>')
    dates = f"{start:%b %d, %Y} — {end:%b %d, %Y}".upper()
    total = sum(weeks)
    number, label_x = counter(total)
    svg = (HERE / "scene.svg").read_text(encoding="utf-8")
    for name, value in {
        "TITLE": f"{dates} • {total} contributions • One tower per week, one light per contribution",
        "TOWERS": towers, "MONTHS": "\n".join(ticks), "DATES": dates,
        "NUMBER": number, "LABEL_OFFSET": f"{label_x-100:g}",
    }.items():
        marker = "<!-- " + name + " -->" if name != "LABEL_OFFSET" else "LABEL_OFFSET"
        if svg.count(marker) != 1:
            raise ValueError(f"Missing or duplicate template marker: {name}")
        svg = svg.replace(marker, value)
    ET.fromstring(svg)
    return svg


if __name__ == "__main__":
    today = datetime.now(timezone.utc).date()
    calendar_data = fetch(today - timedelta(days=364), today)
    result = render(calendar_data, today)
    OUTPUT.write_text(result, encoding="utf-8", newline="\n")
    print(f"Rendered {calendar_data['totalContributions']} contributions through {today}.")
