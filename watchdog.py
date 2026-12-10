"""Missed-report watchdog, run by .github/workflows/watchdog.yml.

Home Temp Report runs on a schedule. If one HomePod, sensor or plug doesn't answer, the
whole Shortcut stops and nothing is saved. This script spots that.

1. Learns the schedule from the data: report times seen on at least 60% of the last
   10 days (within +/- 12 minutes) count as scheduled slots. Nothing is hard-coded, so
   changing the automations in Shortcuts needs no change here.
2. A slot counts as missed when its deadline (slot + 40 min) has passed and no reading
   arrived between 15 min before and 40 min after it.
3. Prints the most recent missed slot from the last 3 hours as `missed=YYYY-MM-DD HH:MM`
   (the workflow sends one notification per slot), or nothing.
"""
import csv
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

INBOX = Path(__file__).resolve().parent / "data" / "home_sensors_inbox.csv"
LEARN_DAYS, SHARE, CLUSTER_MIN = 10, 0.6, 12
BEFORE, AFTER, LOOKBACK_H = timedelta(minutes=15), timedelta(minutes=40), 3


def readings():
    out = []
    with open(INBOX, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                out.append(datetime.strptime(r["Date"] + " " + r["Time"], "%Y-%m-%d %H:%M"))
            except (KeyError, TypeError, ValueError):
                pass
    return sorted(out)


def learn_slots(times, now):
    start = (now - timedelta(days=LEARN_DAYS)).replace(hour=0, minute=0)
    recent = [t for t in times if start <= t < now.replace(hour=0, minute=0)]
    days = len({t.date() for t in recent})
    if days < 5:
        return []
    mins = sorted(t.hour * 60 + t.minute for t in recent)
    clusters, cur = [], [mins[0]] if mins else []
    for m in mins[1:]:
        if m - cur[-1] <= CLUSTER_MIN:
            cur.append(m)
        else:
            clusters.append(cur)
            cur = [m]
    if cur:
        clusters.append(cur)
    slots = []
    for c in clusters:
        hit_days = {t.date() for t in recent if c[0] <= t.hour * 60 + t.minute <= c[-1]}
        if len(hit_days) >= SHARE * days:
            slots.append(sorted(c)[len(c) // 2])
    return slots


def check(now=None):
    now = now or datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
    times = readings()
    slots = learn_slots(times, now)
    missed = None
    for day in (now.date() - timedelta(days=1), now.date()):
        for m in slots:
            slot = datetime.combine(day, datetime.min.time()) + timedelta(minutes=m)
            due = slot + AFTER
            if not (now - timedelta(hours=LOOKBACK_H) < due <= now):
                continue
            if not any(slot - BEFORE <= t <= slot + AFTER for t in times):
                missed = slot if missed is None or slot > missed else missed
    return slots, missed, times[-1] if times else None


if __name__ == "__main__":
    slots, missed, last = check()
    print("slots:", " ".join("%02d:%02d" % divmod(m, 60) for m in slots))
    print("last reading:", last)
    if missed:
        line = "missed=" + missed.strftime("%Y-%m-%d %H:%M")
        print(line)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(line + "\n" + "last=" + (last.strftime("%-I:%M %p %a") if last else "none") + "\n")
    sys.exit(0)
