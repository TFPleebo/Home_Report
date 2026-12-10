#!/usr/bin/env python3
"""
ahead_data.py - data for the dashboard's "Ahead" tab.

Called from update_dashboard_data.py. Builds four things from home_climate_log.csv:

  NIGHT_HISTORY   one row per calendar day: outdoor low/high/dew point, crawlspace low,
                  basement mean, main-floor low, heat lamp / fan state. Feeds the
                  Weather Twin (find the past day most like tomorrow's forecast).
  SENSOR_RECENT   the last 7 days of indoor readings. Feeds the Morning Briefing and the
                  starting point of the Outage Drill.
  CRAWL_MODEL     a small regression for the crawlspace's daily low, refit on every run
                  on days when neither the fan nor the heat lamp ran.
  PREDICTIONS     predictions written down BEFORE the day happens (predictions/
                  predictions.csv), each graded against what actually happened once the
                  data arrives.

Predictions are only ever written by the GitHub Action (GITHUB_ACTIONS=true), so a local
rebuild on the Mac can never add or rewrite one. They live in predictions/, not data/,
because publish_dashboard.py replaces data/ wholesale from the Mac's copy.

Stdlib only.
"""

import csv
import json
import os
import statistics as st
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
CLIMATE = ROOT / "home_climate_log.csv"
PRED_DIR = ROOT / "predictions"
PRED_FILE = PRED_DIR / "predictions.csv"
PRED_FIELDS = ["target_date", "made_at", "fc_out_low", "fc_out_high", "fc_out_mean",
               "fc_hum_mean", "pred_crawl_low", "pred_kwh", "basement_used"]

LAT, LON = 40.32174, -80.6098          # same coordinates the page and fetch_weather.py use
CRAWL_FIT_FROM = "2026-10-15"          # crawl sensor in its winter spot; earlier days are summer
MIN_CRAWL_READINGS = 4                 # a day's crawl low needs at least this many readings


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def read_rows():
    """Hourly weather by day, and every indoor reading as a timestamped tuple."""
    wx = defaultdict(list)          # date -> [(hour, temp, dew, hum)]
    sensors = []                    # (dt, main, base, baseRH, crawl, crawlRH, lamp, fan)
    with open(CLIMATE, newline="") as f:
        for r in csv.DictReader(f):
            t = _f(r.get("WX_Temp_F"))
            if t is not None:
                wx[r["Date"]].append((int(r["Time"][:2]), t, _f(r.get("WX_DewPoint_F")),
                                      _f(r.get("WX_Humidity_pct"))))
            main = _f(r.get("MainFloor_Temp_F"))
            base = _f(r.get("BasementSteps_Temp_F"))
            crawl = _f(r.get("CrawlSpace_Temp_F"))
            if main is None and base is None and crawl is None:
                continue
            lamp = r.get("HeatLamp_On")
            fan = r.get("CrawlFan_On")
            sensors.append((datetime.strptime(r["Date"] + " " + r["Time"], "%Y-%m-%d %H:%M"),
                            main, base, _f(r.get("BasementSteps_Humidity_pct")),
                            crawl, _f(r.get("CrawlSpace_Humidity_pct")),
                            int(lamp) if lamp in ("0", "1") else None,
                            int(fan) if fan in ("0", "1") else None))
    sensors.sort(key=lambda s: s[0])
    return wx, sensors


def daily_history(wx, sensors):
    """Per calendar day: [date, outLow, outHigh, dewMean, crawlLow, baseMean, mainLow, lamp, fan]."""
    ind = defaultdict(lambda: {"c": [], "b": [], "m": [], "lamp": None, "fan": None})
    for dt, main, base, _, crawl, _, lamp, fan in sensors:
        d = ind[dt.date().isoformat()]
        if crawl is not None:
            d["c"].append(crawl)
        if base is not None:
            d["b"].append(base)
        if main is not None:
            d["m"].append(main)
        if lamp is not None:
            d["lamp"] = max(d["lamp"] or 0, lamp)
        if fan is not None:
            d["fan"] = max(d["fan"] or 0, fan)
    out = []
    for day in sorted(wx):
        hrs = wx[day]
        if len(hrs) < 20:
            continue
        temps = [h[1] for h in hrs]
        dews = [h[2] for h in hrs if h[2] is not None]
        d = ind.get(day)
        crawl_low = round(min(d["c"]), 1) if d and len(d["c"]) >= MIN_CRAWL_READINGS else None
        base_mean = round(st.mean(d["b"]), 1) if d and d["b"] else None
        main_low = round(min(d["m"]), 1) if d and len(d["m"]) >= MIN_CRAWL_READINGS else None
        out.append([day, round(min(temps), 1), round(max(temps), 1),
                    round(st.mean(dews), 1) if dews else None,
                    crawl_low, base_mean, main_low,
                    d["lamp"] if d else None, d["fan"] if d else None])
    return out


