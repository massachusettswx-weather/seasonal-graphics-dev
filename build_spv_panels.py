"""Render the 10 hPa SPV panels for every seasonal model we have u10 for.

Two data paths:

  * DAILY - the C3S *original* (subdaily) product carries every ensemble member
    at 12-hourly resolution.  This is the path used for every centre now, and
    it is what makes the chart look like the ECMWF one: daily member traces,
    daily ensemble mean, daily ERA5 climatology.
  * MONTHLY - the fallback, one value per lead month.

The u10 files differ between centres, so the monthly reader groups the GRIB
records by their VALID DATE (dataDate + step) rather than by the step alone:
UKMO packs 60 members per lead month with a different step for each member
(the perturbed members are initialised on different days), and grouping by
valid date handles that and gives the true member count.

Model values are plotted on the calendar day they belong to (the 12Z state of
that date), so the model trace and the ERA5 climatology line - which is also a
12Z value - sit on exactly the same x positions.

usage: python3 build_spv_panels.py
"""
import glob
import os, sys, json, collections, calendar, shutil
import numpy as np
from datetime import datetime, timedelta, date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from plot_spv import render_spv, load_era5   # noqa: E402
from ecmwf_credit import credit_for           # noqa: E402
import init_info                             # noqa: E402
from u10_daily import load_npz               # noqa: E402

DATA = os.path.join(HERE, "data")
OUT = os.path.join(HERE, "output")
MDIR = os.path.join(DATA, "models")
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def zonal_mean(v, lats):
    w = np.cos(np.deg2rad(lats))[:, None]
    return float((v * w).sum() / w.sum())


def point_mean(v, lats, lat0):
    m = np.abs(lats - lat0) <= 0.5
    return float(v[m, :].mean()) if m.any() else np.nan


def read_u10(path):
    """-> {valid_date: [(s60, sNH), ...]} plus the member count."""
    import eccodes
    by_date = collections.defaultdict(list)
    with open(path, "rb") as f:
        while True:
            try:
                gid = eccodes.codes_grib_new_from_file(f)
            except Exception:
                break
            if gid is None:
                break
            try:
                dd = int(eccodes.codes_get(gid, "dataDate"))
                st = int(eccodes.codes_get(gid, "step"))
                la = np.asarray(eccodes.codes_get_array(gid, "latitudes"), float)
                lo = np.asarray(eccodes.codes_get_array(gid, "longitudes"), float)
                v = np.asarray(eccodes.codes_get_array(gid, "values"), float)
                lats = np.unique(la)[::-1]
                lons = np.unique(lo)
                v = v.reshape(len(lats), len(lons))
                d = date(dd // 10000, (dd // 100) % 100, dd % 100) + timedelta(hours=st)
                by_date[d].append((point_mean(v, lats, 60.0), zonal_mean(v, lats)))
            except Exception:
                pass
            eccodes.codes_release(gid)
    return by_date


def grid_res(path):
    """The model's source grid resolution in degrees, from its u10 GRIB."""
    import eccodes
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "rb") as f:
            gid = eccodes.codes_grib_new_from_file(f)
            if gid is None:
                return ""
            try:
                la = np.unique(np.asarray(eccodes.codes_get_array(gid, "latitudes"), float))
                lo = np.unique(np.asarray(eccodes.codes_get_array(gid, "longitudes"), float))
                lo = np.where(lo > 180, lo - 360, lo)
                lo = np.sort(lo)
                dy = abs(la[1] - la[0])
                dx = abs(lo[1] - lo[0])
                return "%g° × %g°" % (round(dx, 3), round(dy, 3))
            finally:
                eccodes.codes_release(gid)
    except Exception:
        return ""


