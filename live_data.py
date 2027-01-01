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
    ("FrontCable_On", "Front cable",   148, "metered 2027-01-01: 148.1 W just after switch-on"),
    ("RearCable_On",  "Rear cable",    478, "metered 2027-01-01: 478.3 W after about an hour on"),
    ("CrawlFan_On",   "Crawlspace fan", 4.6, "measured on quiet setting"),
    ("BedHeater_On",  "Bedroom heater", 590,  "metered 12-10: ~590 W on heat setting I of III (oil-filled radiator); II likely ~900 W, III ~1500 W - meter II someday"),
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
            "costToday": round(total, 2), "rate": rate}


def _hist(rows, last_dt, hours=24):
    """Indoor readings from the last `hours`: [time, crawl, basement, main, fridge, bedroom]."""
    cut = last_dt - timedelta(hours=hours)
    return [[dt.strftime("%Y-%m-%dT%H:%M"), _num(r.get("Crawlspace_Temp_F")), _num(r.get("Basement_Temp_F")),
             _num(r.get("Main_Temp_F")), _num(r.get("Fridge_Temp_F")), _num(r.get("BedroomAqara_Temp_F"))]
            for dt, r in rows if dt >= cut]


def _outdoor(snap, now):
    """Outdoor hours from the forecast snapshot: last 24 h and next 18 h, the current
    temperature, and tonight's low (now until 10 AM tomorrow)."""
    if not snap or not snap.get("hours"):
        return None, [], None
    hours = []
    for t, temp, *_ in snap["hours"]:
        try:
            hours.append((datetime.strptime(t, "%Y-%m-%dT%H:%M"), temp))
        except (TypeError, ValueError):
            continue
    near = [x for x in hours if now - timedelta(hours=24) <= x[0] <= now + timedelta(hours=18)]
    past = [x for x in hours if x[0] <= now]
    current = past[-1][1] if past and now - past[-1][0] <= timedelta(hours=2) else None
    end = (now + timedelta(days=1)).replace(hour=10, minute=0) if now.hour >= 10 else now.replace(hour=10, minute=0)
    ahead = [x for x in hours if now <= x[0] <= end]
    low = min(ahead, key=lambda x: x[1]) if ahead else None
    return (current, [[t.strftime("%Y-%m-%dT%H:%M"), v] for t, v in near],
            {"low": round(low[1], 1), "at": low[0].strftime("%Y-%m-%dT%H:%M")} if low else None)


def _predicted_crawl_low(now):
    """Tonight's crawlspace low as locked in by the daily run (predictions/predictions.csv)."""
    path = ROOT / "predictions" / "predictions.csv"
    if not path.exists():
        return None
    target = (now + timedelta(days=1)).date().isoformat() if now.hour >= 10 else now.date().isoformat()
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r.get("target_date") == target:
                return {"crawlLow": _num(r.get("pred_crawl_low")), "outLow": _num(r.get("fc_out_low")),
                        "for": target}
    return None


def _formula_crawl_low(model, snap, rows, target):
    """Same formula as the page's Ahead tab: a + b*day low + c*mean(prior 2 days) + d*basement mean (48 h)."""
    if not model or not model.get("coef") or not snap:
        return None
    d0 = datetime.strptime(target, "%Y-%m-%d")
    hrs = []
    for t, temp, *_ in snap["hours"]:
        try:
            hrs.append((datetime.strptime(t, "%Y-%m-%dT%H:%M"), temp))
        except (TypeError, ValueError):
            pass
    day = [v for t, v in hrs if d0 <= t < d0 + timedelta(days=1) and v is not None]
    prev = [v for t, v in hrs if d0 - timedelta(days=2) <= t < d0 and v is not None]
    last = rows[-1][0]
    bases = [b for b in (_num(r.get("Basement_Temp_F")) for t, r in rows if last - t < timedelta(hours=48)) if b is not None]
    if len(day) < 20 or len(prev) < 36 or not bases:
        return None
    a, b, c, d = model["coef"]
    return round(a + b * min(day) + c * sum(prev) / len(prev) + d * sum(bases) / len(bases), 1)


