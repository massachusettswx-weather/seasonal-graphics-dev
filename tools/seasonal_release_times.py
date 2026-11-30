#!/usr/bin/env python3
"""
Record when each seasonal centre's new init actually turned up.

THE OWNER'S WORD (30 November 2026): "we don't have schedules for the
seasonals.. we have to see when each seasonal comes in per time then
create watchers off of that".

THE CALENDAR SAYS WHEN THEY SHOULD COME.  Copernicus's own documentation
for the seasonal forecast service: the ECMWF on the 6th of each month at
12 UTC, every other centre on the 10th of each month at 12 UTC.  That is
in `init_info.py` (RELEASE_DAY, RELEASE_HOUR_UTC).

THIS RECORDS WHEN THEY ACTUALLY CAME.  The calendar is a nominal time; a
centre can be late, and the difference between the two is worth knowing,
because the watcher is timed off the real thing.  Measured so far, from
the git history of data/models_fetched.json for the November 2026 init:

    ecmwf-seas5        7 Nov 20:52Z    (+32.9 h after the nominal)
    ukmo-gloseas6     10 Nov 22:33Z   (+10.5 h)
    cmcc-sps4         10 Nov 22:33Z   (+10.5 h)
    dwd-gcfs2         10 Nov 22:33Z   (+10.5 h)
    meteo-france-s9   10 Nov 22:33Z   (+10.5 h)
    jma-jra3          11 Nov 15:59Z   (+28.0 h)
    bom-access-s2     11 Nov 15:59Z   (+28.0 h)
    eccc-canesm5      11 Nov 17:27Z   (+29.5 h)
    eccc-gem5         11 Nov 17:27Z   (+29.5 h)

So the watcher window has to run PAST the nominal hour - the release is
the moment the data is promised, not the moment it arrives.

THE USES:

    python3 tools/seasonal_release_times.py --check ukmo-gloseas6 cmcc-sps4
    python3 tools/seasonal_release_times.py --show

`--check` asks the state file what is actually there and records it: a
centre whose new init is on disk is SEEN, a centre that does not have it
is ABSENT (and the first time it was absent is kept, because that is the
lower bound of the arrival).  The watcher calls it after every attempt.

The file it writes (data/seasonal_release_times.json) is small and is
committed, so the record travels with the repository and every month
starts with what the last month taught us.
"""
import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import init_info                                          # noqa: E402

FILE = os.path.join(ROOT, "data", "seasonal_release_times.json")


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def stamp(d=None):
    return (d or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s):
    return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=datetime.timezone.utc)


def load():
    if os.path.exists(FILE):
        try:
            return json.load(open(FILE))
        except (OSError, ValueError):
            pass
    return {"calendar": {"day": dict(init_info.RELEASE_DAY),
                         "default_day": init_info.DEFAULT_RELEASE_DAY,
                         "hour_utc": init_info.RELEASE_HOUR_UTC},
            "measured": {}}


def save(d):
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    with open(FILE, "w") as fh:
        json.dump(d, fh, indent=1, sort_keys=True)
        fh.write("\n")


def entry(d, tag, init):
    """The record for one centre and one init."""
    return d.setdefault("measured", {}).setdefault(tag, {}).setdefault(init, {})


def check(d, tags, init=None):
    """Record what is actually there for each tag.

    A centre whose new init is on disk is SEEN (the first time it was
    seen is kept); a centre that does not have it is ABSENT (the first
    time it was missing is kept - that is the lower bound of the
    arrival, and it is what the delay is measured from).
    """
    at = now()
    for tag in tags:
        want = init or init_info.newest_init(tag)
        m = entry(d, tag, want)
        nominal = init_info.release_when(tag, at)
        # the nominal moment of THIS init: the release that produced it
        if want != init_info.newest_init(tag, at):
            # an init that is not the newest one any more - its release
            # was in an earlier month
            y, mth = want.split("-")
            nominal = datetime.datetime(int(y), int(mth),
                                        init_info.release_day(tag),
                                        init_info.RELEASE_HOUR_UTC,
                                        tzinfo=datetime.timezone.utc)
        m["nominal"] = stamp(nominal)
        m.setdefault("first_checked", stamp(at))
        have = init_info.recorded_init(tag)
        if have == want:
            m.setdefault("seen_at", stamp(at))
            m["delay_hours"] = round(
                (parse(m["seen_at"]) - parse(m["nominal"])).total_seconds()
                / 3600.0, 2)
            m.pop("last_absent_at", None)
        else:
            m.setdefault("absent_until", stamp(at))
            m["last_absent_at"] = stamp(at)
    return d