def _solve(X, y):
    n = len(X[0])
    A = [[sum(r[i] * r[j] for r in X) for j in range(n)] for i in range(n)]
    b = [sum(r[i] * yy for r, yy in zip(X, y)) for i in range(n)]
    M = [A[i] + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            return None
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                k = M[r][c] / M[c][c]
                for j in range(c, n + 1):
                    M[r][j] -= k * M[c][j]
    return [M[i][n] / M[i][i] for i in range(n)]


def prev_mean(wx, day, days=2):
    d0 = datetime.fromisoformat(day)
    vals = []
    for i in range(1, days + 1):
        vals += [h[1] for h in wx.get((d0 - timedelta(days=i)).date().isoformat(), [])]
    return st.mean(vals) if len(vals) >= 24 else None


def fit_crawl_model(wx, history):
    """crawlLow = a + b*outLow + c*(mean outdoor of the 2 previous days) + d*basementMean.

    The crawlspace responds slowly (time constant roughly a day), so the previous days'
    weather matters as much as tonight's low. Fit only on days with no fan and no lamp,
    so the formula describes the crawlspace left to itself - which makes a fan night's
    miss a direct read on what the fan did."""
    rows = []
    for day, lo, hi, dew, crawl_low, base_mean, main_low, lamp, fan in history:
        if day < CRAWL_FIT_FROM or crawl_low is None or base_mean is None:
            continue
        if lamp or fan:
            continue
        pm = prev_mean(wx, day)
        if pm is None:
            continue
        rows.append(([1.0, lo, pm, base_mean], crawl_low, day))
    if len(rows) < 12:
        return None
    X = [r[0] for r in rows]
    y = [r[1] for r in rows]
    beta = _solve(X, y)
    if beta is None:
        return None
    errs = []
    for j in range(len(rows)):              # leave-one-out: the honest error estimate
        bj = _solve(X[:j] + X[j + 1:], y[:j] + y[j + 1:])
        if bj:
            errs.append(abs(sum(a * b for a, b in zip(bj, X[j])) - y[j]))
    errs.sort()
    return {"coef": [round(b, 4) for b in beta], "n": len(rows),
            "fitFrom": rows[0][2], "fitTo": rows[-1][2],
            "looMedianF": round(st.median(errs), 2),
            "looP90F": round(errs[int(0.9 * (len(errs) - 1))], 2)}


def crawl_predict(model, out_low, prev2_mean, base_mean):
    a, b, c, d = model["coef"]
    return a + b * out_low + c * prev2_mean + d * base_mean


def kwh_predict(fit, temp_mean, hum_mean):
    """Mirror of electricDaily() in the dashboard, driven by the nightly refit."""
    if temp_mean >= fit["balance"]:
        k = fit["vertexKwh"] + fit["coolSlope"] * (temp_mean - fit["balance"])
        k += fit["humidityCoef"] * (hum_mean - fit["humidityBaseline"])
        return max(k, 0.0)
    return fit["vertexKwh"] + fit["heatSlope"] * (fit["balance"] - temp_mean)


def recent_sensors(sensors, days=7):
    if not sensors:
        return []
    cutoff = sensors[-1][0] - timedelta(days=days)
    out = []
    for dt, main, base, base_rh, crawl, crawl_rh, lamp, fan in sensors:
        if dt >= cutoff:
            out.append([dt.strftime("%Y-%m-%d %H:%M"), main, base, base_rh, crawl, crawl_rh, lamp, fan])
    return out


# ---------------- predictions ----------------

def read_predictions():
    if not PRED_FILE.exists():
        return []
    with open(PRED_FILE, newline="") as f:
        return list(csv.DictReader(f))


def _get_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def _snapshot_open_meteo():
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
           "&hourly=temperature_2m,dew_point_2m,precipitation"
           "&past_days=1&forecast_days=3&temperature_unit=fahrenheit&precipitation_unit=inch"
           "&timezone=America%%2FNew_York" % (LAT, LON))
    h = _get_json(url)["hourly"]
    return [[t, temp, dew, pr] for t, temp, dew, pr in
            zip(h["time"], h["temperature_2m"], h["dew_point_2m"], h["precipitation"]) if temp is not None]


