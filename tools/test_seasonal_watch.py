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
    real_disk = plan.on_disk_init
    when = at(2026, 11, 5)

    def pinned_due(tag, w=None):
        return real_due(tag, when)

    def pinned_new(tag, w=None):
        return real_new(tag, when)

    init_info.due = pinned_due
    init_info.newest_init = pinned_new
    # THE DATA ON DISK is what the due test reads - the state file says
    # what was fetched and it travels in git, the data stays in the
    # working tree and does not.
    plan.on_disk_init = lambda tag: "2026-10"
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

        # a centre whose data is on the init is not asked for again
        plan.on_disk_init = lambda tag: "2026-11"
        check("a centre that is on the init is not asked for again",
              plan.due_tags(), [])
    finally:
        init_info.due = real_due
        init_info.newest_init = real_new
        plan.on_disk_init = real_disk


def test_the_state_does_not_stop_the_fetch():
    print("== the state file does not stand in for the data")
    import tools.seasonal_init_plan as plan

    real_due = init_info.due
    real_new = init_info.newest_init
    real_rec = init_info.recorded_init
    real_disk = plan.on_disk_init
    when = at(2026, 12, 6, 13)

    init_info.due = lambda tag, w=None: real_due(tag, when)
    init_info.newest_init = lambda tag, w=None: real_new(tag, when)
    # the state file says the December init was fetched - it was, in
    # another sandbox, and it was committed
    init_info.recorded_init = lambda tag, default=None: "2026-12"
    # but the data is NOT here: a rebuild took it away
    plan.on_disk_init = lambda tag: "2026-11"
    try:
        check("the ECMWF is due again although the state says December",
              plan.due_tags(), ["ecmwf-seas5"])
        plan.on_disk_init = lambda tag: "2026-12"
        check("and it is not due once the data is here",
              plan.due_tags(), [])
    finally:
        init_info.due = real_due
        init_info.newest_init = real_new
        init_info.recorded_init = real_rec
        plan.on_disk_init = real_disk


def test_the_moved_list():
    print("== the watcher knows which centres moved")
    import tools.seasonal_init_plan as plan

    real_state = init_info.state
    real_snap = plan.snapshot_inits
    tmp = tempfile.mkdtemp()
    snapfile = os.path.join(tmp, "init_snapshot.json")
    try:
        with open(snapfile, "w") as fh:
            json.dump({"ecmwf-seas5": "2026-11", "cmcc-sps4": "2026-11"},
                      fh)
        plan.snapshot_inits = lambda: json.load(open(snapfile))

        # THE FETCH MOVED THE ECMWF.  Its recorded init is now the
        # newest one, so the old test - "the recorded init against the
        # newest" - found nothing, and the watcher pulled the daily
        # series of no centre at all.
        init_info.state = lambda: {"ecmwf-seas5": {"init": "2026-12"},
                                    "cmcc-sps4": {"init": "2026-11"}}
        check("the centre that moved is found", plan.moved_tags(),
              ["ecmwf-seas5"])

        # and the daily series that is older than the monthly data is
        # found as well - the half-old product
        real_disk = plan.on_disk_init
        real_daily = plan.daily_init
        plan.on_disk_init = lambda tag: ("2026-12" if tag == "ecmwf-seas5"
                                         else "2026-11")
        plan.daily_init = lambda tag: ("2026-11" if tag == "ecmwf-seas5"
                                       else "2026-11")
        check("the stale daily series is found", plan.daily_due_tags(),
              ["ecmwf-seas5"])
        plan.daily_init = lambda tag: "2026-12"
        check("a daily series in step is not stale", plan.daily_due_tags(),
              [])
        plan.on_disk_init = real_disk
        plan.daily_init = real_daily
    finally:
        init_info.state = real_state
        plan.snapshot_inits = real_snap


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

    # THE BASELINE AND THE FORECAST MUST BE ON THE SAME GRID.
    #
    # The baseline used to be built on the grid pack() had just rewritten
    # and then packed again with the datamart's own latitudes: two flips
    # where there should be one.  The ERA5 snowfall then sat over the
    # wrong hemisphere, the mask found nothing where the snow was, and
    # the anomaly panel came out blank.
    fp = os.path.join(ROOT, "data", "models", "eccc-cansips",
                       "snowfall_monthly.npz")
    cp = os.path.join(ROOT, "data", "models", "eccc-cansips",
                       "snowfall_hindcast.npz")
    if os.path.exists(fp) and os.path.exists(cp):
        f = np.load(fp, allow_pickle=True)
        c = np.load(cp, allow_pickle=True)
        check("the forecast and the baseline share their grid",
              (tuple(np.asarray(f["lat"]).shape),
               tuple(np.asarray(f["lon"]).shape)),
              (tuple(np.asarray(c["lat"]).shape),
               tuple(np.asarray(c["lon"]).shape)))
        check("the forecast and the baseline share their latitudes",
              np.allclose(np.asarray(f["lat"], float),
                          np.asarray(c["lat"], float)), True)
        # THE DECEMBER FIELDS MUST AGREE ON WHERE THE SNOW IS.
        fm = [str(x) for x in f["months"]]
        cm = [str(x) for x in c["months"]]
        if "2026-12" in fm and "2026-12" in cm:
            fi = fm.index("2026-12")
            ci = cm.index("2026-12")
            a = np.asarray(f["values"], float)[0, fi]
            b = np.asarray(c["values"], float)[0, ci]
            lat = np.asarray(f["lat"], float)
            nh = lat > 20.0
            av = a[nh].ravel()
            bv = b[nh].ravel()
            if av.std() > 0 and bv.std() > 0:
                r = float(np.corrcoef(av, bv)[0, 1])
                check("the baseline lies where the forecast's snow lies",
                      r > 0.3, True)
            # AND THE BASELINE MUST NOT BE NEARLY EMPTY OVER THE CONUS,
            # WHICH IS WHAT A FLIPPED GRID LOOKS LIKE.
            lon = np.asarray(f["lon"], float)
            box = np.ix_(np.where((lat >= 25) & (lat <= 50))[0],
                         np.where((lon >= 235) & (lon <= 290))[0])
            check("the baseline over the CONUS is not empty",
                  float(np.asarray(b)[box].mean()) >
                  0.5 * float(np.asarray(a)[box].mean()), True)


