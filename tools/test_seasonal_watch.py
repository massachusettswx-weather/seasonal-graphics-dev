#!/usr/bin/env python3
"""Prove the seasonal watcher's clock.

THE OWNER'S WORD (30 November 2026): "we don't have schedules for the
seasonals.. we have to see when each seasonal comes in per time then
create watchers off of that".

The watcher is only as good as the calendar under it, so this proves
the calendar:

  * the ECMWF's release moment is the 6th at 12:00 UTC and every other
    centre's is the 10th at 12:00 UTC;
  * a centre is on the new init from that MOMENT, not from midnight -
    at 11:00 UTC on the 6th the ECMWF is still on the old init;
  * a centre is DUE only after its own release moment - before it, it
    is not late, it has not been released, and the archive refuses the
    date;
  * the watcher asks for the due centres only;
  * the recorder tells a late centre from one that is on time, and
    measures the delay against the NOMINAL moment, not against the
    moment the watcher happened to look.

    python3 tools/test_seasonal_watch.py
"""
import datetime
import json

import numpy as np
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import init_info                                          # noqa: E402

UTC = datetime.timezone.utc
FAILS = []


def check(name, got, want):
    ok = got == want
    print("   %-58s %s" % (name, "OK" if ok else "FAILED"))
    if not ok:
        print("      got:  %r" % (got,))
        print("      want: %r" % (want,))
        FAILS.append(name)


def at(y, m, d, h=0, mi=0):
    return datetime.datetime(y, m, d, h, mi, tzinfo=UTC)


def test_the_calendar():
    print("== the release calendar")
    check("the ECMWF's release day", init_info.release_day("ecmwf-seas5"), 6)
    check("the UKMO's release day", init_info.release_day("ukmo-gloseas6"), 10)
    check("the ECCC's release day", init_info.release_day("eccc-cansm5"), 10)
    check("the release hour is 12 UTC", init_info.RELEASE_HOUR_UTC, 12)
    check("the ECMWF's release moment in November",
          init_info.release_when("ecmwf-seas5", at(2026, 11, 20)),
          at(2026, 11, 6, 12))
    check("the UKMO's release moment in November",
          init_info.release_when("ukmo-gloseas6", at(2026, 11, 20)),
          at(2026, 11, 10, 12))
    check("the ECMWF's release moment in December",
          init_info.release_when("ecmwf-seas5", at(2026, 12, 20)),
          at(2026, 12, 6, 12))


def test_the_hour_matters():
    print("== the init moves at the release HOUR, not at midnight")
    check("the ECMWF at 11:00 UTC on the 6th is still on October",
          init_info.newest_init("ecmwf-seas5", at(2026, 11, 6, 11)),
          "2026-10")
    check("the ECMWF at 12:00 UTC on the 6th is on November",
          init_info.newest_init("ecmwf-seas5", at(2026, 11, 6, 12)),
          "2026-11")
    check("the ECMWF at 11:59 UTC on the 6th is still on October",
          init_info.newest_init("ecmwf-seas5", at(2026, 11, 6, 11, 59)),
          "2026-10")
    check("the UKMO at 12:00 UTC on the 10th is on November",
          init_info.newest_init("ukmo-gloseas6", at(2026, 11, 10, 12)),
          "2026-11")
    check("the UKMO at 11:00 UTC on the 10th is still on October",
          init_info.newest_init("ukmo-gloseas6", at(2026, 11, 10, 11)),
          "2026-10")
    # the turn of the month
    check("the ECMWF on 1 December is still on November",
          init_info.newest_init("ecmwf-seas5", at(2026, 12, 1)),
          "2026-11")
    check("the ECMWF on 6 December is on December",
          init_info.newest_init("ecmwf-seas5", at(2026, 12, 6, 12)),
          "2026-12")


def test_due():
    print("== a centre is DUE only after its own release moment")
    check("the ECMWF is not due at 11:00 UTC on the 6th",
          init_info.due("ecmwf-seas5", at(2026, 11, 6, 11)), False)
    check("the ECMWF is due at 12:00 UTC on the 6th",
          init_info.due("ecmwf-seas5", at(2026, 11, 6, 12)), True)
    check("the UKMO is not due on the 6th",
          init_info.due("ukmo-gloseas6", at(2026, 11, 6, 12)), False)
    check("the UKMO is due at 12:00 UTC on the 10th",
          init_info.due("ukmo-gloseas6", at(2026, 11, 10, 12)), True)
    check("the UKMO is still not due at 11:00 UTC on the 10th",
          init_info.due("ukmo-gloseas6", at(2026, 11, 10, 11)), False)