def _snapshot_nws():
    """Backup source: National Weather Service hourly forecast + the nearby airport station's
    recent observations (for the past hours the crawlspace formula needs). No rain amounts."""
    hdr = {"User-Agent": "house-power-dashboard (personal project)", "Accept": "application/geo+json"}
    tz = ZoneInfo("America/New_York")
    c_to_f = lambda v: None if v is None else v * 9 / 5 + 32
    hours = {}
    obs = _get_json("https://api.weather.gov/stations/KHLG/observations?limit=200", hdr)
    for f in obs.get("features", []):
        p = f["properties"]
        t = c_to_f((p.get("temperature") or {}).get("value"))
        if t is None:
            continue
        dt = datetime.fromisoformat(p["timestamp"]).astimezone(tz)
        key = dt.strftime("%Y-%m-%dT%H:00")
        if key not in hours:                      # newest first; keep one per hour
            hours[key] = [key, round(t, 1), round(c_to_f((p.get("dewpoint") or {}).get("value")) or t, 1), 0.0]
    pts = _get_json("https://api.weather.gov/points/%.4f,%.4f" % (LAT, LON), hdr)
    fc = _get_json(pts["properties"]["forecastHourly"], hdr)
    for per in fc["properties"]["periods"]:
        dt = datetime.fromisoformat(per["startTime"]).astimezone(tz)
        key = dt.strftime("%Y-%m-%dT%H:00")
        t = per["temperature"] if per.get("temperatureUnit") == "F" else c_to_f(per["temperature"])
        dew = c_to_f((per.get("dewpoint") or {}).get("value"))
        hours[key] = [key, round(t, 1), None if dew is None else round(dew, 1), 0.0]
    return [hours[k] for k in sorted(hours)]


def fetch_snapshot():
    """Hourly forecast (with yesterday's hours) saved into the page, so the Ahead tab still
    works when the live fetch fails. Open-Meteo first, the National Weather Service as backup."""
    now = datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
    for name, fn in (("Open-Meteo", _snapshot_open_meteo), ("National Weather Service", _snapshot_nws)):
        try:
            hours = fn()
        except Exception as e:
            print("  ! forecast snapshot via %s failed: %s" % (name, e))
            continue
        if len(hours) >= 48:
            days = defaultdict(list)
            for t, temp, dew, pr in hours:
                days[t[:10]].append((temp, pr or 0.0))
            day_summary = {d: [round(min(x[0] for x in v), 1), round(max(x[0] for x in v), 1),
                               round(sum(x[1] for x in v), 2)] for d, v in days.items() if len(v) >= 20}
            return {"fetched": now.strftime("%Y-%m-%d %H:%M"), "source": name,
                    "hours": hours, "days": day_summary}
    return None


