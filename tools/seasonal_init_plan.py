#!/usr/bin/env python3
"""Point the seasonal pulls at the init the release calendar says they are on.

THE OWNER'S WORD (27 November 2026): "we really need to start working on
getting ready to receive the December seasonals whenever the first seasonal
comes in to December 10th... we can enact schedules for whenever is the
nominal dissemination time of seasonal guidance".

THE PROBLEM THIS SOLVES.  The daily pulls are pointed at an init by two
files that were written by hand for the November rollover:

    data/daily_centres.json          the 10 hPa wind pulls
    data/snow_daily_centres.json     the snowfall pulls

They carried "year": 2026, "month": 11.  Without them being moved, a
December release would be fetched for November - the archive would refuse
the request, or the panels would be drawn from the old init and the cards
would claim the new one.

THE RULE IS NOT WRITTEN DOWN HERE.  init_info holds the release calendar
- the ECMWF publishes on the 6th of the month at 12:00 UTC and every
other centre on the 10th at 12:00 UTC - so a centre is on this month's
init from its release MOMENT and on last month's before it.  This script
asks that module, so the December rollover is a one-step move and
nothing has to be edited by hand.

    python3 tools/seasonal_init_plan.py            # show the plan
    python3 tools/seasonal_init_plan.py --apply    # write the two files
    python3 tools/seasonal_init_plan.py --due      # what the watcher wants

`--due` prints the centres whose release moment has PASSED and whose
new init is NOT on disk yet - the ones the watcher has to go and get.
It prints one tag per line, so the shell can read it straight into the
fetch.  A centre whose release moment has not passed is not printed at
all: it is not late, it simply has not been released, and asking the
archive for it only wastes a queue slot.
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import init_info                                          # noqa: E402

DATA = os.path.join(ROOT, "data")
# the 10 hPa wind pulls: the ECMWF is deliberately absent - the SPV
# charts are drawn from the other centres' daily series
DAILY = ["cmcc-sps4", "dwd-gcfs2", "eccc-canesm5", "eccc-gem5",
         "ukmo-gloseas6", "meteo-france-s9", "jma-jra3", "bom-access-s2"]
# the snowfall pulls: the ECMWF is in this one, and the JMA and the BOM
# are not (their snowfall is not drawn)
SNOW = ["ecmwf-seas5", "cmcc-sps4", "dwd-gcfs2", "eccc-canesm5",
        "eccc-gem5", "ukmo-gloseas6", "meteo-france-s9"]
# how many days each pull asks for: a year, trimmed later by each model's
# own end of run
N_DAYS = 365


def centre_of(tag):
    """The CDS centre a tag belongs to, as the pull files want it."""
    return {"meteo-france-s9": "meteo_france"}.get(
        tag, init_info.centre_of(tag))


def system_of(tag):
    """The CDS system number of a tag."""
    return int(init_info.CENTRES[tag][1])


def entry(tag):
    init = init_info.newest_init(tag)
    y, m = init.split("-")
    return {"tag": tag, "centre": centre_of(tag), "system": system_of(tag),
            "year": int(y), "month": int(m), "n_days": N_DAYS}


def read_json(path):
    if not os.path.exists(path):
        return []
    try:
        with open(path) as fh:
            return json.load(fh)
    except Exception:                                    # noqa: BLE001
        return []


# THE MONTHLY PRODUCTS A CENTRE'S FETCH WRITES.  The DAILY series is not
# in this list: it is pulled separately, and a centre whose monthly data
# is on the newest init while its daily series is still on the old one is
# a different problem - a stale daily series - and it has its own list.
MONTHLY = ("snowfall", "u10", "sst")


def on_disk_init(tag):
    """The init the centre's MONTHLY data on disk is on.

    THE DATA IS THE AUTHORITY, NOT THE STATE FILE.  The state file says
    what was FETCHED and it is committed to git, so it survives a sandbox
    rebuild that took the data with it.  A watcher that read the state
    file would believe the December init was already on disk, find
    nothing due, and never fetch it again - and the site would stay on
    November for ever.

    -> the init string, or None when there is nothing on disk or the
       files that are there are on more than one init.
    """
    try:
        import audit_inits
    except Exception:                                    # noqa: BLE001
        return None
    try:
        prods = audit_inits.products(tag)
    except Exception:                                    # noqa: BLE001
        return None
    vals = set(prods.get(k) for k in MONTHLY if prods.get(k))
    if len(vals) != 1:
        return None
    return vals.pop()


def daily_init(tag):
    """The init the centre's DAILY series on disk is on.

    The ECMWF's daily 12Z series is the SEAS5 subdaily product, which
    sits beside the other SEAS5 files and is named for its init
    (data/seas5_202611_daily.npz).  Every other centre's daily series is
    the 10 hPa chunk series in its own folder.

    -> the init string, or None when there is no daily series on disk.
    """
    try:
        import audit_inits
    except Exception:                                    # noqa: BLE001
        return None
    if tag == "ecmwf-seas5":
        best = None
        try:
            for fn in os.listdir(DATA):
                if fn.startswith("seas5_") and fn.endswith("_daily.npz"):
                    t = fn[len("seas5_"):-len("_daily.npz")]
                    if len(t) == 6 and (best is None or t > best):
                        best = t
        except OSError:
            return None
        if not best:
            return None
        return "%s-%s" % (best[:4], best[4:6])
    p = os.path.join(DATA, "models", tag, "u10_daily.npz")
    if not os.path.exists(p):
        return None
    return audit_inits.npz_init(p)


def snapshot_inits():
    """The inits as they were BEFORE the fetch (data/init_snapshot.json)."""
    d = read_json(os.path.join(DATA, "init_snapshot.json"))
    return d if isinstance(d, dict) else {}


def write_json(path, rows):
    with open(path, "w") as fh:
        json.dump(rows, fh, indent=1)
    print("   %s: %d centre(s)" % (os.path.relpath(path, ROOT), len(rows)))


def move_init(path, tags):
    """Move each centre's init IN THE FILE, keeping the file's own shape.

    A REBUILT PULL FILE IS A DIFFERENT FILE.  The membership of the two
    centre files is hand-kept - the JMA and the BOM are in the wind
    pulls and not in the snowfall pulls, and that is a decision, not an
    accident - and their layout is different from each other's.  The
    only thing that changes month to month is the init.  So the year
    and the month are edited WHERE THEY ARE and nothing else is
    touched; a centre that is not in the file is not added to it.
    """
    if not os.path.exists(path):
        write_json(path, [entry(t) for t in tags])
        return True
    with open(path) as fh:
        text = fh.read()
    changed = False
    for tag in tags:
        init = init_info.newest_init(tag)
        y, m = init.split("-")
        pat = re.compile(
            r'("tag"\s*:\s*"%s"[^}]*?"year"\s*:\s*)(\d+)(\s*,\s*"month"\s*:\s*)(\d+)'
            % re.escape(tag))
        text, n = pat.subn(
            lambda mo: "%s%s%s%s" % (mo.group(1), y, mo.group(3), m),
            text, count=1)
        if n:
            changed = True
    if changed:
        with open(path, "w") as fh:
            fh.write(text)
    print("   %s: %d centre(s)%s"
          % (os.path.relpath(path, ROOT), len(tags),
             "" if changed else " (already on the right init)"))
    return changed


def due_tags():
    """The centres that are DUE and whose new init is not on the disk yet.

    "Due" means the centre's own release moment has passed - the
    ECMWF's on the 6th at 12:00 UTC, the others' on the 10th at
    12:00 UTC.  Before that moment the centre is not late; it has not
    been released, and the archive refuses the date.

    THE SECOND TEST IS THE DATA, and it is the plan's own words: a
    centre is due when it is "released, and not on the disk yet".  The
    state file says what was fetched and it travels in git; the data
    stays in the working tree and does not.  Reading the state file
    instead would let a committed "December" stop the watcher from
    fetching the December data after a rebuild took it away.
    """
    out = []
    for tag in init_info.CENTRES:
        if not init_info.due(tag):
            continue
        if on_disk_init(tag) == init_info.newest_init(tag):
            continue
        out.append(tag)
    return out


def daily_due_tags():
    """The centres whose DAILY series is on an older init than their
    monthly data.

    THIS IS THE HALF-OLD PRODUCT.  The monthly fields and the daily
    series are one forecast, and a centre whose monthly data is on the
    December init while its daily series is still on November produces
    a chart drawn from two different months - the SPV panel is drawn
    with the MODEL's init on the time axis and the DAILY series for the
    data, so the chart would carry the new run's dates over the old
    run's values, and only a line in the log would say so.

    Only a series that is genuinely OLDER counts.  A centre whose daily
    series is missing (the 10 hPa chunk series is a working-tree file
    and is not in git) is not "stale", it is simply not here yet, and
    it is pulled by the centre's own daily job.
    """
    out = []
    for tag in init_info.CENTRES:
        mon = on_disk_init(tag)
        day = daily_init(tag)
        if not mon or not day:
            continue
        if day < mon:
            out.append(tag)
    return out


def moved_tags():
    """The centres whose init has actually MOVED - the fetch got it.

    THE COMPARISON IS AGAINST THE SNAPSHOT TAKEN BEFORE THE FETCH.  The
    obvious comparison - the recorded init against the newest one - is
    empty the moment the fetch succeeds, because the fetch is what
    records it.  So the watcher used to pull the daily series of NO
    centre at all, and a centre that moved kept its old daily series
    while its monthly fields were new.

    The snapshot is the file the wipe uses for the same reason: it is
    the only record of what the inits were BEFORE.
    """
    snap = snapshot_inits()
    if not snap:
        # no snapshot to compare against: fall back to the recorded init
        return [t for t in init_info.CENTRES
                if init_info.recorded_init(t) != init_info.newest_init(t)]
    st = init_info.state()
    return [t for t in init_info.CENTRES
            if snap.get(t) and st.get(t, {}).get("init")
            and snap[t] != st[t]["init"]]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true",
                    help="write the two centre files")
    ap.add_argument("--due", action="store_true",
                    help="print the centres that are due and unmoved")
    ap.add_argument("--moved", action="store_true",
                    help="print the centres whose init has moved")
    ap.add_argument("--daily-due", action="store_true",
                    help="print the centres whose daily series is older "
                         "than their monthly data")
    args = ap.parse_args()

    if args.due:
        for tag in due_tags():
            print(tag)
        return 0

    if args.moved:
        for tag in moved_tags():
            print(tag)
        return 0

    if args.daily_due:
        for tag in daily_due_tags():
            print(tag)
        return 0

    print("== the seasonal release calendar")
    moved, waiting = [], []
    for tag in init_info.CENTRES:
        newest = init_info.newest_init(tag)
        have = init_info.recorded_init(tag)
        when = init_info.release_when(tag)
        on_disk = on_disk_init(tag)
        if newest != have:
            moved.append((tag, have, newest))
            print("   %-18s %s -> %s   (released %s at %02d UTC)"
                  % (tag, have, newest, when.strftime("%d %B"),
                     init_info.RELEASE_HOUR_UTC))
        else:
            waiting.append(tag)
            print("   %-18s %s            (already on it, released %s)"
                  % (tag, have, when.strftime("%d %B")))
        if on_disk and on_disk != have:
            # the state file says one thing and the data on disk says
            # another - the record is the published one, the data is the
            # working one, and the watcher needs the second
            print("   %-18s the data on disk is on %s" % ("", on_disk))
    if not moved:
        print("   every centre is already on the init the calendar says")
    else:
        print("   %d centre(s) have moved" % len(moved))

    due = due_tags()
    print("== due now (released, and not on the disk yet): %s"
          % (", ".join(due) if due else "none"))
    stale = daily_due_tags()
    print("== the daily series that is older than the monthly data: %s"
          % (", ".join(stale) if stale else "none"))

    daily = [entry(t) for t in DAILY]
    snow = [entry(t) for t in SNOW]
    if not args.apply:
        print("== the plan (nothing written)")
        for tag, rows in (("data/daily_centres.json", daily),
                          ("data/snow_daily_centres.json", snow)):
            print("   %s:" % tag)
            for r in rows:
                print("      %-18s %s %04d-%02d"
                      % (r["tag"], r["centre"], r["year"], r["month"]))
        return 0

    print("== writing the centre files")
    move_init(os.path.join(DATA, "daily_centres.json"), DAILY)
    move_init(os.path.join(DATA, "snow_daily_centres.json"), SNOW)
    return 0


if __name__ == "__main__":
    sys.exit(main())
