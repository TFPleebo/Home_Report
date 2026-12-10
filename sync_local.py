#!/usr/bin/env python3
"""Sync data files between the iCloud folder and this repo clone, in the right direction.

Direction matters:
  weather_log.csv                         repo -> local   (GitHub Action is authoritative)
  sensor inbox + settings changelog       MERGED into repo (written on both sides)
  everything else                         local -> repo   (uploads / Claude write there)

Prints a LOUD warning if a local->repo file would LOSE rows, and refuses to shrink it.
"""
import sys, os, shutil, time

SRC = sys.argv[1] if len(sys.argv) > 1 else None
if not SRC: sys.exit("usage: sync_local.py <path-to-iCloud-House-Power>")
L, R = os.path.join(SRC, "data"), "data"

FROM_REPO = ["weather_log.csv"]
TO_REPO   = ["home_sensors_inbox.csv", "settings_changelog.csv", "appliance_inventory.csv",
             "aep_interval_log.csv", "gas_monthly_billing_history.csv"]

def rows(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f: return sum(1 for _ in f)
    except Exception: return -1

problems = []
locked = []

def safe_copy(a, b, n):
    """iCloud intermittently refuses writes/reads with EDEADLK ('Resource deadlock
    avoided'). Retry a few times; if it is still locked, record it and CARRY ON -
    one locked file must never abort the whole sync (it used to, silently starving
    the sensor inbox for four days in Nov 2026)."""
    for i in range(5):
        try:
            shutil.copy(a, b); return True
        except OSError as e:
            last = e; time.sleep(3)
    locked.append("%s: %s" % (n, last)); return False

for n in FROM_REPO:
    a, b = os.path.join(R, n), os.path.join(L, n)
    if rows(a) > 0:
        if safe_copy(a, b, n): print("  repo -> local  %-32s %d rows" % (n, rows(b)))


import re as _re
def iso_fix_inbox(path):
    """The sensor inbox has twice (12-02, 12-04 2026) come back with older rows'
    dates as M/D/YY and times without leading zeros - an iCloud/stale-copy
    rewrite, not the Shortcut's own format. Normalise the REPO copy in place and
    report how many rows were repaired. Never touches the local iCloud file."""
    out, fixed = [], 0
    for i, ln in enumerate(open(path).read().split("\n")):
        if i == 0 or not ln.strip():
            if ln.strip() and not ln.strip(",").strip() == "": out.append(ln)
            continue
        if not ln.strip(","): continue
        f = ln.split(",")
        m = _re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", f[0])
        if m:
            mo, dd, yy = m.groups(); yy = int(yy); yy += 2000 if yy < 100 else 0
            f[0] = "%04d-%02d-%02d" % (yy, int(mo), int(dd)); fixed += 1
        m = _re.fullmatch(r"(\d{1,2}):(\d{2})", f[1])
        if m: f[1] = "%02d:%s" % (int(m.group(1)), m.group(2))
        out.append(",".join(f))
    if fixed:
        open(path, "w").write("\n".join(out) + "\n")
        print("  ! %s: %d rows had M/D/YY dates (stale iCloud rewrite) - normalised in repo copy" % (os.path.basename(path), fixed))

# These two files are written on BOTH sides (the phone now sends sensor rows straight to
# GitHub; Claude adds changelog entries in the repo), so they are MERGED, never copied:
# every line from either side is kept, exact duplicates dropped. The iCloud copy is left
# untouched - the Shortcut owns it.
MERGE = ["home_sensors_inbox.csv", "settings_changelog.csv"]

def merge_into_repo(a, b, n):
    for i in range(5):
        try:
            loc = [l.rstrip("\r\n") for l in open(a, encoding="utf-8", errors="replace")]
            break
        except OSError as e:
            last = e; time.sleep(3)
    else:
        locked.append("%s: %s" % (n, last)); return
    rep = [l.rstrip("\r\n") for l in open(b, encoding="utf-8")] if os.path.exists(b) else []
    if not loc: return
    header = rep[0] if rep else loc[0]
    have = set(rep)
    new = [l for l in loc[1:] if l.strip() and l not in have]
    body = [l for l in rep[1:] if l.strip()] + new
    if n == "home_sensors_inbox.csv":      # keep the inbox in time order
        body.sort(key=lambda l: tuple(l.split(",")[:2]))
    if new:
        open(b, "w", encoding="utf-8").write("\n".join([header] + body) + "\n")
    print("  merged         %-32s +%d from local, %d rows" % (n, len(new), len(body) + 1))
    if n == "home_sensors_inbox.csv":
        iso_fix_inbox(b)

for n in MERGE:
    a, b = os.path.join(L, n), os.path.join(R, n)
    if rows(a) < 0:
        print("  SKIP (unreadable locally)        %-20s" % n); continue
    merge_into_repo(a, b, n)

for n in [x for x in TO_REPO if x not in MERGE]:
    a, b = os.path.join(L, n), os.path.join(R, n)
    ra, rb = rows(a), rows(b)
    if ra < 0:
        print("  SKIP (unreadable locally)        %-20s" % n); continue
    if ra < rb:
        problems.append("%s: local has %d rows but repo has %d - NOT copying, repo would lose %d"
                        % (n, ra, rb, rb - ra))
        continue
    gained = ra - rb
    if safe_copy(a, b, n):
        print("  local -> repo  %-32s %d rows%s" % (n, ra, "  (+%d new)" % gained if gained else ""))
        if n == "home_sensors_inbox.csv":
            iso_fix_inbox(b)

if locked:
    print("\n*** iCloud LOCKED these files - skipped this run, retry later: ***")
    for p in locked: print("   ", p)
if problems:
    print("\n*** WARNING - files NOT synced because the copy would shrink: ***")
    for p in problems: print("   ", p)
if problems or locked:
    sys.exit(1)