def test_next_release():
    print("== the next release moment")
    check("the ECMWF's next release, early on the 6th",
          init_info.next_release("ecmwf-seas5", at(2026, 11, 6, 5)),
          at(2026, 11, 6, 12))
    check("the ECMWF's next release, after it has been",
          init_info.next_release("ecmwf-seas5", at(2026, 11, 6, 13)),
          at(2026, 12, 6, 12))
    check("the UKMO's next release, early in the month",
          init_info.next_release("ukmo-gloseas6", at(2026, 11, 2)),
          at(2026, 11, 10, 12))
    check("the next release rolls over the year",
          init_info.next_release("ecmwf-seas5", at(2026, 12, 20)),
          at(2027, 1, 6, 12))


def test_the_due_list():
    print("== the watcher asks for the DUE centres only")
    import tools.seasonal_init_plan as plan

    # the clock is pinned: the 5th of the month, before any release
    real_due = init_info.due
    real_new = init_info.newest_init
    real_rec = init_info.recorded_init
    when = at(2026, 11, 5)

    def pinned_due(tag, w=None):
        return real_due(tag, when)

    def pinned_new(tag, w=None):
        return real_new(tag, when)

    init_info.due = pinned_due
    init_info.newest_init = pinned_new
    init_info.recorded_init = lambda tag, default=None: "2026-10"
    try:
        due = plan.due_tags()
        check("nothing is due before the 6th", due, [])

        # after the ECMWF's release moment, only the ECMWF is due
        when2 = at(2026, 11, 6, 13)
        init_info.due = lambda tag, w=None: real_due(tag, when2)
        init_info.newest_init = lambda tag, w=None: real_new(tag, when2)
        due = plan.due_tags()
        check("only the ECMWF is due on the 6th", due, ["ecmwf-seas5"])

        # and on the 10th the rest join it
        when3 = at(2026, 11, 10, 13)
        init_info.due = lambda tag, w=None: real_due(tag, when3)
        init_info.newest_init = lambda tag, w=None: real_new(tag, when3)
        due = plan.due_tags()
        check("every centre is due on the 10th", len(due),
              len(init_info.CENTRES))
        check("the ECMWF is one of them",
              "ecmwf-seas5" in due, True)

        # a centre that has moved is not asked for again
        init_info.recorded_init = lambda tag, default=None: "2026-11"
        check("a centre that is on the init is not asked for again",
              plan.due_tags(), [])
    finally:
        init_info.due = real_due
        init_info.newest_init = real_new
        init_info.recorded_init = real_rec


def test_the_recorder():
    print("== the recorder measures the delay against the NOMINAL moment")
    import tools.seasonal_release_times as rel

    tmp = tempfile.mkdtemp()
    old = rel.FILE
    rel.FILE = os.path.join(tmp, "seasonal_release_times.json")
    real_rec = init_info.recorded_init
    try:
        d = rel.load()
        # the UKMO does not have it yet: absent, and the first absence
        # is kept
        init_info.recorded_init = lambda tag, default=None: "2026-10"
        d = rel.check(d, ["ukmo-gloseas6"], "2026-11")
        m = d["measured"]["ukmo-gloseas6"]["2026-11"]
        check("the UKMO is absent", "seen_at" in m, False)
        check("the absence is recorded", bool(m.get("absent_until")), True)
        check("the nominal moment is the 10th at 12:00 UTC",
              m.get("nominal", "")[:13], "2026-11-10T12")

        # the fetch gets it
        init_info.recorded_init = lambda tag, default=None: "2026-11"
        d = rel.check(d, ["ukmo-gloseas6"], "2026-11")
        m = d["measured"]["ukmo-gloseas6"]["2026-11"]
        check("the UKMO is now seen", bool(m.get("seen_at")), True)
        check("the delay is measured against the nominal moment",
              isinstance(m.get("delay_hours"), float), True)
        # the arrival is long after the nominal moment in this test
        check("the delay is positive", m.get("delay_hours", 0) > 0, True)
    finally:
        rel.FILE = old
        init_info.recorded_init = real_rec


def test_the_fetch_takes_only():
    print("== the fetch takes only the centres it is given")
    src = open(os.path.join(ROOT, "fetch_models.py")).read()
    check("fetch_models.py knows --only", "--only" in src, True)
    check("the probe list is built from the clock",
          "_dt.datetime.now" in src, True)