def month_table(times, ens, era, same_days=False):
    """Lead-month means: model ensemble mean vs the ERA5 climatology.

    same_days=True  - the model has a value for every day, so compare against
                      the ERA5 mean over exactly those days.
    same_days=False - the model's value for a lead month is the whole-month
                      mean, so it must be compared against the full calendar
                      month of ERA5, not the days that happen to be in the
                      clipped window.
    """
    emap = {t.date(): v for t, v in zip(era["t"], era["mean"])}
    buckets = collections.defaultdict(list)
    ebuck = collections.defaultdict(list)
    for t, e in zip(times, ens):
        buckets[(t.year, t.month)].append(float(e))
        if t.date() in emap:
            ebuck[(t.year, t.month)].append(emap[t.date()])
    rows = []
    for key in sorted(buckets):
        ev = ebuck.get(key)
        if not same_days:
            # full calendar month of ERA5
            yy, mm = key
            sel = [v for t, v in zip(era["t"], era["mean"])
                   if t.year == yy and t.month == mm]
            ev = sel or None
        rows.append(["%s %d" % (MONTHS[key[1] - 1], key[0]),
                     "%.1f" % float(np.nanmean(buckets[key])),
                     "%.1f" % (float(np.nanmean(ev)) if ev else float("nan"))])
    return {"head": ["Model ens. mean (m/s)", "ERA5 clim. (m/s)"], "rows": rows}


# The BoM's sub-daily product is stored at 24-hour steps, not 12-hour ones
# (a request for its 12- or 36-hour lead comes back as MarsNoDataError), so
# its chart must not claim 12-hour steps.
STEP_NOTE = {"bom-access-s2": "24-hour"}


def render_daily(tag, name, init, times, m60, mnh, daily_label, src=""):
    """Draw the 60N and NH panels from a daily member matrix."""
    # A lead month the run only covered for a couple of days is not a lead
    # month: the ECCC's run ends two days into June, and calling that eight
    # lead months would overstate what the chart shows.  The count is of
    # whole months, and the end date is given so the reader can see exactly
    # how far the run goes.
    from collections import Counter as _C
    _cnt = _C((t.year, t.month) for t in times)
    nlead = sum(1 for k, v in _cnt.items() if v >= 20)
    last = times[-1]
    wtag = init_info.WIND_SOURCE.get(tag, tag)
    res = grid_res(os.path.join(MDIR, wtag, "u10_monthly.grib"))
    resnote = (" · %s grid" % res) if res else ""
    for dom, mat, key in (("60", m60, "60N"), ("NH", mnh, "NH")):
        era = load_era5(dom, int(init[:4]))
        label = "60°N" if dom == "60" else "Northern Hemisphere"
        fn = os.path.join(OUT, "SPV_%s_%s.png" % (tag, key))
        render_spv(mat, times, name, fn, domain=dom, era5=era, model_clim=None,
                   n_members=mat.shape[0], credit=credit_for(tag),
                   x_end=last,
                   subtitle="Run init 01 %s %d · %d daily %s steps (%d members)%s%s"
                            " · lead months 1–%d (through %d %s %d) · "
                            "ERA5 climatology 1991–2020"
                            % (MONTHS[int(init[-2:]) - 1], int(init[:4]), len(times),
                               STEP_NOTE.get(tag, "12-hour"), mat.shape[0], resnote,
                               src,
                               nlead, last.day, MONTHS[last.month - 1], last.year),
                   footer=("Data: %s seasonal forecast (the C3S archive's "
                           "release of the same two systems) · ERA5 climatology "
                           "1991–2020" % name) if src else
                          ("Data: %s seasonal forecast (CDS) · ERA5 climatology "
                           "1991–2020" % name),
                   title="%s · 10 hPa · %s Zonal-Mean Zonal Wind (m/s)"
                         % (name, label))
        json.dump(month_table(times, np.nanmean(mat, axis=0), era, same_days=True),
                  open(os.path.join(OUT, "SPV_%s_%s_table.json" % (tag, key)), "w"),
                  indent=1)
        print("wrote %s  (daily, %d members, %d days)" % (fn, mat.shape[0], len(times)))