def seed(d, pairs):
    """Record an arrival that was MEASURED, not watched.

    The November 2026 release is already in the git history, so its
    arrival times are known exactly and are seeded here - the record
    starts with what we measured rather than with an empty file.

        --seed ecmwf-seas5=2026-11-07T20:52:16Z
    """
    at_now = now()
    for pair in pairs:
        tag, _, when = pair.partition("=")
        tag = tag.strip()
        when = when.strip().replace("+00:00", "Z")
        t = parse(when)
        init = init_info.newest_init(tag, t)
        m = entry(d, tag, init)
        nominal = init_info.release_when(tag, t)
        m["nominal"] = stamp(nominal)
        m["seen_at"] = stamp(t)
        m["first_checked"] = stamp(t)
        m["delay_hours"] = round(
            (t - nominal).total_seconds() / 3600.0, 2)
        m["seeded"] = True
    return d


def show(d):
    print("THE CALENDAR (the nominal time, from Copernicus):")
    seen_days = {}
    for tag in sorted(init_info.CENTRES):
        centre = init_info.centre_of(tag)
        seen_days.setdefault(centre, init_info.release_day(tag))
    for centre, day in sorted(seen_days.items()):
        print("   %-14s the %2d at %02d UTC" % (centre, day,
                                                 init_info.RELEASE_HOUR_UTC))

    print("\nWHAT WAS MEASURED (the nominal time and the arrival):")
    measured = d.get("measured") or {}
    if not measured:
        print("   (nothing yet - the first release with the watcher on it "
              "is the first measurement)")
        return
    for tag in sorted(measured):
        for init in sorted(measured[tag]):
            m = measured[tag][init]
            delay = m.get("delay_hours")
            if m.get("seen_at"):
                print("   %-18s %s  nominal %s  ARRIVED %s  (+%s h)"
                      % (tag, init, m.get("nominal", "?"),
                         m["seen_at"], delay))
            else:
                print("   %-18s %s  nominal %s  not yet (first looked for "
                      "%s)" % (tag, init, m.get("nominal", "?"),
                               m.get("absent_until", "?")))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", nargs="*", default=[],
                    help="the tags to look for and record")
    ap.add_argument("--seed", nargs="*", default=[],
                    help="a measured arrival: TAG=2026-11-07T20:52:16Z")
    ap.add_argument("--init", default=None,
                    help="the init being watched (default: the newest)")
    ap.add_argument("--show", action="store_true",
                    help="print the table and stop")
    args = ap.parse_args()

    d = load()
    if args.show:
        show(d)
        return 0
    if not args.check and not args.seed:
        ap.error("nothing to do: give --check TAGS, --seed or --show")

    if args.seed:
        d = seed(d, args.seed)
        save(d)
        for pair in args.seed:
            tag = pair.split("=")[0]
            for init in d["measured"].get(tag, {}):
                m = d["measured"][tag][init]
                print("   %-18s %s: arrived %s (+%s h)"
                      % (tag, init, m.get("seen_at"), m.get("delay_hours")))

    if args.check:
        check(d, args.check, args.init)
        save(d)
        for tag in args.check:
            want = args.init or init_info.newest_init(tag)
            m = d["measured"][tag][want]
            state = ("there" if m.get("seen_at") else "NOT there yet")
            print("   %-18s %s: %s" % (tag, want, state))
    print("the release times are recorded: %s" % FILE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