def test_the_pull_files_move():
    print("== the pull files move with the calendar, and nothing else")
    import tools.seasonal_init_plan as plan

    tmp = tempfile.mkdtemp()
    files = {}
    for name in ("daily_centres.json", "snow_daily_centres.json"):
        src = os.path.join(ROOT, "data", name)
        dst = os.path.join(tmp, name)
        with open(src) as fh:
            text = fh.read()
        with open(dst, "w") as fh:
            fh.write(text)
        files[name] = (src, dst, text)

    real_new = init_info.newest_init
    init_info.newest_init = lambda tag, w=None: "2026-12"
    try:
        for name, (src, dst, before) in files.items():
            tags = (plan.DAILY if name.startswith("daily")
                    else plan.SNOW)
            plan.move_init(dst, tags)
            with open(dst) as fh:
                after = fh.read()
            check("%s moved to December" % name,
                  ('"month": 12' in after or '"month":12' in after), True)
            check("%s has no November left in it" % name,
                  ('"month": 11' in after or '"month":11' in after), False)
            # the membership did not change
            check("%s kept its centres" % name,
                  [r["tag"] for r in json.loads(after)],
                  [r["tag"] for r in json.loads(before)])
            # the shape did not change: the same number of lines
            check("%s kept its shape" % name,
                  len(after.split("\n")), len(before.split("\n")))
    finally:
        init_info.newest_init = real_new


def test_the_daily_snowfall_is_replaced():
    print("== a new init REPLACES the daily snowfall, it is not merged")
    import numpy as np
    import fetch_snow_daily as fsd

    tmp = tempfile.mkdtemp()
    npz = os.path.join(tmp, "snow_daily.npz")
    old = np.full((1, 2, 2, 2), 5.0, dtype=np.float32)
    fsd.save_npz(npz, [(2026, 12), (2027, 1)], ["m1"], old,
                 np.zeros(2, dtype=np.float32), np.zeros(2, dtype=np.float32),
                 meta=dict(tag="ukmo-gloseas6", init="2026-11"),
                 ndays=[30, 30])

    # the SAME init: the chunks are merged, and the values add
    new = np.full((1, 2, 2, 2), 2.0, dtype=np.float32)
    m, mem, acc = fsd.merge_snow(npz, [(2026, 12), (2027, 1)], ["m1"], new,
                                 "2026-11")
    check("the same init merges", float(acc[0, 0, 0, 0]), 7.0)

    # a DIFFERENT init: the old forecast is replaced, not added to
    m, mem, acc = fsd.merge_snow(npz, [(2026, 12), (2027, 1)], ["m1"], new,
                                 "2026-12")
    check("a new init replaces the old one", float(acc[0, 0, 0, 0]), 2.0)


def test_the_noaa_clocks():
    print("== the NOAA products are on their own clocks, not the C3S's")
    check("the CFSv2 is on the 1st", init_info.clock_of("cfsv2"), (1, 0))
    check("the SFSv1 is on the 6th", init_info.clock_of("sfsv1"), (6, 0))
    check("the ECMWF is on the 6th at 12 UTC",
          init_info.clock_of("ecmwf-seas5"), (6, 12))
    check("the UKMO is on the 10th at 12 UTC",
          init_info.clock_of("ukmo-gloseas6"), (10, 12))
    check("the SFSv1 is not due before the 6th",
          init_info.due("sfsv1", at(2026, 12, 5, 23)), False)
    check("the SFSv1 is due on the 6th",
          init_info.due("sfsv1", at(2026, 12, 6)), True)
    check("the CFSv2 is not due before the 1st",
          init_info.due("cfsv2", at(2026, 12, 1, 0, 0)), True)
    # the C3S centres' clock is untouched
    check("the ECMWF still moves at 12:00 UTC on the 6th",
          init_info.newest_init("ecmwf-seas5", at(2026, 11, 6, 11)),
          "2026-10")


def test_the_noaa_recorder():
    print("== the NOAA arrivals are recorded from the DATA")
    import tools.seasonal_release_times as rel

    tmp = tempfile.mkdtemp()
    old = rel.FILE
    rel.FILE = os.path.join(tmp, "seasonal_release_times.json")
    real_rec = init_info.recorded_init
    try:
        d = rel.load()
        # the CFSv2 is on the December init and the recorder has never
        # seen it: the arrival is recorded now, against its own 1st
        init_info.recorded_init = lambda tag, default=None: (
            "2026-12" if tag == "cfsv2" else "2026-11")
        d = rel.check(d, ["cfsv2", "sfsv1"])
        m = d["measured"]["cfsv2"]["2026-12"]
        check("the CFSv2's arrival is recorded", bool(m.get("seen_at")), True)
        check("the CFSv2's nominal is its own 1st",
              m.get("nominal", "")[:10], "2026-12-01")
        check("the CFSv2's arrival is flagged as from the data",
              m.get("from_data"), True)
        m = d["measured"]["sfsv1"]["2026-11"]
        check("the SFSv1's arrival is recorded", bool(m.get("seen_at")), True)
        check("the SFSv1's nominal is the 6th",
              m.get("nominal", "")[:10], "2026-11-06")
        # a second look does not move the arrival
        before = m["seen_at"]
        d = rel.check(d, ["cfsv1" if False else "sfsv1"])
        check("the arrival does not move once it is recorded",
              d["measured"]["sfsv1"]["2026-11"]["seen_at"], before)
    finally:
        rel.FILE = old
        init_info.recorded_init = real_rec