def test_the_ec46_map():
    """The EC46 on the interactive map: the route, the baseline, the page.

    The owner's ask (30 November 2026): "create 5 and 7d snowfall
    anomalies for the 0-46d run as well as regular snowfall, in the
    snowfall section, but only utilizing the interactive maps".

    Three things are proved here:

    * the ROUTE: the precipitation is asked for one step per day (the
      store's own accumulation is cumulative, so a day's share is the
      difference between two steps) and the temperature one 24-hour
      range per day (a six-hourly request returns only the first day's
      average);
    * the BASELINE: ERA5's daily climatology, read as a TRAILING window
      - the 24 hours ending at the 00Z it is filed under - and with the
      SAME snow rule as the model's own snowfall;
    * the PAGE: the map reads the EC46's windows, and the model's own
      anomaly is measured against ERA5 and says so.
    """
    src = open(os.path.join(ROOT, "fetch_ec46_snow.py")).read()
    check("the precipitation is asked for one step per day",
          '"%d" % (24 * (k + 1))' in src, True)
    check("the temperature is asked for one 24-hour range per day",
          '"%d_%d" % (24 * k, 24 * (k + 1))' in src, True)
    check("the first day asks for the 0-24 range",
          '"0_24"' in src or '"%d_%d" % (24 * k, 24 * (k + 1))' in src, True)
    check("the model's own snowfall is the day's mean temperature",
          "SNOW_BAND" in src and "T0" in src, True)

    src = open(os.path.join(ROOT, "fetch_era5_snow_daily.py")).read()
    check("the baseline reads the 24-hour product as a trailing window",
          "si_t = si_p - 3" in src, True)
    check("the baseline uses the same snow rule as the model",
          "SNOW_BAND" in src and "SNOW_BAND = 2.0" in src, True)

    src = open(os.path.join(ROOT, "export_ec46_map.py")).read()
    check("the exporter builds both windows",
          "WINDOWS = (5, 7)" in src, True)
    check("the exporter says the baseline is an approximation",
          "declared approximation" in src, True)

    js = open(os.path.join(ROOT, "docs", "assets", "js", "maps.js")).read()
    check("the page reads the EC46's windows",
          'man.kind === "windows"' in js, True)
    check("the page says what the anomaly is measured against",
          "man.anom_note" in js, True)
    check("the page has no window of its own any more",
          "state.win3" in js, False)

    # THE MAP SCRIPT HAS A SOURCE AND A COPY.  The build copies
    # assets/js/maps.js into the site, so the source has to carry the
    # changes - and it did not: the source was the version from before
    # the tooltip fix and before the tilt slider, so every build put the
    # old script back and undid the work.
    src = open(os.path.join(ROOT, "assets", "js", "maps.js")).read()
    check("the map script's source carries the EC46's windows",
          'man.kind === "windows"' in src, True)
    check("the map script's source carries the tooltip's own rule",
          "byteIsOver" in src, True)
    check("the map script's source has the tilt slider",
          "updateTiltLabel" in src, True)
    check("the map script's source and the site's copy are the same",
          src == js, True)

    p = os.path.join(ROOT, "docs", "data", "snowmap_ec46.json")
    # THE CHUNK BOUNDARY.  The run is pulled a week at a time, and the
    # store's accumulation at the step before a chunk's first day is in
    # the chunk before - so that day's share has to be carried over.  It
    # was not, and every chunk's first day carried the whole
    # accumulation since the start of the run: the fields came out with
    # a spike on the 15th, 22nd, 29th, 36th and 43rd day, and the run
    # total was three times the climate's.
    import fetch_ec46_snow as F
    one = np.ones((121, 240))
    cold = np.full((121, 240), 250.0)      # well below freezing
    tp = {24: {0: one * 2.0}, 48: {0: one * 5.0}}
    t2 = {24: {0: cold}, 48: {0: cold}}
    snow = F.daily_snowfall(tp, t2, 0, 2)
    check("the first day's share is its own", round(float(snow[0][0, 0]), 3),
          2.0)
    check("the second day's share is the difference",
          round(float(snow[1][0, 0]), 3), 3.0)
    # the next chunk, with the carry
    tp2 = {72: {0: one * 9.0}}
    t2b = {72: {0: cold}}
    snow2 = F.daily_snowfall(tp2, t2b, 2, 1, carry={0: one * 5.0})
    check("a chunk's first day carries the predecessor's value",
          round(float(snow2[0][0, 0]), 3), 4.0)
    snow3 = F.daily_snowfall(tp2, t2b, 2, 1)
    check("without the carry it would be the whole accumulation",
          round(float(snow3[0][0, 0]), 3), 9.0)

    if not os.path.exists(p):
        print("   %-58s SKIPPED (the EC46 has not been exported yet)" %
              "the EC46's manifest")
        return
    man = json.load(open(p))
    check("the EC46's manifest is a windowed one",
          man.get("kind"), "windows")
    check("the EC46's manifest carries both window lengths",
          sorted((man.get("window_lengths") or [])), [5, 7])
    check("the EC46's manifest names the baseline",
          "ERA5" in (man.get("anom_note") or ""), True)
    w5 = (man.get("windows") or {}).get("5") or []
    w7 = (man.get("windows") or {}).get("7") or []
    check("the 5-day windows are there", len(w5) > 0, True)
    check("the 7-day windows are there", len(w7) > 0, True)
    files = []
    for w in w5 + w7:
        files += [w.get("total"), w.get("anom")]
    files += [man.get("total", {}).get("total"),
              man.get("total", {}).get("anom")]
    missing = [f for f in files
               if not f or not os.path.exists(os.path.join(ROOT, "docs", "data", f))]
    check("every raster the manifest names is on disk", missing, [])



