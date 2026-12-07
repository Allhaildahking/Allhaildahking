#!/usr/bin/env python3
"""Generate an all-time GitHub contribution streak SVG for the profile README."""

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

API_URL = "https://api.github.com/graphql"
LOGIN = os.environ.get("GITHUB_USER", "Allhaildahking")
TOKEN = os.environ["GITHUB_TOKEN"]
OUTPUT = Path("profile/streak-stats.svg")

QUERY = """
query ContributionHistory($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    createdAt
    contributionsCollection(
      from: $from
      to: $to
    ) {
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


def graphql(from_day: date, to_day: date) -> dict:
    payload = {
        "query": QUERY,
        "variables": {
            "login": LOGIN,
            "from": f"{from_day.isoformat()}T00:00:00Z",
            "to": f"{to_day.isoformat()}T23:59:59Z",
        },
    }
    request = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "Allhaildahking-profile-stats",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL returned HTTP {error.code}: {detail}") from error

    if result.get("errors"):
        raise RuntimeError("GitHub GraphQL error: " + json.dumps(result["errors"]))
    user = result.get("data", {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user not found: {LOGIN}")
    return user


def collect_history():
    today = datetime.now(timezone.utc).date()
    first = graphql(today, today)
    created_at = datetime.fromisoformat(first["createdAt"].replace("Z", "+00:00")).date()
    days = {}
    cursor = created_at

    while cursor <= today:
        end = min(cursor + timedelta(days=364), today)
        user = graphql(cursor, end)
        calendar = user["contributionsCollection"]["contributionCalendar"]
        for week in calendar["weeks"]:
            for item in week["contributionDays"]:
                day = date.fromisoformat(item["date"])
                if cursor <= day <= end:
                    days[day] = int(item["contributionCount"])
        cursor = end + timedelta(days=1)

    return created_at, today, days


def calculate(days, today):
    active = {day for day, count in days.items() if count > 0}
    total = sum(days.values())

    longest = 0
    run = 0
    previous = None
    for day in sorted(days):
        if days[day] > 0:
            run = run + 1 if previous == day - timedelta(days=1) else 1
            longest = max(longest, run)
        else:
            run = 0
        previous = day

    anchor = today if today in active else today - timedelta(days=1)
    current = 0
    if anchor in active:
        cursor = anchor
        while cursor in active:
            current += 1
            cursor -= timedelta(days=1)

    return current, total, longest


def render_svg(created_at, today, current, total, longest):
    values = [
        ("CURRENT STREAK", current, "DAYS"),
        ("ALL-TIME CONTRIBUTIONS", total, "CONTRIBUTIONS"),
        ("LONGEST STREAK", longest, "DAYS"),
    ]
    centers = [255, 750, 1245]
    panels = []
    for (label, value, unit), center in zip(values, centers):
        panels.append(
            f'<text x="{center}" y="158" text-anchor="middle" class="label">{escape(label)}</text>'
            f'<text x="{center}" y="278" text-anchor="middle" class="value">{value:,}</text>'
            f'<text x="{center}" y="330" text-anchor="middle" class="unit">{escape(unit)}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1500" height="480" viewBox="0 0 1500 480" role="img" aria-label="GitHub contribution statistics: current streak {current} days, all-time contributions {total}, longest streak {longest} days">
  <defs>
    <style>
      .label {{ fill: #c6a36a; font-family: Arial, sans-serif; font-size: 24px; font-weight: 600; letter-spacing: 2px; }}
      .value {{ fill: #f5f0e6; font-family: Arial, sans-serif; font-size: 102px; font-weight: 700; }}
      .unit {{ fill: #8f8a80; font-family: Arial, sans-serif; font-size: 21px; letter-spacing: 1px; }}
    </style>
    <linearGradient id="gold" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#e4c17a"/>
      <stop offset="100%" stop-color="#a98243"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="1498" height="478" rx="24" fill="#090909" stroke="#3a3020" stroke-width="2"/>
  <path d="M500 82 V368 M999 82 V368" stroke="#342b1d" stroke-width="1"/>
  <path d="M52 398 H1448" stroke="#342b1d" stroke-width="1"/>
  {''.join(panels)}
  <text x="52" y="438" fill="#8f8a80" font-family="Arial, sans-serif" font-size="16">SINCE {created_at.isoformat()}</text>
  <text x="1448" y="352" text-anchor="end" fill="#8f8a80" font-family="Arial, sans-serif" font-size="16">UPDATED {today.isoformat()}</text>
  <rect x="52" y="48" width="78" height="4.5" rx="2.25" fill="url(#gold)"/>
</svg>
'''


def main():
    created_at, today, days = collect_history()
    current, total, longest = calculate(days, today)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        render_svg(created_at, today, current, total, longest),
        encoding="utf-8",
    )
    print(
        f"Generated {OUTPUT}: current={current}, total={total}, "
        f"longest={longest}, days={len(days)}"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