def seas5_daily_file(kind="daily", want=None):
    """The SEAS5 file on disk for a kind of series.

    The file is named for its init (seas5_202611_daily.npz), so the
    December run is found by looking for the newest one rather than by
    having the name written into this script.

    WITH A WANT: the file of THAT init, if it is on disk.  The model's
    own climate anchors have to belong to the same run as the chart they
    are drawn against - a December chart over the November model-climate
    curve is the staleness the owner complained about, and it is
    invisible, because the chart looks perfectly ordinary.
    """
    best = None
    for p in glob.glob(os.path.join(DATA, "seas5_*_%s.npz" % kind)):
        tag = os.path.basename(p)[len("seas5_"):-len("_%s.npz" % kind)]
        if best is None or tag > best[0]:
            best = (tag, p)
    if want:
        wt = str(want).replace("-", "")
        for p in glob.glob(os.path.join(DATA, "seas5_*_%s.npz" % kind)):
            tag = os.path.basename(p)[len("seas5_"):-len("_%s.npz" % kind)]
            if tag == wt:
                return (tag, p)
    return best


def clim_label(init):
    """'ECMWF model-climate mean (init Dec 2026)' for an init.

    The label used to be typed in as "init Nov" and never moved: the
    chart said November while the run was December.
    """
    mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug",
           "Sep", "Oct", "Nov", "Dec"]
    s = str(init or "")
    try:
        m = int(s[5:7])
        y = s[:4]
    except (ValueError, IndexError):
        return "ECMWF model-climate mean"
    if not 1 <= m <= 12:
        return "ECMWF model-climate mean"
    return "ECMWF model-climate mean (init %s %s)" % (mon[m - 1], y)


def build_ecmwf_daily(name, init):
    """The ECMWF run has daily 12Z members -> the full daily SPV chart."""
    from plot_spv import model_climate_curve
    got = seas5_daily_file("daily")
    if not got:
        print("  no SEAS5 daily series on disk")
        return
    if got[0] != init.replace("-", ""):
        print("  the SEAS5 daily series is the %s init, the model is on %s"
              % (got[0], init))
    d = np.load(got[1])
    steps = d["steps"]
    init_dt = datetime(int(init[:4]), int(init[-2:]), 1)
    times = [init_dt + timedelta(hours=int(s)) for s in steps]
    # THE CLIMATE ANCHORS OF THIS RUN.  The file of the run itself, not
    # the newest one on disk: a chart drawn with another month's
    # model-climate curve is a chart that is quietly wrong.
    clim_got = seas5_daily_file("clim", want=init)
    if clim_got and clim_got[0] != init.replace("-", ""):
        print("  the model-climate anchors are the %s init, the model is on "
              "%s" % (clim_got[0], init))
    clim = np.load(clim_got[1]) if clim_got else None
    if clim is None:
        print("  no model-climate anchors on disk - the model-climate curve "
              "is left out of the chart")
    p7 = os.path.join(DATA, "model_clim_m7_month%02d.npz" % int(init[-2:]))
    m7 = np.load(p7) if os.path.exists(p7) else None
    for dom, key in (("60", "60N"), ("NH", "NH")):
        mem = d["members60"] if dom == "60" else d["members_nh"]
        era = load_era5(dom, int(init[:4]))
        mc = None
        if clim is not None:
            mcv = clim["clim60"] if dom == "60" else clim["clim_nh"]
            m7v = None
            if m7 is not None:
                m7v = m7["clim60"] if dom == "60" else m7["clim_nh"]
            mc = model_climate_curve(int(init[:4]), int(init[-2:]), mcv, m7v)
        label = "60°N" if dom == "60" else "Northern Hemisphere"
        fn = os.path.join(OUT, "SPV_ecmwf-seas5_%s.png" % key)
        last = times[-1]
        render_spv(mem, times, name, fn, domain=dom, era5=era, model_clim=mc,
                   model_clim_label=clim_label(init),
                   credit=credit_for("ecmwf-seas5"),
                   n_members=mem.shape[0],
                   x_end=last,
                   subtitle="Run init 01 %s %d · %d daily 12Z steps (%d members)%s"
                            " · lead months 1–%d (through %d %s %d) · "
                            "ERA5 climatology 1991–2020"
                            % (MONTHS[int(init[-2:]) - 1], int(init[:4]), len(times),
                               mem.shape[0],
                               (" · %s grid" % grid_res(
                                   os.path.join(MDIR, "ecmwf-seas5",
                                                "u10_monthly.grib")))
                               if os.path.exists(os.path.join(MDIR, "ecmwf-seas5",
                                                             "u10_monthly.grib")) else "",
                               len({(t.year, t.month) for t in times}),
                               last.day, MONTHS[last.month - 1], last.year),
                   # THE FOOTER SAYS WHAT IS ON THE CHART.  It used to
                   # claim the lead-month-7 model climate whatever was
                   # on the chart: a run whose own anchors are not here
                   # yet was drawn with no curve, and the footer said
                   # there was one.  A note that is not true is worse
                   # than no note.
                   footer=("Data: ECMWF seasonal forecast (CDS) · ERA5 climatology "
                           "1991–2020"
                           + (" · lead month 7 model climate reconstructed from "
                              "the model's own past runs" if m7 is not None else "")
                           + (" · model climate mean (HCMEAN) of this run"
                              if clim is not None else
                              " · no model climate curve for this run yet")),
                   title="%s · 10 hPa · %s Zonal-Mean Zonal Wind (m/s)" % (name, label))
        json.dump(month_table(times, np.nanmean(mem, axis=0), era, same_days=True),
                  open(os.path.join(OUT, "SPV_ecmwf-seas5_%s_table.json" % key), "w"),
                  indent=1)
        print("wrote %s (daily, %d members)" % (fn, mem.shape[0]))