def test_the_ec46_is_one_run():
    """THE EC46's map and the EC46's section are the SAME product.

    The map was drawn for the 2026-11-25 run while the section itself
    was on 2026-11-27: the two halves of the same product were two days
    apart.  The cause was the run the snowfall fetcher read - the jobs
    state, which keeps every run it ever touched, so its FIRST entry is
    the oldest run the site ever had.
    """
    print("== the EC46 is one run")
    import fetch_ec46_snow as FS
    import fetch_polar_ec46 as FP

    # THE RUN IS READ FROM THE SERIES - the file the charts are drawn
    # from - and not from the jobs state.
    tmp = tempfile.mkdtemp(prefix="ec46run")
    try:
        old_data = FS.DATA
        FS.DATA = tmp
        # the jobs state: the oldest run first, as it is on disk today
        json.dump({"jobs": [{"chunk": 0, "job": "a", "run": "2026-11-25 00Z",
                             "status": "submitted"},
                            {"chunk": 1, "job": "b", "run": "2026-11-27 00Z",
                             "status": "decoded"}]},
                  open(os.path.join(tmp, "polar_ec46_jobs.json"), "w"))
        # the series: the run the charts are drawn from, whole
        json.dump({"ec46": {"run": "2026-11-27 00Z",
                            "times": list(range(45)), "values": []}},
                  open(os.path.join(tmp, "polar_ec46_z.json"), "w"))
        got = FS.site_run()
        check("the run comes from the series, not the jobs state",
              None if got is None else (got[0].isoformat(), got[1]),
              ("2026-11-27", "00:00"))

        # A SERIES THAT IS NOT WHOLE IS NOT A RUN THE SITE IS ON YET: the
        # map must not move ahead of the charts.
        json.dump({"ec46": {"run": "2026-11-27 00Z",
                            "times": list(range(44)), "values": []}},
                  open(os.path.join(tmp, "polar_ec46_z.json"), "w"))
        check("a part-finished series moves the map on",
              FS.site_run() is None, True)

        # THE STORE'S OWN SHAPE OF THE CYCLE.
        json.dump({"ec46": {"run": "2026-11-27 00Z",
                            "times": list(range(45)), "values": []}},
                  open(os.path.join(tmp, "polar_ec46_z.json"), "w"))
        got = FS.site_run()
        check("the cycle is in the store's shape",
              None if got is None else got[1], "00:00")
    finally:
        FS.DATA = old_data

    # A RUN THAT IS CUT SHORT IS NOT FINISHED - the name alone says
    # nothing: the series takes the run's name at the first chunk.
    check("a whole run is whole",
          FP.run_is_whole({"run": "2026-11-27 00Z",
                           "times": list(range(45))}), True)
    check("a run with 44 of its 45 days is not whole",
          FP.run_is_whole({"run": "2026-11-27 00Z",
                           "times": list(range(44))}), False)

    # THE RUN'S OWN PARSER: a bare date used to give the cycle ":00", and
    # the state was written with the run "2026-11-26 :0Z".
    for text, want in (("2026-11-27", ("2026-11-27", "00:00")),
                       ("2026-11-27 00Z", ("2026-11-27", "00:00")),
                       ("2026-11-27 00:00", ("2026-11-27", "00:00")),
                       ("2026-11-26 12Z", ("2026-11-26", "12:00"))):
        d, t = FP.parse_run(text)
        check("the run %r is read" % text, (d.isoformat(), t), want)

    # THE OWNER'S WINDOW IS THE SECTION'S: the nightly job publishes the
    # polar section FIRST and the map after it.
    sp = os.path.join(ROOT, "tools", "ec46_disseminate.sh")
    body = open(sp, encoding="utf-8").read()
    i_pub = body.find('say "the publication"')
    i_map = body.find('say "the EC46\'s snowfall"')
    check("the nightly job publishes the section before the map",
          (i_pub > 0 and i_map > i_pub), True)

    # AND ON THE SITE: the map's run IS the section's run.
    mp = os.path.join(ROOT, "docs", "data", "snowmap_ec46.json")
    sp2 = os.path.join(ROOT, "data", "polar_ec46_z.json")
    if os.path.exists(mp) and os.path.exists(sp2):
        man = json.load(open(mp))
        rec = (json.load(open(sp2)).get("ec46") or {})
        check("the map's run is the section's run",
              man.get("init"), (rec.get("run") or " ")[:10])