def log_prediction(model, fit, sensors, snap):
    """Write tomorrow's prediction once, the morning before. Never rewrites an existing one."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return "skipped (only the GitHub Action writes predictions)"
    if os.environ.get("QUICK_REBUILD") == "true":
        return "skipped (quick rebuild after a new reading; only the daily run locks in a call)"
    if not model or not fit:
        return "skipped (no model)"
    if not snap:
        return "skipped (no forecast)"
    now = datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)   # the runner clock is UTC
    target = (now + timedelta(days=1)).date().isoformat()
    existing = read_predictions()
    if any(p["target_date"] == target for p in existing):
        return "already logged for " + target
    by_day = defaultdict(list)
    for t, temp, dew, pr in snap["hours"]:
        by_day[t[:10]].append(temp)
    t_day = by_day.get(target, [])
    # the two days before the target = today and yesterday (past hours are observed-ish)
    prev_days = by_day.get(now.date().isoformat(), []) + by_day.get((now - timedelta(days=1)).date().isoformat(), [])
    if len(t_day) < 20 or len(prev_days) < 36:
        return "skipped (forecast incomplete)"
    out_low, out_high, out_mean = min(t_day), max(t_day), st.mean(t_day)
    hum_mean = fit["humidityBaseline"]        # only matters on the cooling side
    prev2 = st.mean(prev_days)
    bases = [s[2] for s in sensors if s[2] is not None and s[0] >= sensors[-1][0] - timedelta(days=2)]
    if not bases:
        return "skipped (no recent basement reading)"
    base = st.mean(bases)
    row = {"target_date": target, "made_at": now.strftime("%Y-%m-%d %H:%M"),
           "fc_out_low": round(out_low, 1), "fc_out_high": round(out_high, 1),
           "fc_out_mean": round(out_mean, 1), "fc_hum_mean": round(hum_mean, 1),
           "pred_crawl_low": round(crawl_predict(model, out_low, prev2, base), 1),
           "pred_kwh": round(kwh_predict(fit, out_mean, hum_mean), 1),
           "basement_used": round(base, 1)}
    PRED_DIR.mkdir(exist_ok=True)
    new = not PRED_FILE.exists()
    with open(PRED_FILE, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PRED_FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    return "logged prediction for %s (forecast: %s)" % (target, snap["source"])


def sensor_day_summary(sensors):
    """Crawl low, fan and lamp per calendar day straight from the readings, so a call can be
    graded on the crawlspace before that day's outdoor weather reaches the weather log."""
    out = defaultdict(lambda: {"c": [], "fan": None, "lamp": None})
    for dt, main, base, _, crawl, _, lamp, fan in sensors:
        d = out[dt.date().isoformat()]
        if crawl is not None:
            d["c"].append(crawl)
        if fan is not None:
            d["fan"] = max(d["fan"] or 0, fan)
        if lamp is not None:
            d["lamp"] = max(d["lamp"] or 0, lamp)
    return {k: (round(min(v["c"]), 1) if len(v["c"]) >= MIN_CRAWL_READINGS else None, v["fan"], v["lamp"])
            for k, v in out.items()}


def graded_predictions(history, daily_records, sensors=()):
    """Each prediction with its actuals filled in where the data has arrived."""
    by_day = {h[0]: h for h in history}
    sens = sensor_day_summary(sensors)
    kwh_by_day = {r[0]: r[3] for r in daily_records}
    out = []
    for p in read_predictions():
        d = p["target_date"]
        h = by_day.get(d)
        out.append({
            "date": d, "madeAt": p["made_at"],
            "fcLow": _f(p["fc_out_low"]), "fcHigh": _f(p["fc_out_high"]),
            "predCrawl": _f(p["pred_crawl_low"]), "predKwh": _f(p["pred_kwh"]),
            "actLow": h[1] if h else None, "actHigh": h[2] if h else None,
            "actCrawl": h[4] if h else (sens.get(d, (None,))[0]),
            "fan": h[8] if h else (sens.get(d, (None, None))[1]),
            "lamp": h[7] if h else (sens.get(d, (None, None, None))[2]),
            "actKwh": kwh_by_day.get(d),
        })
    return out


LAST_SNAPSHOT = None
LAST_MODEL = None


def build(daily_records, model_fit):
    """Return the JS constant lines for the Ahead tab, plus a status message."""
    wx, sensors = read_rows()
    history = daily_history(wx, sensors)
    model = fit_crawl_model(wx, history)
    snap = fetch_snapshot()
    global LAST_SNAPSHOT, LAST_MODEL
    LAST_SNAPSHOT, LAST_MODEL = snap, model     # live_data.py reuses both for the widget's status.json
    status = log_prediction(model, model_fit, sensors, snap)
    preds = graded_predictions(history, daily_records, sensors)
    js = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    lines = [
        "",
        "// ---- Ahead tab (built by ahead_data.py) ----",
        "// Per calendar day: [date, outLowF, outHighF, dewMeanF, crawlLowF, basementMeanF, mainLowF, lampRan, fanRan]",
        f"const NIGHT_HISTORY = {js(history)};",
        "// Last 7 days of indoor readings: [time, main, basement, basementRH, crawl, crawlRH, lamp, fan]",
        f"const SENSOR_RECENT = {js(recent_sensors(sensors))};",
        "// Crawlspace daily-low formula, refit nightly on no-fan, no-lamp days (leave-one-out error).",
        f"const CRAWL_MODEL = {js(model)};",
        "// Predictions written the morning before by the GitHub Action, graded against actuals.",
        f"const PREDICTIONS = {js(preds)};",
        "// Forecast saved at build time - the Ahead tab falls back to it if the live fetch fails.",
        f"const FORECAST_SNAPSHOT = {js(snap)};",
    ]
    return lines, status
