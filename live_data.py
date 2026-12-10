"""Live pieces of the dashboard, rebuilt after every sensor reading.

Builds two things from data/home_sensors_inbox.csv:

  RUNNING_TODAY  page constant: for each switched device (heat lamp, front and rear heat
                 cables, crawlspace fan, bedroom heater), whether it is on in the latest
                 reading, roughly how long it has been on since midnight, and what that cost.
  status.json    a small file published with the site for the phone widget: the latest
                 readings, what is running, today's device cost and an overall status.

On-time is estimated from the readings, which come every 1.5-2 hours: a gap between two
"on" readings counts in full, a gap where the state changed counts half. So treat the
hours as approximate (about +/- one reading gap), not metered.
"""
import csv
import json
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INBOX = ROOT / "data" / "home_sensors_inbox.csv"
STATUS = ROOT / "status.json"

# Watts while on. None = not measured yet (the page then shows hours but no cost).
DEVICES = [
    ("HeatLamp_On",  "Heat lamp",      500,  "two 250 W bulbs"),
    ("FrontCable_On", "Front cable",   None, "not metered yet"),
    ("RearCable_On",  "Rear cable",    None, "not metered yet"),
    ("CrawlFan_On",   "Crawlspace fan", 4.6, "measured on quiet setting"),
    ("BedHeater_On",  "Bedroom heater", 1500, "nameplate; AEP showed ~1.3-1.5 kW"),
]
MAX_GAP_H = 4.0          # a longer gap (missed reports) is not counted as on-time


def _num(v):
    try:
        return float(str(v).replace("°F", "").strip())
    except (TypeError, ValueError):
        return None


def read_inbox():
    rows = []
    with open(INBOX, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                dt = datetime.strptime(r["Date"] + " " + r["Time"], "%Y-%m-%d %H:%M")
            except (KeyError, TypeError, ValueError):
                continue
            rows.append((dt, r))
    rows.sort(key=lambda x: x[0])
    return rows


def _state(r, col):
    v = (r.get(col) or "").strip()
    return 1 if v == "1" else 0 if v == "0" else None


def running_today(rows, rate):
    if not rows:
        return {"asOf": None, "devices": [], "costToday": 0}
    last_dt = rows[-1][0]
    midnight = last_dt.replace(hour=0, minute=0)
    # the last reading before midnight sets the state at midnight
    prev = [x for x in rows if x[0] < midnight][-1:]
    today = prev + [x for x in rows if x[0] >= midnight]
    out, total = [], 0.0
    for col, name, watts, note in DEVICES:
        hours, on_since = 0.0, None
        for (t0, a), (t1, b) in zip(today, today[1:]):
            s0, s1 = _state(a, col), _state(b, col)
            start = max(t0, midnight)
            gap = (t1 - start).total_seconds() / 3600
            if gap <= 0 or (t1 - t0).total_seconds() / 3600 > MAX_GAP_H:
                continue
            if s0 == 1 and s1 == 1:
                hours += gap
            elif (s0, s1) in ((0, 1), (1, 0)):
                hours += gap / 2
        now_on = _state(rows[-1][1], col)
        if now_on == 1:
            # walk back to the first "on" reading of the current run
            for t, r in reversed(rows):
                if _state(r, col) != 1:
                    break
                on_since = t
        cost = round(hours * watts / 1000 * rate, 2) if watts else None
        if cost:
            total += cost
        out.append({"name": name, "on": now_on, "hours": round(hours, 1),
                     "onSince": on_since.strftime("%Y-%m-%d %H:%M") if on_since else None,
                     "watts": watts, "cost": cost, "note": note})
    return {"asOf": last_dt.strftime("%Y-%m-%d %H:%M"), "devices": out,
            "costToday": round(total, 2)}


def status_doc(rows, running, built_at):
    if not rows:
        return {"ok": False, "message": "no readings"}
    dt, r = rows[-1]
    crawl, fridge = _num(r.get("Crawlspace_Temp_F")), _num(r.get("Fridge_Temp_F"))
    level, msg = "ok", "All good"
    if crawl is not None and crawl < 40:
        level, msg = "alert", "Crawlspace below 40°F"
    elif fridge is not None and fridge > 40:
        level, msg = "alert", "Fridge above 40°F"
    elif crawl is not None and crawl < 45:
        level, msg = "watch", "Crawlspace under 45°F"
    return {
        "asOf": dt.strftime("%Y-%m-%dT%H:%M"),      # local time (America/New_York)
        "builtAt": built_at,
        "level": level, "message": msg,
        "crawl": crawl, "crawlRH": _num(r.get("Crawlspace_Humidity_pct")),
        "basement": _num(r.get("Basement_Temp_F")), "main": _num(r.get("Main_Temp_F")),
        "fridge": fridge,
        "running": [d["name"] for d in running["devices"] if d["on"] == 1],
        "costToday": running["costToday"],
        "page": "https://tfpleebo.github.io/Home_Report/",
    }


def build(rate):
    """Return page lines, and write status.json beside the site."""
    from zoneinfo import ZoneInfo
    rows = read_inbox()
    running = running_today(rows, rate)
    built = datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%dT%H:%M")
    STATUS.write_text(json.dumps(status_doc(rows, running, built), indent=1) + "\n")
    return [f"const RUNNING_TODAY = {json.dumps(running)};"]


if __name__ == "__main__":
    print(json.dumps(running_today(read_inbox(), 0.1892), indent=1))