def main():
    fp = os.path.join(DATA, "models_fetched.json")
    state = json.load(open(fp)) if os.path.exists(fp) else {}

    for tag, meta in sorted(state.items()):
        if tag in POOLED_INTO:
            # pooled into the official canSIPS ensemble - its own wind chart
            # is not published
            continue
        if tag in init_info.MEMBER_ONLY:
            # a member of the multi-model mean, not a card: its wind is
            # drawn on the CARD's panel, so a panel here would be a second
            # ECCC chart on the site
            continue
        name = meta.get("name", tag)
        init = meta.get("init") or init_info.recorded_init(tag)
        try:
            build_one(tag, name, init)
        except Exception as e:
            # one bad download must not stop the other centres from rendering
            print("!! %s failed: %s" % (tag, str(e)[:300]), flush=True)


# The two ECCC systems are shown on the site as the official canSIPS
# multi-model ensemble, so they are not rendered on their own.  The list
# itself is written down once, in init_info, so that the membership
# cannot drift between the renderers.
POOLED_INTO = init_info.POOLED_INTO

KIND_FILE = os.path.join(DATA, "spv_panel_kind.json")

# THE ASSETS FOLDER - where the published panels are.
#
# The panel that is ON the site lives in docs/assets/spv, and it is the
# one that is kept when the working file behind it is gone: a published
# chart is not taken down because a working file is missing.
ASSETS = os.path.join(HERE, "docs", "assets")


# WHAT IS PUBLISHED FOR A CENTRE.
#
# Not only a picture: a KIND (a daily series or a monthly one) and an
# INIT (the run the chart was drawn from).  Both are written when the
# panel is drawn, so the next render knows whether the chart on the site
# is a daily one - and so the card can say which run it is showing while
# the new one is still queued at the archive.
def panel_info(tag):
    """-> {"kind": "daily"|"monthly", "init": ..., "members": ..., "days": ...}"""
    if os.path.exists(KIND_FILE):
        try:
            v = json.load(open(KIND_FILE)).get(tag)
            if isinstance(v, dict):
                return v
            if v:
                return {"kind": v}
        except Exception:
            pass
    return {}


def panel_kind(tag):
    """-> "daily" or "monthly" for the panel that is published for a centre."""
    return panel_info(tag).get("kind")


