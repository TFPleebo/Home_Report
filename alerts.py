"""Left-on / wrong-state alerts, run after every dashboard rebuild (daily-weather.yml).

Reads status.json (written by live_data.py moments before) and sends an ntfy notification
when a plug-switched device looks like it's in the wrong state:

  Heat lamp  - still on after 10 AM, or on 6+ hours while it's above 35°F outside
  Cables     - front or rear heat cable on while it's above 40°F outside
  Fan        - OFF while tonight's low is under 40°F (its own 1 PM rule says it should be on)

Each alert is sent once per stretch (keyed on the device's on-since time, or the night for
the fan) and remembered in alerts/sent.json, which the workflow commits. Checks run only on
fresh data (a reading from the last 3 hours), so a stalled Shortcut can't trigger them.
The ntfy topic comes from the NTFY_TOPIC secret; without it nothing is sent.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
STATUS = ROOT / "status.json"
SENT = ROOT / "alerts" / "sent.json"
PAGE = "https://tfpleebo.github.io/Home_Report/"


def topic():
    t = os.environ.get("NTFY_TOPIC", "")
    t = re.sub(r"[\s`\"']", "", t)
    return re.sub(r"^https?://ntfy\.sh/", "", t)


def fmt_clock(dt):
    return dt.strftime("%-I:%M %p").replace(":00 ", " ")


def check(s, now):
    """Return [(key, title, message)] for devices in the wrong state."""
    out = []
    as_of = datetime.strptime(s["asOf"], "%Y-%m-%dT%H:%M")
    if now - as_of > timedelta(hours=3):
        return out
    outdoor = s.get("outdoor")
    dev = {d["name"]: d for d in s.get("devices", [])}

    lamp = dev.get("Heat lamp")
    if lamp and lamp.get("on") == 1:
        since = datetime.strptime(lamp["onSince"], "%Y-%m-%d %H:%M") if lamp.get("onSince") else as_of
        hours = (now - since).total_seconds() / 3600
        if now.hour >= 10 and since.date() <= now.date():
            out.append((f"lamp-after10-{since:%Y%m%d%H%M}-{now:%Y%m%d}", "Heat lamp still on",
                        f"On since {fmt_clock(since)} and it's past 10 AM. Outside is {outdoor:.0f}°F."
                        if outdoor is not None else f"On since {fmt_clock(since)} and it's past 10 AM."))
        elif hours >= 6 and outdoor is not None and outdoor > 35:
            out.append((f"lamp-long-{since:%Y%m%d%H%M}", "Heat lamp on 6+ hours",
                        f"On since {fmt_clock(since)} ({hours:.0f} h) while it's {outdoor:.0f}°F outside."))

    for name in ("Front cable", "Rear cable"):
        c = dev.get(name)
        if c and c.get("on") == 1 and outdoor is not None and outdoor > 40:
            since = c.get("onSince") or s["asOf"].replace("T", " ")
            out.append((f"{name.split()[0].lower()}-cable-warm-{since.replace(' ', '').replace(':', '').replace('-', '')}",
                        f"{name} on in mild weather",
                        f"It's {outdoor:.0f}°F outside and the {name.lower()} is still on (since {fmt_clock(datetime.strptime(since, '%Y-%m-%d %H:%M'))})."))

    fan = dev.get("Crawlspace fan")
    low = (s.get("tonight") or {}).get("low")
    if fan and fan.get("on") == 0 and low is not None and low < 40:
        night = (s["tonight"].get("at") or s["asOf"])[:10]
        out.append((f"fan-off-cold-{night}", "Crawlspace fan is off",
                    f"Tonight's low is {low:.0f}°F, and the fan is off. Its 1 PM rule turns it on below 40°F."))
    return out


def send(t, title, msg):
    req = urllib.request.Request(f"https://ntfy.sh/{t}", data=msg.encode("utf-8"), method="POST", headers={
        "Title": title.encode("utf-8").decode("latin-1", "ignore"),
        "Tags": "electric_plug",
        "Priority": "high",
        "Click": PAGE,
        "Actions": f"view, Open dashboard, {PAGE}",
    })
    urllib.request.urlopen(req, timeout=15).read()


def main():
    if not STATUS.exists():
        return
    s = json.loads(STATUS.read_text())
    now = datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
    sent = json.loads(SENT.read_text()) if SENT.exists() else {}
    cutoff = (now - timedelta(days=4)).isoformat()
    sent = {k: v for k, v in sent.items() if v >= cutoff}
    # once the fan is back on, forget tonight's fan-off alert so a later switch-off alerts again
    fan = next((d for d in s.get("devices", []) if d["name"] == "Crawlspace fan"), None)
    if fan and fan.get("on") == 1:
        sent = {k: v for k, v in sent.items() if not k.startswith("fan-off-cold-")}
    t = topic()
    for key, title, msg in check(s, now):
        if key in sent:
            continue
        print("ALERT", key, "-", title)
        if not t:
            print("  NTFY_TOPIC not set - not sent")
            continue
        try:
            send(t, title, msg)
            sent[key] = now.isoformat(timespec="minutes")
        except Exception as e:      # never fail the rebuild over a notification
            print("  send failed:", e)
    SENT.parent.mkdir(exist_ok=True)
    SENT.write_text(json.dumps(sent, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
    sys.exit(0)
