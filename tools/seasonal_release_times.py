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
    """Write the record - but only when it has changed.

    The daily refresh runs every couple of minutes and it records the
    arrival times on every run, so a record that was written every time
    would leave the working tree permanently dirty and put a change into
    every publish for no reason.
    """
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    text = json.dumps(d, indent=1, sort_keys=True) + "\n"
    if os.path.exists(FILE):
        try:
            if open(FILE).read() == text:
                return False
        except OSError:
            pass
    with open(FILE, "w") as fh:
        fh.write(text)
    return True


def entry(d, tag, init):
    """The record for one centre and one init."""
    return d.setdefault("measured", {}).setdefault(tag, {}).setdefault(init, {})


def check(d, tags, init=None):
    """Record what is actually there for each tag.

    THE C3S CENTRES HAVE A KNOWN RELEASE MOMENT, so an absence means
    something: the centre was released and its new init has not turned
    up yet, and the first absence is the lower bound of the arrival.
    The delay is measured against the NOMINAL moment.

    THE PRODUCTS WHOSE INIT COMES OUT OF THE DATA ARE DIFFERENT.  The
    CFSv2's init is read from its lead months, the SFSv1's from the
    store, and ECCC's own canSIPS carries its init in the file name -
    so the data is the authority and the clock is only a guide.  The
    CFSv2's December init arrived on 29 November 2026 at 21:33 UTC, two
    and a half hours BEFORE the 1st of December, and its November one
    arrived on the 11th, ten days after ITS 1st.  So for these the
    recorder watches for A NEWER INIT THAN THE ONE WE HAD, and records
    when it turned up.
    """
    at = now()
    for tag in tags:
        if tag in init_info.DATA_DRIVEN:
            check_noaa(d, tag, at)
            continue
        want = init or init_info.newest_init(tag)
        m = entry(d, tag, want)
        nominal = init_info.release_when(tag, at)
        # the nominal moment of THIS init: the release that produced it
        if want != init_info.newest_init(tag, at):
            # an init that is not the newest one any more - its release
            # was in an earlier month
            nominal = nominal_for(tag, want)
            if nominal is None:
                nominal = init_info.release_when(tag, at)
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


def nominal_for(tag, init):
    """The moment the init was due.

    The init is usually a month ("2026-11") and the centre's clock says
    which day of it and at what hour.  ECCC's own canSIPS is the one
    that carries a DAY ("2026-11-30"): its members are initialized on
    the last day of the month before the forecast starts, and the
    product is written a little after midday UTC (measured: the
    December product at 12:36:38 GMT on 30 November 2026).  So for that
    init the nominal moment is the init's own day - the delay is then
    measured against the truth and not against a promise of the 1st.
    """
    parts = (init or "").split("-")
    day, hour = init_info.clock_of(tag)
    if len(parts) >= 3 and parts[2].isdigit():
        return datetime.datetime(int(parts[0]), int(parts[1]), int(parts[2]),
                                 hour, tzinfo=datetime.timezone.utc)
    if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
        return None
    return datetime.datetime(int(parts[0]), int(parts[1]), day, hour,
                             tzinfo=datetime.timezone.utc)


def check_noaa(d, tag, at):
    """Record the arrival of a product whose init comes out of the data.

    The init is whatever the DATA says it is.  When it is newer than
    the one already recorded, the arrival is now.
    """
    have = init_info.recorded_init(tag)
    if not have:
        return
    measured = d.setdefault("measured", {}).setdefault(tag, {})
    if have in measured and measured[have].get("seen_at"):
        return                      # already recorded
    nominal = nominal_for(tag, have)
    if nominal is None:
        return
    m = entry(d, tag, have)
    m["nominal"] = stamp(nominal)
    m["seen_at"] = stamp(at)
    m["first_checked"] = stamp(at)
    m["delay_hours"] = round(
        (at - nominal).total_seconds() / 3600.0, 2)
    m["from_data"] = True


def seed(d, pairs):
    """Record an arrival that was MEASURED, not watched.

    The November 2026 release is already in the git history, so its
    arrival times are known exactly and are seeded here - the record
    starts with what we measured rather than with an empty file.

        --seed cfsv2=2026-12@2026-11-29T21:33:54Z

    The format is TAG=INIT@TIMESTAMP.  The init is given because it
    cannot always be worked out: the CFSv2's December init turned up on
    29 November, two and a half hours BEFORE its own 1st, so the clock
    would have said "November".
    """
    at_now = now()
    for pair in pairs:
        tag, _, rest = pair.partition("=")
        tag = tag.strip()
        init, _, when = rest.partition("@")
        if not when:
            init, when = "", init
        when = when.strip().replace("+00:00", "Z")
        t = parse(when)
        init = (init.strip() or init_info.newest_init(tag, t))
        m = entry(d, tag, init)
        nominal = nominal_for(tag, init)
        if nominal is None:
            continue
        m["nominal"] = stamp(nominal)
        m["seen_at"] = stamp(t)
        m["first_checked"] = stamp(t)
        m["delay_hours"] = round(
            (t - nominal).total_seconds() / 3600.0, 2)
        m["seeded"] = True
    return d


def show(d):
    print("THE CALENDAR (the nominal time):")
    seen_days = {}
    for tag in sorted(init_info.CENTRES):
        centre = init_info.centre_of(tag)
        seen_days.setdefault(centre, init_info.clock_of(tag))
    for centre, (day, hour) in sorted(seen_days.items()):
        print("   %-14s the %2d at %02d UTC" % (centre, day, hour))
    for tag in sorted(init_info.NOAA_PRODUCTS):
        day, hour = init_info.clock_of(tag)
        print("   %-14s the %2d at %02d UTC   (not the C3S archive - it "
              "has its own release)" % (tag, day, hour))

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
                late = ("+%s h" % delay if delay >= 0
                        else "%s h EARLY" % (-delay))
                print("   %-18s %s  nominal %s  ARRIVED %s  (%s)"
                      % (tag, init, m.get("nominal", "?"),
                         m["seen_at"], late))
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
            for init in sorted(d["measured"].get(tag, {})):
                m = d["measured"][tag][init]
                dl = m.get("delay_hours") or 0
                late = ("+%s h" % dl if dl >= 0 else "%s h EARLY" % (-dl))
                print("   %-18s %s: arrived %s (%s from the nominal)"
                      % (tag, init, m.get("seen_at"), late))

    if args.check:
        check(d, args.check, args.init)
        save(d)
        for tag in args.check:
            if tag in init_info.NOAA_PRODUCTS:
                # the DATA says which init it is on, and the clock cannot
                # be trusted to: the CFSv2's December init arrived before
                # its own 1st
                want = init_info.recorded_init(tag)
                measured = d.get("measured", {}).get(tag, {})
                for init in sorted(measured):
                    m = measured[init]
                    state = ("there since %s" % m["seen_at"]
                             if m.get("seen_at") else "not there yet")
                    print("   %-18s %s: %s" % (tag, init, state))
                continue
            want = args.init or init_info.newest_init(tag)
            m = d["measured"][tag][want]
            state = ("there" if m.get("seen_at") else "NOT there yet")
            print("   %-18s %s: %s" % (tag, want, state))
    print("the release times are recorded: %s" % FILE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