def set_panel_info(tag, kind, **kw):
    try:
        d = json.load(open(KIND_FILE)) if os.path.exists(KIND_FILE) else {}
    except Exception:
        d = {}
    if not isinstance(d, dict):
        d = {}
    info = d.get(tag)
    if not isinstance(info, dict):
        info = {"kind": info} if info else {}
    info["kind"] = kind
    info.update(kw)
    d[tag] = info
    json.dump(d, open(KIND_FILE, "w"), indent=1)


def set_panel_kind(tag, kind):
    set_panel_info(tag, kind)


def series_complete(tag, ndays):
    """-> True when a daily series covers the centre's own whole run.

    A PARTIAL RUN NEVER REPLACES A COMPLETE SERIES.  The daily series
    arrives in chunks, so a centre whose new series has one chunk of
    three on disk has a chart of a third of its run - and that must not
    be published in place of the complete series that is already there.

    The archive serves the system's own run length, which for some
    systems is a few days short of the window that was asked for, so a
    small slack is allowed.
    """
    want = init_info.DAILY_DAYS.get(tag)
    if not want:
        return True
    return ndays >= want - init_info.DAILY_SLACK


def keep_published_panel(tag):
    """Put the published daily panel back into the working tree.

    The working copy is what the site is built from, so a panel that is
    kept has to be in it - and it has to be the PUBLISHED one, not the
    monthly fallback that was drawn in its place.
    """
    for dom in ("60N", "NH"):
        for suffix in (".png", "_table.json"):
            fn = "SPV_%s_%s%s" % (tag, dom, suffix)
            src = os.path.join(ASSETS, "spv", fn)
            dst = os.path.join(OUT, fn)
            if not os.path.exists(src):
                continue
            if os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(src):
                continue
            shutil.copyfile(src, dst)
            print("   kept the published %s panel for %s (%s)"
                  % (dom, tag, fn), flush=True)