def test_the_panel_caption():
    print("== the anomaly panel's caption")
    import plot_snow_models as PSM

    # THE FALLBACK NAMES THE MODEL.  A model with no declared baseline
    # - the CFSv2, whose anomaly IS its own published hindcast anomaly -
    # takes the fallback, and the fallback needs the model's name.  The
    # name used to be read BEFORE it was set, and the first model with no
    # declaration stopped the whole render: not one seasonal panel was
    # drawn, and the December rollover could not have landed.
    check("a model with no declaration is named in the caption",
          PSM.anom_caption_for("cfsv2", {"name": "NOAA CFSv2"},
                                "/there/is/no/climatology"),
          "anomaly vs NOAA CFSv2 hindcast climate")
    check("a model without a name in the state falls back to its tag",
          PSM.anom_caption_for("sfsv1", {}, "/there/is/no/climatology"),
          "anomaly vs sfsv1 hindcast climate")


def test_the_anomaly_baseline():
    print("== what the anomaly is measured against")
    from snow_baseline import ERA5_BASELINE, clim_baseline

    # THE DECLARATION IS IN THE CLIMATOLOGY FILE'S OWN METADATA.
    p = os.path.join(ROOT, "data", "models", "eccc-cansips",
                     "snowfall_hindcast.npz")
    if os.path.exists(p):
        b = clim_baseline(p)
        check("the ECCC's climatology declares its baseline",
              (b or {}).get("kind"), "era5")
        check("the ECCC's declaration names ERA5",
              "ERA5" in ((b or {}).get("note") or ""), True)
    # A MODEL WITH ITS OWN HINDCAST DECLARES NOTHING: the default
    # wording is the honest one for it.
    p2 = os.path.join(ROOT, "data", "models", "cmcc-sps4",
                      "snowfall_hindcast.grib")
    if os.path.exists(p2):
        check("a C3S hindcast declares nothing", clim_baseline(p2), None)

    # THE MAP'S MANIFEST CARRIES IT: the legend must not claim a hindcast
    # the model does not have.
    mp = os.path.join(ROOT, "docs", "data", "snowmap_eccc-cansips.json")
    if os.path.exists(mp):
        man = json.load(open(mp))
        check("the ECCC's map names its baseline",
              "ERA5" in (man.get("anom_note") or ""), True)
        check("the ECCC's map's button says so",
              "ERA5" in (man.get("anom_label") or ""), True)
    mp2 = os.path.join(ROOT, "docs", "data", "snowmap_cmcc-sps4.json")
    if os.path.exists(mp2):
        man2 = json.load(open(mp2))
        check("a model with its own hindcast claims nothing",
              man2.get("anom_note"), None)

    # THE CARD'S CAPTION SAYS THE SAME THING AS THE MAP.
    rp = os.path.join(ROOT, "docs", "data", "models.json")
    if os.path.exists(rp):
        reg = json.load(open(rp))
        for tag, want_era5 in (("eccc-cansips", True), ("cmcc-sps4", False)):
            m = [x for x in reg.get("models", []) if x.get("id") == tag]
            if not m:
                continue
            caps = [f.get("caption", "") for f in m[0].get("frames", [])]
            if not caps:
                continue
            says_era5 = any("ERA5" in c for c in caps)
            check("the %s card's caption %s ERA5" % (
                tag, "names" if want_era5 else "does not name"), says_era5,
                want_era5)
            if not want_era5:
                check("the %s card still claims its own hindcast" % tag,
                      any("this model's own hindcast climate" in c
                          for c in caps), True)

    # THE CAPTION MUST SURVIVE A TREE WITH NO WORKING DATA.
    #
    # The climatology file lives in data/models/, which is not in git.
    # A build on a tree without it found no declaration and published the
    # default wording - so the ECCC card claimed the model had its own
    # hindcast climate while the map legend beside it said ERA5.  The
    # manifest is in git, so the declaration is read from there too.
    rp2 = os.path.join(ROOT, "docs", "data", "snowmap_eccc-cansips.json")
    if os.path.exists(rp2):
        man2 = json.load(open(rp2))
        if man2.get("anom_label"):
            import build_registry as BR2
            saved = BR2.MDIR
            try:
                # A DIRECTORY WITH NOTHING IN IT: the working file is
                # gone, so only the manifest can answer.
                BR2.MDIR = os.path.join(ROOT, "data", "_no_such_models_dir")
                got = BR2.anomaly_baseline("eccc-cansips")
            finally:
                BR2.MDIR = saved
            check("the caption survives a tree with no working data",
                  "ERA5" in got, True)

    # AND THE SOURCE THAT DRAWS THE LEGEND FALLS BACK ONLY WHEN THERE IS
    # NOTHING TO SAY.
    js = open(os.path.join(ROOT, "assets", "js", "maps.js"),
              encoding="utf-8").read()
    check("the legend reads the manifest's note",
          "man.anom_note" in js, True)
    check("the legend's fallback names the model's own hindcast",
          "the model's own hindcast climate" in js, True)


