"""Which init is every model actually on, in every product?

The site must never show a chart whose label disagrees with its data, and
the December release has to move every model together rather than one at
a time.  This reads the init out of the files themselves - the npz
metadata, the GRIB dates, the plume json - and compares them with the
registry that is published.

Run it with --gate to make it a publish gate: it then exits non-zero
when the state is not coherent enough to publish.

    python3 audit_inits.py            # the report
    python3 audit_inits.py --gate     # the report, and a verdict for publishing
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
MDIR = os.path.join(DATA, "models")
DOCS = os.path.join(HERE, "docs")

sys.path.insert(0, HERE)
import init_info                                            # noqa: E402

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
          "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}


def npz_init(path):
    """The init recorded in an npz file's metadata."""
    try:
        import numpy as np
        d = np.load(path, allow_pickle=True)
        meta = d["meta"] if "meta" in d.files else None
        if meta is None:
            return None
        if isinstance(meta, np.ndarray):
            meta = meta.item()
        if isinstance(meta, bytes):
            meta = meta.decode()
        if isinstance(meta, str):
            meta = json.loads(meta)
        return meta.get("init")
    except Exception:
        return None


def grib_init(path):
    """The init a GRIB file belongs to, from its first record.

    Both the monthly wind and the monthly SST are averages over the lead
    month, and the archive stamps them at the end of that month.  The
    lead month 1 of a seasonal run is the init month itself, so the init
    is the month before the first valid date.
    """
    try:
        import eccodes
        from datetime import datetime as _dt, timedelta as _td
        with open(path, "rb") as f:
            gid = eccodes.codes_grib_new_from_file(f)
            if gid is None:
                return None
            step = int(eccodes.codes_get(gid, "step"))
            dd = int(eccodes.codes_get(gid, "dataDate"))
            d0 = _dt(dd // 10000, (dd // 100) % 100, dd % 100)
            m = (d0 + _td(hours=step)) - _td(days=1)
            return "%04d-%02d" % (m.year, m.month)
    except Exception:
        return None


def json_init(path):
    try:
        return json.load(open(path)).get("init")
    except Exception:
        return None


def products(tag):
    """The init every product of a model is on."""
    d = os.path.join(MDIR, tag)
    out = {}
    if not os.path.isdir(d):
        return out
    p = os.path.join(d, "snowfall_monthly.npz")
    if os.path.exists(p):
        out["snowfall"] = npz_init(p)
    # THE GRIB IS A PRODUCT TOO.
    #
    # The C3S centres' panels are drawn from the GRIB - the npz is only
    # written for the models that arrive as one (the NOAA systems, the
    # ECCC's own release, the SEAS5 carried over) - so without this the
    # audit could not see which init a centre's snowfall was on, and a
    # card with December panels beside a November 10 hPa panel would
    # look coherent.  The two readings agree where both are there.
    p = os.path.join(d, "snowfall_monthly.grib")
    if os.path.exists(p):
        out["snowfall grib"] = grib_init(p)
    p = os.path.join(d, "snowfall_hindcast.npz")
    if os.path.exists(p):
        out["snowfall clim"] = npz_init(p)
    p = os.path.join(d, "snowfall_ext.npz")
    if os.path.exists(p):
        out["snowfall ext"] = npz_init(p)
    p = os.path.join(d, "sst_monthly.grib")
    if os.path.exists(p):
        out["sst"] = grib_init(p)
    p = os.path.join(d, "u10_monthly.grib")
    if os.path.exists(p):
        out["u10"] = grib_init(p)
    p = os.path.join(d, "u10_daily.npz")
    if os.path.exists(p):
        out["u10 daily"] = npz_init(p)
    p = os.path.join(d, "enso.json")
    if os.path.exists(p):
        out["enso"] = json_init(p)
    return out


def c3s_centres(inits):
    """The centres in the C3S multi-model mean, with their init.

    The list comes from the multi-model's own membership file, so the
    pooled ECCC card (canSIPS) is counted once and the two systems it is
    built from are not counted twice.
    """
    # THE CANONICAL LIST, not the file.  The file on disk records what
    # went into the LAST drawing, and after a rebuild that can be one
    # centre - the gate would then watch one centre and let a mixed
    # December through.  (The file is still written; it is the record of
    # the graphic, not the list the gate reads.)
    for tag in init_info.MULTI_MODEL:
        if tag in inits:
            yield tag, inits[tag]


def seas5_clim_init():
    """The init of the SEAS5's model-climate anchors on disk.

    The 10 hPa panel is drawn with the run's own daily members and the
    model's own climate curve.  The climate anchors are read from the
    file of the SAME init, because the curve is what the run is read
    against - and the anchors of an older init are a curve for the
    wrong months.
    """
    best = None
    try:
        for fn in sorted(os.listdir(DATA)):
            if fn.startswith("seas5_") and fn.endswith("_clim.npz"):
                t = fn[len("seas5_"):-len("_clim.npz")]
                if len(t) == 6 and (best is None or t > best):
                    best = t
    except OSError:
        return None
    return ("%s-%s" % (best[:4], best[4:6])) if best else None


def seas5_daily_init():
    """The init of the SEAS5's daily 12Z series on disk.

    It is the SPV chart's data and the one daily series that is
    COMMITTED, so it is the one whose staleness can be seen.  The panel
    is drawn with the MODEL's init on the time axis and this series for
    the data, so a stale one carries the new run's dates over the old
    run's values.
    """
    best = None
    try:
        for fn in sorted(os.listdir(DATA)):
            if fn.startswith("seas5_") and fn.endswith("_daily.npz"):
                t = fn[len("seas5_"):-len("_daily.npz")]
                if len(t) == 6 and (best is None or t > best):
                    best = t
    except OSError:
        return None
    return ("%s-%s" % (best[:4], best[4:6])) if best else None


def main():
    gate = "--gate" in sys.argv
    allow_mixed = "--allow-mixed" in sys.argv
    st = init_info.state()

    models = {}
    for tag in sorted(os.listdir(MDIR)) if os.path.isdir(MDIR) else []:
        if not os.path.isdir(os.path.join(MDIR, tag)):
            continue
        models[tag] = products(tag)

    # THE TWO ECCC SOURCES ARE NOT CARDS.
    #
    # They are the systems the archive's pooled canSIPS is built from,
    # and the site shows the POOLED member (the mean's ECCC member) and
    # the ECCC's own card.  Neither of those is the source: a source
    # whose own fields have moved on ahead of the others is a fact about
    # the archive, not a fault on the site - and the pooled member, which
    # IS what the site shows, is checked in its own right.
    #
    # Before this was said, the ECCC's December wind - which arrived
    # before its December snowfall - stopped the whole site from going
    # out, for a card that nobody sees.
    for tag in init_info.POOLED_SOURCES:
        models.pop(tag, None)

    # the registry that is published
    reg = {}
    reg_note = {}
    reg_held = {}
    rp = os.path.join(DOCS, "data", "models_public.json")
    if os.path.exists(rp):
        try:
            for m in json.load(open(rp)).get("models", []):
                reg[m.get("id")] = m.get("init")
                reg_note[m.get("id")] = m.get("note") or ""
                reg_held[m.get("id")] = bool(m.get("held"))
        except Exception:
            pass

    print("the init each product is on")
    print("%-22s %-14s %-14s %-14s %s" % ("model", "state", "registry", "products",
                                          "verdict"))
    problems = []
    # THINGS THAT ARE WORTH SAYING BUT DO NOT STOP THE SITE.  A missing
    # curve, a series that is a day behind: the site goes out and says
    # so, rather than staying a week old because one product is late.
    warnings = []
    for tag, prods in models.items():
        pub = reg.get(tag)
        vals = [v for v in prods.values() if v]
        uniq = sorted(set(vals))
        own = st.get(tag, {}).get("init")
        held = reg_held.get(tag)
        verdict = "ok"
        if uniq and len(uniq) > 1:
            # A CARD THAT IS DELIBERATELY HELD.
            #
            # A model whose monthly fields have moved on and whose series
            # have not would show two months at once, so the card is held
            # at the published init until the rest arrives.  That is the
            # registry's decision and it is a GOOD one: the card is whole,
            # it says which init it is on, and it says why it is waiting.
            # It is not a reason to stop the site going out - the other
            # cards, and the plumes, and the panels, are all current.
            if held:
                verdict = "HELD at %s (its own products are on %s)" % (
                    pub, ",".join(uniq))
                warnings.append("%s: the card is held at %s - its own products "
                                "are on %s" % (tag, pub, ",".join(uniq)))
            else:
                verdict = "MIXED PRODUCTS %s" % uniq
                problems.append("%s: its own products are on different inits %s"
                                % (tag, uniq))
        if pub and uniq and pub not in uniq:
            verdict = "MISLABELLED (the registry says %s, the data says %s)" % (
                pub, ",".join(uniq))
            problems.append("%s: the registry says %s but the data is on %s"
                            % (tag, pub, ",".join(uniq)))
        if pub and own and pub != own:
            if held:
                verdict = "HELD at %s (the state is on %s)" % (pub, own)
                warnings.append("%s: the state says %s and the card is held at "
                                "%s" % (tag, own, pub))
            else:
                verdict = "THE STATE AND THE REGISTRY DISAGREE (%s vs %s)" % (
                    own, pub)
                problems.append("%s: the state says %s but the registry says %s"
                                % (tag, own, pub))
        if not pub:
            verdict = "not published"
        else:
            # the date written in the card has to be the model's own init:
            # the notes used to carry the init that was current when they
            # were written, so a card could claim an October init months
            # after the model had moved on
            m = re.search(r"init (\d{1,2}) ([A-Z][a-z]{2,8}) (\d{4})",
                          reg_note.get(tag, ""))
            if m and own:
                mm = MONTHS.get(m.group(2)[:3].lower())
                if not mm:
                    continue
                said = "%s-%02d" % (m.group(3), mm)
                # ECCC's own canSIPS carries the DAY its members were
                # initialized on, and the card quotes that day.
                if len(own) > 7:
                    said = "%s-%02d" % (said, int(m.group(1)))
                if said != own:
                    if held:
                        verdict = "HELD at %s (the card says %s)" % (pub, said)
                        warnings.append("%s: the card is held at %s" % (tag, said))
                    else:
                        verdict = "THE CARD SAYS %s (the model is on %s)" % (said, own)
                        problems.append("%s: the card says the %s init but the "
                                        "model is on the %s init"
                                        % (tag, said, own))
        print("%-22s %-14s %-14s %-14s %s"
              % (tag, own or "-", pub or "-", ",".join(uniq) or "-", verdict))

    # the C3S centres that go into the multi-model mean
    c3s = list(c3s_centres({t: st.get(t, {}).get("init")
                            for t in set(list(init_info.CENTRES) +
                                         list(st)) if st.get(t, {}).get("init")}))
    print()
    print("the C3S centres in the multi-model mean")
    for tag, init in c3s:
        print("   %-20s %s" % (tag, init))
    inits = sorted({i for _, i in c3s})
    if len(inits) > 1:
        # THE MEMBERS ARE ON TWO INITS - AND THAT IS NOT A FAULT.
        #
        # Every system is released on its own clock: the ECMWF's
        # seasonal init on the 6th, the archive's other centres on the
        # 10th, the ECCC's own canSIPS on the 1st, the CFSv2 on the 1st
        # and the SFSv1 on the 6th.  So the cards are NOT all on the
        # same day, and they are not supposed to be.
        #
        # What the owner's December risk was about is a MIXED MEAN: the
        # mean is the average of its six members, so a mean drawn from
        # members on two inits is an average of two months.  The
        # renderer refuses to draw it from a mixed set, and what it WAS
        # drawn from is checked below.
        print("   the members are on %s - the mean holds at %s until they "
              "agree" % (", ".join(inits), st.get("c3s-multi", {}).get("init")))
    elif inits:
        print("   all on %s" % inits[0])

    # THE MEAN: what it was drawn from, and what its card says.
    mm = {}
    mp = os.path.join(DATA, "multi_members.json")
    if os.path.exists(mp):
        try:
            mm = json.load(open(mp))
        except Exception:
            mm = {}
    mean_init = st.get("c3s-multi", {}).get("init")
    drawn = mm.get("init")
    if drawn and mean_init and drawn != mean_init:
        msg = ("the mean was drawn at the %s init but its card says %s"
               % (drawn, mean_init))
        print("   " + msg)
        problems.append(msg)
    mi = mm.get("member_inits") or {}
    mixed_drawn = sorted(set(v for v in mi.values() if v))
    if len(mixed_drawn) > 1:
        msg = ("the mean was drawn from members on different inits %s"
               % mixed_drawn)
        print("   " + msg)
        problems.append(msg)
    if mean_init:
        # THE MEAN CANNOT BE AHEAD OF A MEMBER.
        ahead = [t for t, i in c3s if i and i < mean_init]
        if ahead:
            msg = ("the mean is on %s but %s %s on an older init"
                   % (mean_init, ", ".join(ahead),
                      "is" if len(ahead) == 1 else "are"))
            print("   " + msg)
            problems.append(msg)
    if mean_init and drawn == mean_init:
        print("   the mean is on %s, drawn from members on one init"
              % mean_init)

    # THE SEAS5'S DAILY SERIES IS THE SPV PANEL'S DATA.
    #
    # The panel is drawn with the MODEL's init on the time axis and the
    # daily series for the values, so a daily series from another month
    # is a chart with the new run's dates over the old run's numbers.
    # The daily series of the 10 hPa centres is a working-tree file and
    # is not in git, so it cannot be checked from a fresh clone - but the
    # SEAS5's is committed, and this is the check that sees a centre
    # whose monthly fields have moved on and whose daily series has not.
    ec = st.get("ecmwf-seas5", {}).get("init")
    sd = seas5_daily_init()
    if ec and sd and sd != ec:
        msg = ("the SEAS5 daily series is the %s init but the model is on "
               "%s - the polar panel would be drawn from two months"
               % (sd, ec))
        print(msg)
        problems.append(msg)
    elif ec and sd:
        print("   the SEAS5 daily series is on %s, with the model" % sd)

    # THE SEAS5'S MODEL-CLIMINE ANCHORS.
    #
    # The 10 hPa panel is drawn with the run's own members AND the
    # model's own climate curve, and the curve is read from the file of
    # the run's own init.  A panel drawn against another month's
    # anchors is a chart that is quietly wrong: it looks ordinary, and
    # nothing on it says which month the curve belongs to.
    #
    # A MISSING CURVE IS NOT A WRONG CHART.  The renderer refuses an
    # anchor file of another month and draws the panel without the
    # curve instead, so what goes out is incomplete rather than
    # false - and an incomplete chart that is right about what it
    # shows is better than no site at all.  It is reported here, and it
    # does not stop the publish.
    sc = seas5_clim_init()
    if ec and sc and sc != ec:
        print("   the SEAS5 model-climate anchors are the %s init and the "
              "model is on %s - the 10 hPa panel is drawn without the "
              "model's own climate curve (the anchors of another month are "
              "never used)" % (sc, ec))
        warnings.append("the SEAS5 model-climate anchors are the %s init and "
                        "the model is on %s" % (sc, ec))
    elif ec and sc:
        print("   the SEAS5 model-climate anchors are on %s, with the model" % sc)
    elif ec and not sc:
        print("   the SEAS5 model-climate anchors are not on disk - the 10 "
              "hPa panel is drawn without the model's own climate curve")
        warnings.append("the SEAS5 model-climate anchors are not on disk")

    print()
    # A chart must not run past its own model's end.  The ERA5 climatology
    # layer is a whole year long, so without the cap a chart carries a
    # month of climatology past the end of the run and the reader sees the
    # run still going when it has stopped.  The record is written by
    # plot_spv.py while it draws.
    axp = os.path.join(DATA, "spv_axis_ends.json")
    if os.path.exists(axp):
        try:
            ax = json.load(open(axp))
        except Exception:
            ax = {}
        bad = [(k, v) for k, v in sorted(ax.items())
               if float(v.get("over_days") or 0) > 1.5]
        if bad:
            print("the charts that run past their own model's end")
            for k, v in bad:
                msg = ("%s: the axis ends %s but the model's own last day is %s"
                       % (k, v.get("axis_end"), v.get("model_end")))
                print("   " + msg)
                problems.append(msg)
        else:
            print("every chart ends with its own model's run")

    if warnings:
        print()
        print("NOTED, NOT BLOCKING")
        for w in warnings:
            print("   - " + w)

    print()
    if problems:
        print("NOT COHERENT")
        for p in problems:
            print("   - " + p)
        if gate and not allow_mixed:
            print("   the publish is blocked")
            return 1
        if gate:
            # THE ESCAPE HATCH, WHICH USED TO DO NOTHING.
            #
            # The flag was checked AFTER the block was returned, so a
            # publish that was allowed on purpose was still blocked - the
            # one thing the flag was for could not happen.
            print("   (a mixed state was allowed on purpose - the publish "
                  "goes out)")
    else:
        print("COHERENT")
    return 0


if __name__ == "__main__":
    sys.exit(main())
