#!/usr/bin/env python3
"""Generate the all-time GitHub contribution card for the profile README."""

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

HISTORY_QUERY = """
query ContributionHistory($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    createdAt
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

COMMIT_TOTAL_QUERY = """
query StreakCommitTotal($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
    }
  }
}
"""


def graphql(query: str, from_day: date, to_day: date) -> dict:
    payload = {
        "query": query,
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
    first = graphql(HISTORY_QUERY, today, today)
    created_at = datetime.fromisoformat(first["createdAt"].replace("Z", "+00:00")).date()
    days = {}
    cursor = created_at

    while cursor <= today:
        end = min(cursor + timedelta(days=364), today)
        user = graphql(HISTORY_QUERY, cursor, end)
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
    streak_start = None
    if anchor in active:
        cursor = anchor
        while cursor in active:
            current += 1
            streak_start = cursor
            cursor -= timedelta(days=1)

    return current, total, longest, streak_start, anchor if current else None


def current_streak_commits(streak_start, streak_end):
    """Sum one-day commit totals to avoid unstable multi-day aggregate responses."""
    if not streak_start or not streak_end:
        return 0

    daily_totals = []
    cursor = streak_start
    while cursor <= streak_end:
        user = graphql(COMMIT_TOTAL_QUERY, cursor, cursor)
        count = int(user["contributionsCollection"]["totalCommitContributions"])
        daily_totals.append((cursor, count))
        cursor += timedelta(days=1)

    total = sum(count for _, count in daily_totals)
    print(
        "Streak commit audit: "
        + ", ".join(f"{day.isoformat()}={count}" for day, count in daily_totals)
        + f"; daily_sum={total}"
    )
    return total


def render_svg(created_at, today, current, total, longest, streak_commits):
    values = [
        ("CURRENT STREAK", current, "DAYS"),
        ("TOTAL CONTRIBUTIONS", total, "CONTRIBUTIONS"),
        ("LONGEST STREAK", longest, "DAYS"),
        ("STREAK COMMITS", streak_commits, "COMMITS"),
    ]
    centers = [195, 565, 935, 1305]
    panels = []
    for (label, value, unit), center in zip(values, centers):
        panels.append(
            f'<text x="{center}" y="172" text-anchor="middle" class="label">{escape(label)}</text>'
            f'<text x="{center}" y="306" text-anchor="middle" class="value">{value:,}</text>'
            f'<text x="{center}" y="360" text-anchor="middle" class="unit">{escape(unit)}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1500" height="520" viewBox="0 0 1500 520" role="img" aria-label="GitHub contribution statistics: current streak {current} days, total contributions {total}, longest streak {longest} days, and {streak_commits} commits during the current streak">
  <defs>
    <linearGradient id="blue" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#3988f7"/>
      <stop offset="50%" stop-color="#3988f7"/>
      <stop offset="100%" stop-color="#14243a"/>
    </linearGradient>
    <linearGradient id="panel" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#15181e"/>
      <stop offset="100%" stop-color="#08090b"/>
    </linearGradient>
    <filter id="softGlow" x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation="7" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <style>
      .eyebrow {{ fill: #858c98; font-family: Arial, sans-serif; font-size: 16px; font-weight: 600; letter-spacing: 4px; }}
      .label {{ fill: #3988f7; font-family: Arial, sans-serif; font-size: 21px; font-weight: 600; letter-spacing: 1.4px; }}
      .value {{ fill: #e7e9ed; font-family: Arial, sans-serif; font-size: 96px; font-weight: 700; }}
      .unit {{ fill: #858c98; font-family: Arial, sans-serif; font-size: 19px; letter-spacing: 2px; }}
      .foot {{ fill: #5d6571; font-family: Arial, sans-serif; font-size: 17px; letter-spacing: 1px; }}
    </style>
  </defs>
  <rect x="1" y="1" width="1498" height="518" rx="26" fill="url(#panel)" stroke="#252a33" stroke-width="2"/>
  <path d="M24 3 H1476" stroke="url(#blue)" stroke-width="4" opacity=".9"/>
  <rect x="52" y="52" width="7" height="27" rx="3.5" fill="url(#blue)" filter="url(#softGlow)"/>
  <text x="76" y="73" class="eyebrow">GITHUB CONTRIBUTION RECORD</text>
  <circle cx="1445" cy="65" r="5" fill="#3988f7"/>
  <text x="1428" y="71" text-anchor="end" class="eyebrow">ALL-TIME</text>
  <path d="M380 140 V395 M750 140 V395 M1120 140 V395" stroke="#252a33" stroke-width="1.5"/>
  <path d="M52 425 H1448" stroke="#252a33" stroke-width="1.5"/>
  {''.join(panels)}
  <text x="52" y="478" class="foot">TRACKING SINCE {created_at.isoformat()}</text>
  <text x="1448" y="478" text-anchor="end" class="foot">LAST UPDATED {today.isoformat()}</text>
  <path d="M52 500 H230" stroke="url(#blue)" stroke-width="2" opacity=".8"/>
</svg>
'''


def main():
    created_at, today, days = collect_history()
    current, total, longest, streak_start, streak_end = calculate(days, today)
    streak_commits = current_streak_commits(streak_start, streak_end)
    if streak_start and streak_end:
        print(f"Streak date range: {streak_start.isoformat()} through {streak_end.isoformat()}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        render_svg(created_at, today, current, total, longest, streak_commits),
        encoding="utf-8",
    )
    print(
        f"Generated {OUTPUT}: current={current}, total={total}, "
        f"longest={longest}, streak_commits={streak_commits}, days={len(days)}"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