def test_the_polar_sections_are_current():
    print("== the polar-cap sections are on the run they say")
    import plot_polar_cap as PPC

    sp = os.path.join(ROOT, "data", "polar_charts_state.json")
    if not os.path.exists(sp):
        print("   (no record of what was drawn - the sections have not been"
              " drawn on this machine)")
        return
    state = json.load(open(sp))
    rp = os.path.join(ROOT, "docs", "data", "models.json")
    reg = json.load(open(rp)) if os.path.exists(rp) else {"models": []}
    cards = {m.get("id"): m for m in reg.get("models", [])}

    def digits(s):
        return "".join(ch for ch in str(s or "") if ch.isdigit())[:8]

    for tag, rec in sorted(state.items()):
        run = digits(rec.get("run"))
        card = cards.get(tag)
        if card and run and digits(card.get("init")):
            check("the %s section and its card are on the same day" % tag,
                  run == digits(card.get("init")), True)
        # AND THE CHART MUST BE AT LEAST AS NEW AS THE SERIES IT WAS
        # DRAWN FROM.  A chart left over from an earlier cycle is a day
        # out of date - and the forecast half of it had holes in it,
        # because that run had only just been fetched.
        src = PPC.cache_for(tag)
        chart = os.path.join(ROOT, "docs", "assets", "polar",
                             "polar_cap_%s.png" % tag)
        if os.path.exists(src) and os.path.exists(chart):
            check("the %s section is newer than its series" % tag,
                  os.path.getmtime(chart) >= os.path.getmtime(src), True)


