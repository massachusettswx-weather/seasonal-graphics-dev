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
    """The centres that are DUE and have not moved yet.

    "Due" means the centre's own release moment has passed - the
    ECMWF's on the 6th at 12:00 UTC, the others' on the 10th at
    12:00 UTC.  Before that moment the centre is not late; it has not
    been released, and the archive refuses the date.
    """
    out = []
    for tag in init_info.CENTRES:
        if not init_info.due(tag):
            continue
        if init_info.recorded_init(tag) == init_info.newest_init(tag):
            continue
        out.append(tag)
    return out


def moved_tags():
    """The centres whose init has actually MOVED (the fetch got it)."""
    return [t for t in init_info.CENTRES
            if init_info.recorded_init(t) != init_info.newest_init(t)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true",
                    help="write the two centre files")
    ap.add_argument("--due", action="store_true",
                    help="print the centres that are due and unmoved")
    ap.add_argument("--moved", action="store_true",
                    help="print the centres whose init has moved")
    args = ap.parse_args()

    if args.due:
        for tag in due_tags():
            print(tag)
        return 0

    if args.moved:
        for tag in moved_tags():
            print(tag)
        return 0

    print("== the seasonal release calendar")
    moved, waiting = [], []
    for tag in init_info.CENTRES:
        newest = init_info.newest_init(tag)
        have = init_info.recorded_init(tag)
        when = init_info.release_when(tag)
        if newest != have:
            moved.append((tag, have, newest))
            print("   %-18s %s -> %s   (released %s at %02d UTC)"
                  % (tag, have, newest, when.strftime("%d %B"),
                     init_info.RELEASE_HOUR_UTC))
        else:
            waiting.append(tag)
            print("   %-18s %s            (already on it, released %s)"
                  % (tag, have, when.strftime("%d %B")))
    if not moved:
        print("   every centre is already on the init the calendar says")
    else:
        print("   %d centre(s) have moved" % len(moved))

    due = due_tags()
    print("== due now (released, and not on the disk yet): %s"
          % (", ".join(due) if due else "none"))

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