def build_one(tag, name, init):
        # THE CARD'S OWN INIT.
        #
        # The chart has to be from the same run as the card: a card that
        # is on the December init with a November chart on it is a card
        # with two months at once.  The init the chart is drawn from
        # comes from its data, and this is what it has to agree with.
        card_init = init
        if tag == "ecmwf-seas5" and seas5_daily_file("daily"):
            build_ecmwf_daily(name, init)
            return

        # WHERE THE WIND COMES FROM.
        #
        # ECCC's own canSIPS carries no upper-air field - the datamart's
        # levels are the surface and 2 m above ground - so the card's 10 hPa
        # panel is the ARCHIVE's release of the same two systems: the pooled
        # member.  The panel is written under the card's OWN tag, so the site
        # has ONE ECCC panel and not two, and the graphic says where its
        # wind comes from.
        wtag = init_info.WIND_SOURCE.get(tag, tag)
        wdir = os.path.join(MDIR, wtag)
        # the clause has to fit on the subtitle's line: the full sentence
        # is in the footer, under the chart.
        src = "" if wtag == tag else " · the C3S archive's release"

        # daily product from the C3S subdaily archive
        npz = os.path.join(wdir, "u10_daily.npz")
        if os.path.exists(npz):
            dates, m60, mnh, members, m = load_npz(npz)
            # A daily series with only a couple of members in it is worse
            # than the monthly one: the UKMO's sub-daily product serves two
            # of its sixty members, and a chart of two lines would read as
            # the whole ensemble.  The monthly series is used instead.
            nmem_d = len(members) if hasattr(members, "__len__") else 0
            if nmem_d < 10:
                print("   %s: the daily series has only %d members - it is "
                      "not a series" % (tag, nmem_d), flush=True)
                npz = None
            elif not series_complete(tag, len(dates)):
                # A PARTIAL RUN NEVER REPLACES A COMPLETE SERIES.
                #
                # The daily series comes in chunks.  A centre whose new
                # series has one chunk of three on disk would be published
                # with a chart of a third of its run, in place of the
                # complete series that is already on the site.
                print("   %s: the daily series has %d days of the %d its "
                      "run covers - it is not the whole run yet"
                      % (tag, len(dates),
                         init_info.DAILY_DAYS.get(tag, len(dates))), flush=True)
                npz = None
        if npz and os.path.exists(npz):
            dates, m60, mnh, members, m = load_npz(npz)
            times = [datetime(d.year, d.month, d.day) for d in dates]
            # The init comes from the DATA, not from the fetch state: a
            # centre whose wind is still on the older init must not have a
            # panel that claims the newer one.  The first lead month of a
            # seasonal run is the init month.
            dinit = "%04d-%02d" % (times[0].year, times[0].month)
            render_daily(tag, name, dinit, times, m60, mnh, "daily", src=src)
            set_panel_info(tag, "daily", init=dinit,
                           members=len(members) if hasattr(members, "__len__")
                           else 0, days=len(times))
            return

        # A PUBLISHED DAILY PANEL IS KEPT UNTIL THE NEW SERIES IS WHOLE.
        #
        # A published chart is not taken down because a working file is
        # missing.  When a centre moves to a new init the daily series of
        # the old one is cleared away, and until the new one comes down
        # there is nothing to draw a daily panel from - but the DAILY
        # panel that is on the site is still the right chart, and the
        # monthly fallback would take it down and put six points in its
        # place.
        #
        # So the published panel stays until the new daily series is
        # whole, and the card says which run it is showing.
        info = panel_info(tag)
        pub = os.path.join(OUT, "SPV_%s_60N.png" % tag)
        published = os.path.join(ASSETS, "spv", "SPV_%s_60N.png" % tag)
        if info.get("kind") == "daily" and (os.path.exists(pub) or
                                            os.path.exists(published)):
            keep_published_panel(tag)
            print("   %s: the published daily panel is kept (it is the %s "
                  "run; the new daily series is not down yet)"
                  % (tag, info.get("init") or "previous"), flush=True)
            return

        ug = os.path.join(wdir, "u10_monthly.grib")
        if not os.path.exists(ug):
            print("skip %s (no u10)" % tag)
            return
        by_date = read_u10(ug)
        if not by_date:
            print("skip %s (unreadable u10)" % tag)
            return
        dates = sorted(by_date)
        nmem = max(len(v) for v in by_date.values())
        # A monthly_mean GRIB field is valid at the END of the averaging
        # period (step = 720 h from a 1 Oct init is valid 1 Nov and therefore
        # describes OCTOBER).  The lead month is the month of (valid - 1 day),
        # which is the same rule the snowfall panels use - without it every
        # non-ECMWF model is labelled one month late.
        rep = [d - timedelta(days=1) for d in dates]
        times = [datetime(r.year, r.month, 1) for r in rep]
        # the init comes from the data - the first lead month is the init
        # month, so a centre still on the October init cannot have a panel
        # that claims November
        init = "%04d-%02d" % (rep[0].year, rep[0].month)

        # THE WIND MUST BE ON THE CARD'S INIT.
        #
        # The BoM's and the JMA's December wind arrived before their
        # December sea surface temperature, and a card that is on the
        # November init with a December chart on it is a card with two
        # months at once.  So the published chart is kept and the card
        # waits, whole, until the rest of the centre has moved.
        if card_init and init != card_init:
            keep_published_panel(tag)
            print("   %s: the wind on disk is the %s run and the card is on "
                  "%s - the published panel is kept"
                  % (tag, init, card_init), flush=True)
            return

        set_panel_info(tag, "monthly", init=init)
        for dom, idx, key in (("60", 0, "60N"), ("NH", 1, "NH")):
            arr = np.full((nmem, len(dates)), np.nan)
            for j, d in enumerate(dates):
                vals = [r[idx] for r in by_date[d]]
                arr[:len(vals), j] = vals
            ens = np.nanmean(arr, axis=0)

            era = load_era5(dom, int(init[:4]))
            # the ERA5 window must cover the WHOLE of the first and the last
            # lead month, otherwise the monthly mean is taken over a partial
            # month
            t0 = datetime(rep[0].year, rep[0].month, 1)
            t1 = datetime(rep[-1].year, rep[-1].month,
                          calendar.monthrange(rep[-1].year, rep[-1].month)[1])
            keep = [i for i, t in enumerate(era["t"]) if t0 <= t <= t1]
            era_cut = {k: [era[k][i] for i in keep]
                       for k in ("t", "mean", "p10", "p30", "p70", "p90",
                                 "rmin", "rmax")}

            label = "60°N" if dom == "60" else "Northern Hemisphere"
            fn = os.path.join(OUT, "SPV_%s_%s.png" % (tag, key))
            res = grid_res(ug)
            resnote = (" · %s grid" % res) if res else ""
            # the chart ends with the model's last lead month
            x_end = datetime(rep[-1].year, rep[-1].month,
                             calendar.monthrange(rep[-1].year, rep[-1].month)[1])
            render_spv(arr, times, name, fn, domain=dom, era5=era_cut,
                       model_clim=None, n_members=nmem, credit=credit_for(tag),
                       x_end=x_end,
                       subtitle="Run init 01 %s %d · %d members · monthly means at "
                                "10 hPa%s%s · %d lead months (through %d %s %d) · "
                                "ERA5 climatology 1991–2020"
                                % (MONTHS[int(init[-2:]) - 1], int(init[:4]), nmem,
                                   resnote, src, len(times),
                                   x_end.day, MONTHS[x_end.month - 1], x_end.year),
                       footer=("Data: %s seasonal forecast (the C3S archive's "
                               "release of the same two systems) · ERA5 "
                               "climatology 1991–2020" % name) if src else
                              ("Data: %s seasonal forecast (CDS) · ERA5 climatology "
                               "1991–2020" % name),
                       title="%s · 10 hPa · %s Zonal-Mean Zonal Wind (m/s)"
                             % (name, label))
            json.dump(month_table(times, ens, era_cut),
                      open(os.path.join(OUT, "SPV_%s_%s_table.json" % (tag, key)),
                           "w"), indent=1)
            print("wrote %s  (%d members, %d lead months)" % (fn, nmem, len(dates)))