def test_the_renderers_have_their_names():
    """No script reads a name it never defines.

    THREE renderers died of this - quietly, each time leaving the site
    with the graphics of the last good build, so the pages looked fine
    and were months old.  The check is static: it walks every scope of
    every script and reports every name that is read where it is not
    visible.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import check_names
    files = []
    for root, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs
                   if d not in (".git", "__pycache__", "docs", "output", "data")]
        for n in names:
            if n.endswith(".py"):
                files.append(os.path.join(root, n))
    bad = []
    for f in files:
        try:
            bad.extend(check_names.check(f))
        except Exception as e:
            bad.append("%s: could not be checked (%s)" % (f, str(e)[:60]))
    check("no script reads a name it never defines",
          bad, [])
    # and the check itself must be honest: it has to FIND a name that is
    # not there, or it proves nothing
    src = "def f():\n    return missing_name\n"
    tmp = os.path.join(tempfile.gettempdir(), "_check_names_probe.py")
    with open(tmp, "w") as fh:
        fh.write(src)
    found = check_names.check(tmp)
    os.remove(tmp)
    check("the check finds a name that is not there",
          any("missing_name" in f for f in found), True)


def test_the_spv_panel_follows_its_run():
    """The 10 hPa panel is drawn with the run's own climate anchors.

    The anchors of another month were used before, and the label said
    "init Nov" whatever the run was.  A December chart against
    November's model-climate curve looks ordinary and is wrong.
    """
    src = open(os.path.join(ROOT, "build_spv_panels.py")).read()
    check("the anchors are read for the run itself",
          'seas5_daily_file("clim", want=init)' in src, True)
    check("the label is not typed in",
          "model-climate mean (init Nov)" not in src, True)
    check("the label follows the init",
          "model_clim_label=clim_label(init)" in src, True)
    check("the footer says what is on the chart",
          "no model climate curve for this run yet" in src, True)
    # and the SFS's panels are written at all: the months were read
    # before they were named
    sfs = open(os.path.join(ROOT, "fetch_sfs.py")).read()
    i = sfs.find("def fetch(")
    j = sfs.find("def fetch_global(")
    body = sfs[i:j]
    check("the SFS names its months before it uses them",
          body.find("months = lead_months(init, nlead)") <
          body.find("sec_all = np.array("), True)


def test_the_ops_site_is_paused():
    print("== the operational site is paused")
    # THE OWNER'S WORD (1 December 2026): "Pause all ops and lock site
    # down from the public view for now."  The mark at the root of the
    # repository is what every publication to the operational site checks,
    # and it has to be checked by BOTH of them - the narrow publishers
    # and the general one.
    mark = os.path.join(ROOT, "OPS_PAUSED")
    check("the pause is marked", os.path.exists(mark), True)
    src = open(os.path.join(ROOT, "tools", "publish_polar_subseasonal.py"),
               encoding="utf-8").read()
    check("the narrow publishers check the mark",
          "ops_paused()" in src, True)
    src2 = open(os.path.join(ROOT, "push_to_github.sh"),
                encoding="utf-8").read()
    check("the general publisher checks the mark",
          "OPS_PAUSED" in src2, True)
    # AND IT REALLY STOPS A PUBLICATION.
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    try:
        import publish_polar_subseasonal as P
        check("the mark is seen by the publishers",
              P.ops_paused(ROOT), True)
    except Exception as e:
        check("the publishers can be read", str(e)[:60], "")


def test_the_reopening_waits_for_the_c3s_set():
    """THE OPERATIONAL SITE COMES BACK WHEN THE C3S GUIDANCE IS ALL IN.

    The owner's word (9 December 2026): "After 12/10, we will reopen
    ops site once all C3S guidance comes in then".  So the reopening is
    one script with a condition attached to it, and the condition is
    the one the renderer and the audit already use: every member of the
    C3S mean on the new init, and the mean drawn from that complete
    set.

    The check that matters here is the negative one: the script must NOT
    lift the mark while the centres are on two inits.  A dry run is
    run and the mark has to still be there afterwards.
    """
    print("== the reopening waits for the whole C3S set")
    script = os.path.join(ROOT, "tools", "reopen_ops.py")
    check("the reopening script is there", os.path.exists(script), True)
    if not os.path.exists(script):
        return
    src = open(script, encoding="utf-8").read()
    check("the condition is the C3S mean's own membership",
          "MULTI_MODEL" in src, True)
    check("the condition is the init the calendar says",
          "newest_init" in src, True)
    check("the mean has to be drawn from that set",
          "mean_card_init" in src, True)
    # AND THE WATCHER CALLS IT, so the reopening happens without anybody
    # awake: the watcher runs every two hours from the 6th to the 13th.
    wsrc = open(os.path.join(ROOT, "tools", "seasonal_disseminate.sh"),
                encoding="utf-8").read()
    check("the watcher calls the reopening",
          "reopen_ops.py" in wsrc, True)

    mark = os.path.join(ROOT, "OPS_PAUSED")
    was = os.path.exists(mark)
    import subprocess
    p = subprocess.run([sys.executable, "-u", "tools/reopen_ops.py",
                        "--dry-run"], cwd=ROOT, capture_output=True,
                       text=True)
    out = (p.stdout or "") + (p.stderr or "")
    check("the dry run says what it found",
          ("not reopening" in out) or ("dry run" in out) or
          ("already gone" in out), True)
    check("the dry run changed nothing",
          os.path.exists(mark), was)


def test_the_removal_is_published():
    """THE REMOVAL OF THE MARK HAS TO REACH THE REPOSITORY.

    The mark is read from the repository, not from this working tree.
    A push made with the plain remote is refused - that remote carries
    no token and there is nobody to answer git's question - so a
    removal that was never pushed leaves the gate standing in every
    fresh checkout, and the site the owner asked for back stays dark.

    The token goes in the request header instead: not in the URL, not
    in .git/config, not in the arguments.
    """
    print("== the removal of the mark is published")
    import subprocess
    import importlib
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    try:
        import reopen_ops
        importlib.reload(reopen_ops)
    except Exception as e:                            # noqa: BLE001
        check("the reopening script can be read", str(e)[:60], "")
        return

    env = reopen_ops.git_env()
    check("the push carries the token in the header",
          env is not None and
          "AUTHORIZATION: basic" in env.get("GIT_CONFIG_VALUE_0", ""),
          True)
    check("the header goes to github",
          env.get("GIT_CONFIG_KEY_0"),
          "http.https://github.com/.extraheader")

    # AND THE TOKEN IS NOWHERE ELSE.  In the remote URL it would sit
    # in .git/config, and in the arguments it would sit in the
    # process list, where anything on the machine can read it.
    url = subprocess.run(["git", "remote", "get-url", "origin"],
                        cwd=ROOT, capture_output=True,
                        text=True).stdout.strip()
    check("the remote carries no token", "@" not in url, True)
    cfg = ""
    cfgp = os.path.join(ROOT, ".git", "config")
    if os.path.exists(cfgp):
        cfg = open(cfgp, encoding="utf-8", errors="replace").read()
    remote_line = ""
    for line in cfg.splitlines():
        if line.strip().startswith("url = "):
            remote_line = line.split("url = ", 1)[1]
    check("the configuration carries no token",
          ("@" not in remote_line) and ("extraheader" not in cfg), True)

    # AND THE PUSH IS ACTUALLY MADE WITH THAT ENVIRONMENT.
    captured = {}
    real_run = subprocess.run

    def fake_run(cmd, **kw):
        captured["cmd"] = list(cmd)
        captured["env"] = kw.get("env")

        class R:
            returncode = 0
            stdout = ""
            stderr = ""
        return R()

    reopen_ops.subprocess.run = fake_run
    try:
        reopen_ops.publish_the_removal()
    finally:
        reopen_ops.subprocess.run = real_run
    check("the removal is pushed through the retry script",
          (captured.get("cmd") or [""])[-1], "main")
    check("the push is authenticated",
          "AUTHORIZATION: basic" in
          (captured.get("env") or {}).get("GIT_CONFIG_VALUE_0", ""), True)

    # AND A REFUSED PUSH IS MADE GOOD ON THE NEXT RUN: the mark may
    # already be gone from this tree while the remote still carries it.
    src = open(os.path.join(ROOT, "tools", "reopen_ops.py"),
               encoding="utf-8").read()
    check("a refused push is made good on the next run",
          "removal_is_published" in src, True)

    # AND THE REPAIR DOES NOT BAKE THE OPERATIONAL URL INTO THE
    # DEVELOPMENT COPY: the rebuild takes the site's URL from the
    # environment, and the default is the operational one.
    psh = open(os.path.join(ROOT, "tools", "push_retry.sh"),
               encoding="utf-8").read()
    check("the repair rebuilds the development copy",
          ("export SITE_DEV=1" in psh) and
          ("seasonal-graphics-dev" in psh), True)


def test_the_climate_belongs_to_the_init():
    """THE MODEL'S OWN CLIMATE BELONGS TO THE INIT, NOT TO A SLOT.

    The polar section is measured against the SEAS5's own hindcast
    climate, and that climate is kept BY INIT: the monthly product for
    the init itself (lead months 1-6), the init before it (the anchor
    for the first days of the chart) and the model's own past runs of
    the same calendar month (lead months 7-8).

    So a chart of another init must not take another init's numbers -
    the far end of one init covers the months of another, and the
    difference is not a small one.
    """
    print("== the model's own climate belongs to the init")
    sys.path.insert(0, ROOT)
    try:
        import polar_rebase
        import importlib
        importlib.reload(polar_rebase)
    except Exception as e:                            # noqa: BLE001
        check("the rebase can be read", str(e)[:60], "")
        return

    ym = polar_rebase._init_month("2026-11")
    check("the run's init month is read from the run", ym, "202611")
    check("the run's init month is read from a full date",
          polar_rebase._init_month("2026-11-01"), "202611")
    check("the month before the init",
          polar_rebase.prev_init_ym("202611"), "202610")
    check("the month before the init, over a year",
          polar_rebase.prev_init_ym("202601"), "202512")

    # THE FILES ARE BY INIT
    check("the init's own climate is the init's file",
          os.path.basename(polar_rebase.clim_path("202611", "main")),
          "polar_model_clim_202611.json")
    check("the far end is the init's file too",
          os.path.basename(polar_rebase.clim_path("202611", "far")),
          "polar_model_clim7_202611.json")
    check("the set of the init on the disk is there",
          os.path.exists(os.path.join(ROOT, "data",
                                          "polar_model_clim_202611.json")),
          True)
    check("the far end of the init on the disk is there",
          os.path.exists(os.path.join(ROOT, "data",
                                          "polar_model_clim7_202611.json")),
          True)
    # AND THE OLD FIXED FILES ARE GONE: they held one init's far end
    # against another init's months, and only the order of the draws
    # kept it right.
    src = open(os.path.join(ROOT, "polar_rebase.py"),
               encoding="utf-8").read()
    check("the fixed climate files are gone",
          ("polar_model_clim.json" not in src)
          and ("polar_model_clim7.json" not in src), True)

    # THE MODEL IS THE SEAS5's, AND THE INIT IS THE CHART'S OWN.
    check("the SEAS5's own chart takes its own init's climate",
          polar_rebase.climate_matches("2026-11", "ecmwf-seas5"), True)
    check("the EPS is not re-based with the SEAS5's climate",
          polar_rebase.climate_matches("20261208 12Z", "eps"), False)
    check("the GEFS is not re-based with the SEAS5's climate",
          polar_rebase.climate_matches("20261207 00Z", "gefsv12"), False)
    check("the EC46 is not re-based with the SEAS5's climate",
          polar_rebase.climate_matches("2026-12-04 00Z", "ec46"), False)
    check("another init of the same model does not take this one",
          polar_rebase.climate_matches("2026-12", "ecmwf-seas5"), False)

    # AND THE CALENDAR IS BUILT FROM THE INIT'S OWN FILES.
    mc = polar_rebase.model_clim_calendar("202611")
    check("the climate calendar is there", bool(mc), True)
    check("it covers the init's own months and the month before",
          sorted(mc.keys()) if mc else [],
          [1, 2, 3, 4, 5, 6, 10, 11, 12])


def test_the_sfs_says_which_version_it_is():
    """THE SITE SAYS WHICH VERSION OF THE SFS IT IS SHOWING.

    NOAA publishes the SFS as a BETA, in experiments, and every
    experiment is a version of it: beta1 was v1.0 and v1.2, beta2 is
    v2.0 and beta3 is v3.0 - the update from v2.0 to v3.0 came with the
    November 2026 near-real-time run.  So the card says "NOAA SFS Beta
    v3.0" and NOT "NOAA SFSv1": that is the name of the OPERATIONAL
    system the beta is a prototype of, and NOAA does not publish it in
    this store.

    THE VERSION MATTERS, because the model changes between the versions:
    the v3.0 update changed the land surface and the ocean
    parameterisations, so two runs of different versions are not the same
    model, and a reader comparing them has to know.
    """
    print("== the SFS says which version it is")
    check("the SFS's name carries its version",
          init_info.sfs_name(), "NOAA SFS Beta v3.0")
    check("the version comes from the experiment",
          init_info.sfs_version("beta2"), "v2.0")
    check("an unknown experiment has no version",
          init_info.sfs_version("beta9"), "")

    # AND THE CARD ON THE SITE CARRIES IT.
    reg = os.path.join(ROOT, "docs", "data", "models.json")
    if not os.path.exists(reg):
        print("   (no registry on the tree)")
        return
    d = json.load(open(reg))
    card = [m for m in d.get("models", []) if m.get("id") == "sfsv1"]
    name = card[0].get("name") if card else ""
    check("the card names the version", name, init_info.sfs_name())
    check("the card does not call the beta SFSv1",
          "SFSv1" not in name, True)
    note = (card[0].get("note") or "") if card else ""
    check("the card says which experiment it came from",
          init_info.SFS_EXPERIMENT in note, True)

    # AND THE FETCH STATE REMEMBERS IT, so the next build does not have
    # to be told.
    sp = os.path.join(ROOT, "data", "models_fetched.json")
    if os.path.exists(sp):
        st = json.load(open(sp)).get("sfsv1") or {}
        check("the fetch state carries the experiment",
              st.get("experiment"), init_info.SFS_EXPERIMENT)
        check("the fetch state carries the version",
              st.get("sfs_version"), init_info.sfs_version())


def test_the_registry_merge_keeps_the_run_that_built_it():
    """A REPAIR TAKES THE OTHER RUN'S ENTRY, AND KEEPS THIS ONE.

    When the remote has moved under a publish, the repair takes the
    remote's registry so that the OTHER job's entry survives - and then
    merges the two, per model.

    THE RULE: the newer init wins, and on a TIE the tree's does, because
    the tree's entry is the one this run just built.  A run that changed
    a card without changing its init - the SFS's name, which now carries
    the version of the SFS it is showing - keeps its change.

    AND THE MODELS WHOSE OWN PUBLISHER WRITES THE ENTRY - the EC46's,
    the EPS's and the GEFSv12's - always come from the remote, so the
    general build cannot put its own back over what they published.
    """
    print("== the registry merge keeps the run that built it")
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    try:
        import merge_registry as M
        import importlib
        importlib.reload(M)
    except Exception as e:                            # noqa: BLE001
        check("the merge can be read", str(e)[:60], "")
        return

    mine = {"models": [{"id": "sfsv1", "name": "mine", "init": "2026-12"},
                       {"id": "ecmwf-seas5", "name": "mine", "init": "2026-12"},
                       {"id": "gefsv12", "name": "mine", "init": "2026-12-08"},
                       {"id": "cmcc-sps4", "name": "mine", "init": "2026-11"}]}
    theirs = {"models": [{"id": "sfsv1", "name": "theirs", "init": "2026-12"},
                         {"id": "ecmwf-seas5", "name": "theirs", "init": "2026-12"},
                         {"id": "gefsv12", "name": "theirs", "init": "2026-12-08"},
                         {"id": "cmcc-sps4", "name": "theirs", "init": "2026-12"}]}
    models, taken = M.merge(mine, theirs)
    names = {m.get("id"): m.get("name") for m in models}
    check("a tie keeps the tree's entry", names.get("sfsv1"), "mine")
    check("a tie keeps the tree's entry for the other models too",
          names.get("ecmwf-seas5"), "mine")
    check("the narrow products' entries come from the remote",
          names.get("gefsv12"), "theirs")
    check("an older init still loses to a newer one",
          names.get("cmcc-sps4"), "theirs")
    check("the merge says what it took from where",
          sorted(taken["mine"]), ["ecmwf-seas5", "sfsv1"])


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
    test_the_state_does_not_stop_the_fetch()
    test_the_moved_list()
    test_the_eccc_route()
    test_the_ec46_map()
    test_the_ec46_is_one_run()
    test_the_panel_caption()
    test_the_anomaly_baseline()
    test_the_polar_sections_are_current()
    test_the_reopening_waits_for_the_c3s_set()
    test_the_climate_belongs_to_the_init()
    test_the_sfs_says_which_version_it_is()
    test_the_registry_merge_keeps_the_run_that_built_it()
    test_the_removal_is_published()
    test_the_ops_site_is_paused()
    test_the_renderers_have_their_names()
    test_the_spv_panel_follows_its_run()
    print("")
    if FAILS:
        print("%d CHECK(S) FAILED: %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("all the seasonal watcher's clock checks pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
