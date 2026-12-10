"""Data for the Days tab's day story ("why was this day high or low?").

  DAY_HOURS    {date: [24 hourly kWh]} for the last 75 metered days, from AEP's 15-minute intervals
  DEVICE_DAYS  {date: {device: hours}} for the same days, from the plug states in the sensor log
               (same estimate as Running today: a gap between two "on" readings counts in full,
               a gap where the state changed counts half, gaps over 4 h are skipped)
"""
import csv
import json
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AEP = ROOT / "data" / "aep_interval_log.csv"
DAYS = 75
DEVICES = [("HeatLamp_On", "Heat lamp"), ("FrontCable_On", "Front cable"), ("RearCable_On", "Rear cable"),
           ("CrawlFan_On", "Crawlspace fan"), ("BedHeater_On", "Bedroom heater")]


def day_hours():
    by_day = defaultdict(lambda: [0.0] * 24)
    with open(AEP, newline="", encoding="utf-8-sig") as f:
        for row in csv.reader(f):
            if len(row) < 5 or row[0].strip() != "Electric usage":
                continue
            try:
                date, hour, kwh = row[1].strip(), int(row[2].strip().split(":")[0]), float(row[4])
            except (ValueError, IndexError):
                continue
            by_day[date][hour] += kwh
    keep = sorted(by_day)[-DAYS:]
    return {d: [round(v, 2) for v in by_day[d]] for d in keep}


def device_days(rows, dates):
    out = {}
    for date in dates:
        d0 = datetime.strptime(date, "%Y-%m-%d")
        d1 = d0 + timedelta(days=1)
        prev = [x for x in rows if x[0] < d0][-1:]
        span = prev + [x for x in rows if d0 <= x[0] < d1] + [x for x in rows if x[0] >= d1][:1]
        hours = {}
        for col, name in DEVICES:
            h = 0.0
            for (t0, a), (t1, b) in zip(span, span[1:]):
                if (t1 - t0).total_seconds() > 6 * 3600:
                    continue
                s, e = max(t0, d0), min(t1, d1)
                g = (e - s).total_seconds() / 3600
                if g <= 0:
                    continue
                s0, s1 = (a.get(col) or "").strip(), (b.get(col) or "").strip()
                if s0 == "1" and s1 == "1":
                    h += g
                elif {s0, s1} == {"0", "1"}:
                    h += g / 2
            if h >= 0.1:
                hours[name] = round(h, 1)
        out[date] = hours
    return out


def build():
    import live_data
    hours = day_hours()
    devices = device_days(live_data.read_inbox(), sorted(hours))
    return [f"const DAY_HOURS = {json.dumps(hours, separators=(',', ':'))};",
            f"const DEVICE_DAYS = {json.dumps(devices, separators=(',', ':'))};"]


if __name__ == "__main__":
    h = day_hours()
    import live_data
    d = device_days(live_data.read_inbox(), sorted(h)[-5:])
    for k in sorted(h)[-5:]:
        print(k, round(sum(h[k]), 1), d.get(k))