def prune_stale_panels(state):
    """Drop panels that no longer have any data behind them.

    Two kinds of orphan:

    * a panel for a domain that is no longer published - the Northern
      Hemisphere 0-90 option was removed;
    * a panel whose model has been RETIRED from the site.

    A missing working file is NOT a reason to take a published chart down.
    The working files under data/ are gitignored, so a fresh checkout has
    none of them, and the CMCC's, the DWD's, the ECCC's and the
    Meteo-France's panels were all deleted on the strength of that alone -
    charts that are on the site now and that are still real.  A panel is
    only removed when the model behind it is gone from the registry.

    A MEMBER OF THE MULTI-MODEL MEAN is not a card, so its panel goes
    whatever the state file says: the wind of the ECCC is drawn on the
    card's panel, and a panel of its own would be a second ECCC chart.
    """
    def has_data(tag):
        return (os.path.exists(os.path.join(MDIR, tag, "u10_daily.npz")) or
                os.path.exists(os.path.join(MDIR, tag, "u10_monthly.grib")) or
                (tag == "ecmwf-seas5" and seas5_daily_file("daily")))

    n = 0
    for d in (OUT, os.path.join(HERE, "docs", "assets", "spv")):
        if not os.path.isdir(d):
            continue
        for dead in sorted(os.listdir(d)):
            if not dead.startswith("SPV_") or not dead.endswith(".png"):
                continue
            tag = dead[4:].rsplit("_", 1)[0]
            # a model that is still in the registry keeps its published
            # panel even when its working files are not on this machine
            if "_NH." in dead or tag not in state or \
               tag in init_info.MEMBER_ONLY:
                os.remove(os.path.join(d, dead))
                print("   removed the orphan %s" % dead)
                n += 1
    if not n:
        print("   no stale panels")


if __name__ == "__main__":
    main()
    _fp = os.path.join(DATA, "models_fetched.json")
    prune_stale_panels(json.load(open(_fp)) if os.path.exists(_fp) else {})