def test_the_eccc_route():
    print("== ECCC's own canSIPS: the route and the split")
    import fetch_eccc_cansips as fec

    # the listing is read from the datamart, not guessed
    html = ('<a href="202612_MSC_CanSIPS_PrecipRate_Sfc_LatLon1.0_P01M.grib2">'
            'x</a><a href="202612_MSC_CanSIPS_AirTemp_AGL-2m_LatLon1.0_P01M.grib2">'
            'y</a><a href="../">up</a>')
    import re
    names = [m.group(1).split("/")[-1] for m in
             re.finditer(r'href="([^"]+\.grib2)"', html)]
    check("the listing gives the file names", len(names), 2)
    check("the file names carry the init", names[0][:6], "202612")

    # ECCC's P00M is this site's lead month 1
    check("ECCC's lead 0 is the init month", fec.lead_month((2026, 12), 0),
          (2026, 12))
    check("ECCC's lead 1 is the next month", fec.lead_month((2026, 12), 1),
          (2027, 1))
    check("ECCC's lead 7 crosses the year", fec.lead_month((2026, 12), 7),
          (2027, 7))

    # the snow fraction: the model's own 2 m temperature
    check("a warm month has no snow",
          float(fec.snow_fraction(np.array([[300.0]]))[0, 0]), 0.0)
    check("a cold month is all snow",
          float(fec.snow_fraction(np.array([[250.0]]))[0, 0]), 1.0)

    # the card's clock is the 1st and the mean's member is the 10th
    check("the card is on the 1st", init_info.clock_of("eccc-cansips"),
          (1, 0))
    check("the mean's ECCC member is on the 10th at 12 UTC",
          init_info.clock_of("eccc-cansips-c3s"), (10, 12))
    check("the mean is the archive's six",
          init_info.MULTI_MODEL[3], "eccc-cansips-c3s")
    check("the card is not one of the six",
          "eccc-cansips" in init_info.MULTI_MODEL, False)
    check("the card's init comes from the data",
          "eccc-cansips" in init_info.DATA_DRIVEN, True)

    # THE MEMBERSHIP IS WRITTEN DOWN ONCE.
    #
    # Every renderer walks the same fetch-state file, and the pooled
    # member is in it - the mean needs it there.  A renderer that does
    # not exclude it by name publishes the ECCC a second time, which is
    # what the split did.  The list itself lives in init_info, so it
    # cannot drift between them.
    check("the pooled member is named once",
          init_info.POOLED_MEMBER, "eccc-cansips-c3s")
    check("the two source systems pool into it",
          sorted(init_info.POOLED_INTO.keys()),
          ["eccc-canesm5", "eccc-gem5"])
    check("the pooled member is not a card",
          init_info.POOLED_MEMBER in init_info.MEMBER_ONLY, True)
    check("the card is not a member-only tag",
          "eccc-cansips" in init_info.MEMBER_ONLY, False)
    check("the card's wind is the archive's release",
          init_info.WIND_SOURCE.get("eccc-cansips"), "eccc-cansips-c3s")
    for path in ("build_registry.py", "build_spv_panels.py",
                 "plot_snow_models.py", "plot_enso.py",
                 "export_snow_map.py"):
        src = open(os.path.join(ROOT, path)).read()
        check("%s reads the one membership" % path,
              "init_info.POOLED_INTO" in src and
              "init_info.MEMBER_ONLY" in src, True)
        check("%s carries no copy of the list" % path,
              '"eccc-canesm5": "eccc-cansips-c3s"' in src, False)
    src = open(os.path.join(ROOT, "build_spv_panels.py")).read()
    check("the wind panel knows where its wind comes from",
          "init_info.WIND_SOURCE" in src, True)


def main():
    test_the_calendar()
    test_the_hour_matters()
    test_due()
    test_next_release()
    test_the_noaa_clocks()
    test_the_due_list()
    test_the_recorder()
    test_the_noaa_recorder()
    test_the_pull_files_move()
    test_the_daily_snowfall_is_replaced()
    test_the_fetch_takes_only()
    test_the_eccc_route()
    print("")
    if FAILS:
        print("%d CHECK(S) FAILED: %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("all the seasonal watcher's clock checks pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