def status_doc(rows, running, built_at, snap=None, model=None):
    if not rows:
        return {"ok": False, "message": "no readings"}
    dt, r = rows[-1]
    crawl, fridge = _num(r.get("Crawlspace_Temp_F")), _num(r.get("Fridge_Temp_F"))
    # The fridge normally swings ~35-40°F, so "too warm" needs two readings over 40°F in a row,
    # the earlier one at least 30 minutes before (quick manual re-runs don't count twice).
    earlier = next((_num(x.get("Fridge_Temp_F")) for t, x in reversed(rows) if dt - t >= timedelta(minutes=30)), None)
    fridge_warm = fridge is not None and fridge > 40 and earlier is not None and earlier > 40
    level, msg = "ok", "All good"
    if crawl is not None and crawl < 40:
        level, msg = "alert", "Crawlspace below 40°F"
    elif fridge_warm:
        level, msg = "alert", "Fridge above 40°F twice"
    elif crawl is not None and crawl < 45:
        level, msg = "watch", "Crawlspace under 45°F"
    now = datetime.strptime(built_at, "%Y-%m-%dT%H:%M")
    outdoor, out_hours, tonight = _outdoor(snap, now)
    pred = _predicted_crawl_low(now)
    if tonight is not None:
        target = tonight["at"][:10]
        if pred and pred.get("crawlLow") is not None:
            tonight["crawlLow"], tonight["crawlSource"] = pred["crawlLow"], "locked-in call"
        else:
            v = _formula_crawl_low(model, snap, rows, target)
            if v is not None:
                tonight["crawlLow"], tonight["crawlSource"] = v, "formula"
    return {
        "asOf": dt.strftime("%Y-%m-%dT%H:%M"),      # local time (America/New_York)
        "builtAt": built_at,
        "level": level, "message": msg,
        "crawl": crawl, "crawlRH": _num(r.get("Crawlspace_Humidity_pct")),
        "basement": _num(r.get("Basement_Temp_F")), "basementRH": _num(r.get("Basement_Humidity_pct")),
        "main": _num(r.get("Main_Temp_F")), "mainRH": _num(r.get("Main_Humidity_pct")),
        "bedroom": _num(r.get("BedroomAqara_Temp_F")),
        "fridge": fridge,
        "fridgeWarm": fridge_warm,                   # over 40°F on two readings in a row
        "outdoor": outdoor,                          # from the forecast at build time; the widget fetches live
        "running": [d["name"] for d in running["devices"] if d["on"] == 1],
        "devices": running["devices"],
        "costToday": running["costToday"],
        "rate": running["rate"],                     # $/kWh, so the widget can keep counting devices that are on
        "tonight": tonight,                          # {low, at, crawlLow?}
        "hist": _hist(rows, dt),                     # [time, crawl, basement, main, fridge, bedroom]
        "outHours": out_hours,                       # [time, outdoor °F], 24 h back to 18 h ahead
        "page": "https://tfpleebo.github.io/Home_Report/",
        # where the rooms are in the house picture; a new id makes the widget fetch the new pictures
        "look": json.loads((ROOT / "widget" / "house_look.json").read_text()),
    }


def build(rate):
    """Return page lines, and write status.json beside the site."""
    from zoneinfo import ZoneInfo
    rows = read_inbox()
    running = running_today(rows, rate)
    built = datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%dT%H:%M")
    try:
        import ahead_data
        snap, model = ahead_data.LAST_SNAPSHOT, ahead_data.LAST_MODEL
    except Exception:
        snap = model = None
    STATUS.write_text(json.dumps(status_doc(rows, running, built, snap, model), separators=(",", ":")) + "\n")
    return [f"const RUNNING_TODAY = {json.dumps(running)};"]


if __name__ == "__main__":
    print(json.dumps(running_today(read_inbox(), 0.1892), indent=1))
