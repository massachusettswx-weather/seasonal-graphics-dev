#!/usr/bin/env python3
"""THE 500 mb CLUSTERS: the members of an ensemble, split into SCENARIOS.

WHAT THIS IS

An ensemble's members do not spread out evenly.  They spread out along a
DIRECTION - some members are on one side of the flow and some on the
other - and the spread has a shape.  A cluster of the members by the
PATTERN of their 500 mb height over an area splits that spread into two
scenarios: the best split of it.

THE SCENARIOS ARE FOLLOWED FROM ONE LEAD TO THE NEXT.  A member can
change from one scenario to the other between two days, and the letters
follow the camps: "A" is the same camp tomorrow as it is today, even when
the members that make it up have changed.  The camps are matched from one
lead to the next by the OVERLAP - the camp that shares the most members
with yesterday's "A" is today's "A".

WHY 500 mb

It is the level the pattern of the atmosphere is read at: the troughs and
the ridges.  A scenario is a story about the pattern, and 500 mb is where
the pattern is.

THE DATA

The NOAA SFS Beta, straight out of NOAA's own store: the 500 mb
geopotential height (HGT_500mb) for every member, daily, on a 1 degree
grid.  It is a bucket, so there is no queue and no waiting.

THE DAILY STORE DOES NOT KEEP EVERY LEAD

The store's daily file holds a lead for every half day, but only the
24-hour ones carry the data; the 12-hourly slots are left empty.  Which
leads are filled is found by looking at the data, not assumed, so a
change in the store does not silently shift every day by one.  The
forecast and the reforecast do not even fill the same leads, so the two
are paired by the DAY they are: the first filled lead of each is the
init day, the second is the next day, and so on.

THE CLIMATOLOGY IS THE MODEL'S OWN

The same store's reforecast - the same model, the same calendar month,
the years it has been run - so the anomaly is against the model's own
climate and not against another model's.  That is the rule this project
follows everywhere: the climatology comes from the same product it
normalises.

    python3 tools/plot_500mb_clusters.py --init 202611 --days 12
    python3 tools/plot_500mb_clusters.py --init 202611 --lead 3 --area east
    python3 tools/plot_500mb_clusters.py --init 202611 --window 7
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

BUCKET = "noaa-oar-sfsdev-pds"
EXPERIMENT = "beta3"
FILL = 1.0e12
CACHE = os.environ.get("SFS_CLUSTER_CACHE", "/workspace/.cache/sfs500")

# THE AREAS THE CLUSTERS ARE SPLIT OVER.  The clustering is about the
# PATTERN over an area, so the area is part of the answer and not a
# detail of the drawing.
AREAS = {
    "east": (-95.0, -60.0, 25.0, 50.0),     # the Eastern US
    "northamerica": (-130.0, -60.0, 15.0, 55.0),
    "north": (-180.0, 180.0, 40.0, 70.0),
}
AREA_NAMES = {"east": "the Eastern US",
               "northamerica": "North America",
               "north": "the Arctic"}

MONTH_NAMES = {1: "January", 2: "February", 3: "March", 4: "April",
               5: "May", 6: "June", 7: "July", 8: "August",
               9: "September", 10: "October", 11: "November",
               12: "December"}


def say(msg):
    print("   %s" % msg, flush=True)


def open_group(fs, path):
    import zarr
    return zarr.open_group(fs.get_mapper("%s/%s" % (BUCKET, path)), mode="r")


def west_to_east(lon):
    """The store's longitudes, in order, west to east.

    The store runs 0..359; the map runs -180..179.  The conversion is done
    with the sort order kept, so the data can be moved with it.

    -> (the longitudes, the order to apply to the data's last axis)
    """
    l = np.asarray(lon, dtype=float)
    if l.min() > -1.0 and l.max() > 180.0:
        l = np.where(l > 180.0, l - 360.0, l)
    order = np.argsort(l)
    return l[order], order


def read_coords(g):
    """The grid the store is on: the latitudes, the longitudes and the
    lead times, in the store's own order."""
    lat = np.asarray(g["lat"][:], dtype=float)
    lon = np.asarray(g["lon"][:], dtype=float)
    lead = None
    for name in ("lead", "time", "valid_time"):
        if name in g:
            try:
                lead = np.asarray(g[name][:], dtype=float)
            except Exception:
                lead = None
            break
    if lon.min() > -1.0 and lon.max() > 180.0:
        lon = np.where(lon > 180.0, lon - 360.0, lon)
    return lat, lon, lead


def daily_leads(samples):
    """The leads that actually carry data.

    The daily store holds a lead for every half day and fills only the
    24-hour ones, so the empty ones are found here instead of being
    assumed: a lead counts as filled when the members are not all the
    missing value.  The FILLED LEADS ARE THE DAYS: the first filled lead
    is the init day and each one after it is the next day.

    -> the list of leads that carry the daily data

    The samples are the arrays of one member each, over the LEAD
    dimension: the forecast's is (lead, lat, lon) and the reforecast's is
    (lead, lat, lon) as well, once the year is picked.
    """
    sub = np.asarray(samples[0], dtype="float32")
    filled = []
    for L in range(sub.shape[0]):
        f = sub[L]
        filled.append(float(np.mean(f > FILL)) < 0.5)
    idx = [i for i, ok in enumerate(filled) if ok]
    # every member has to agree with the first one, or the series would
    # be read from different days for different members
    for s in samples[1:]:
        s = np.asarray(s, dtype="float32")
        for L in idx:
            if float(np.mean(s[L] > FILL)) >= 0.5:
                raise SystemExit("lead %d is filled for one member and not "
                                 "for another" % L)
    return idx


def read_forecast(fs, init, days):
    """-> (members, days, lat, lon) of the 500 mb height, and the leads."""
    path = ("experiments/%s/forecast/%s/atm_daily.zarr" % (EXPERIMENT, init))
    g = open_group(fs, path)
    lat, lon, lead = read_coords(g)
    arr = g["HGT_500mb"]
    nmem = int(arr.shape[0])
    idx = daily_leads([np.asarray(arr[m]) for m in range(min(nmem, 4))])
    if days:
        idx = idx[:days]
    lon, order = west_to_east(lon)
    out = np.empty((nmem, len(idx), lat.size, lon.size), dtype="float32")
    for m in range(nmem):
        out[m] = np.asarray(arr[m, idx, :, :], dtype="float32")
        out[m][out[m] > FILL] = np.nan
    out = out[:, :, :, order]
    if lat[0] > lat[-1]:
        out = out[:, :, ::-1, :]
        lat = lat[::-1]
    say("the forecast: %d members x %d days on a %.2f x %.2f grid"
        % (nmem, len(idx), lat.size, lon.size))
    return out, lat, lon, idx


def _clim_chunk(args):
    """One (member, year) of the reforecast, averaged over the leads."""
    fs, month, m, y, idx = args
    g = open_group(fs, ("experiments/%s/reforecast/%02d/atm_daily.zarr"
                        % (EXPERIMENT, month)))
    a = np.asarray(g["HGT_500mb"][m, y, idx, :, :], dtype="float32")
    a[a > FILL] = np.nan
    return np.nan_to_num(a)


def read_climatology(fs, month, ndays):
    """-> (days, lat, lon): the model's OWN climate, day by day.

    The reforecast is the same model, the same calendar month, every year
    it has been run: the mean over its years and its members is the
    model's own climate, and the anomaly is against that.

    The reforecast's days are its FILLED leads, in order: the first is
    the init day, so the forecast's day n is the reforecast's day n.
    """
    os.makedirs(CACHE, exist_ok=True)
    cpath = os.path.join(CACHE, "clim500_m%02d_d%d.npz" % (month, ndays))
    if os.path.exists(cpath):
        z = np.load(cpath)
        say("the model's own climate: from the cache")
        return z["clim"], z["lat"], z["lon"], list(z["idx"])
    path = ("experiments/%s/reforecast/%02d/atm_daily.zarr"
            % (EXPERIMENT, month))
    g = open_group(fs, path)
    lat, lon, lead = read_coords(g)
    arr = g["HGT_500mb"]
    nmem, nyear = int(arr.shape[0]), int(arr.shape[1])
    idx = daily_leads([np.asarray(arr[m, 0]) for m in range(min(nmem, 4))])
    if len(idx) < ndays:
        raise SystemExit("the reforecast has %d days and the forecast %d"
                         % (len(idx), ndays))
    idx = idx[:ndays]
    lon, order = west_to_east(lon)
    jobs = []
    for m in range(nmem):
        for y in range(nyear):
            jobs.append((fs, month, m, y, idx))
    t0 = time.time()
    total = None
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as ex:
        for i, part in enumerate(ex.map(_clim_chunk, jobs)):
            if total is None:
                total = np.zeros_like(part)
            total += part
            if (i + 1) % 110 == 0:
                say("  the reforecast: %d of %d members read"
                    % (i + 1, len(jobs)))
    total /= float(nmem * nyear)
    total = total[:, :, order]
    if lat[0] > lat[-1]:
        total = total[:, ::-1, :]
        lat = lat[::-1]
    np.savez_compressed(cpath, clim=total, lat=lat, lon=lon, idx=np.array(idx))
    say("the model's own climate: %d years x %d members of the same month"
        " (%.0f s)" % (nyear, nmem, time.time() - t0))
    return total, lat, lon, idx


def cluster_day(X, k=2, iters=80):
    """-> the labels, and how separated they are.

    THE PATTERN IS THE SPREAD, NOT THE COMMON SIGNAL.  Every member has
    the same forecast in it - the model's own error - and that common part
    would put them all in one camp.  What separates them is how each one
    differs from the ensemble mean, so that is what is clustered.

    THE SPLIT IS MADE ALONG THE SPREAD.  The members are projected on the
    patterns that carry the spread (the leading modes of the ensemble),
    and the first of them splits them in two: the members above the
    middle of it are one camp and the members below are the other.  The
    split is then refined where it belongs, in the few dimensions that
    hold the spread.  Splitting on the leading mode is what keeps the
    camps from collapsing into one: the spread always has a direction.
    """
    Xc = X - X.mean(axis=0, keepdims=True)
    U, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    var = S ** 2
    keep = int(np.searchsorted(np.cumsum(var) / var.sum(), 0.90) + 1)
    keep = max(1, min(keep, 8, len(S)))
    Z = U[:, :keep] * S[:keep]
    s = Z[:, 0]
    lab = (s > np.median(s)).astype(int)
    for _ in range(iters):
        C = np.zeros((k, Z.shape[1]))
        for j in range(k):
            m = lab == j
            C[j] = Z[m].mean(axis=0) if m.any() else (C[j - 1] if j else 0)
        new = np.argmin(((Z[:, None, :] - C[None, :, :]) ** 2).sum(-1), axis=1)
        if (new == lab).all():
            lab = new
            break
        lab = new
    sep = float(var[0] / var.sum()) if var.sum() > 0 else 0.0
    return lab, sep


def follow(lab_now, lab_prev, k=2):
    """The camps are followed: today's "A" is yesterday's camp that shares
    the most members with it."""
    if lab_prev is None:
        return lab_now
    overlap = np.zeros((k, k))
    for i in range(k):
        for j in range(k):
            overlap[i, j] = int(((lab_now == i) & (lab_prev == j)).sum())
    pairs = [(overlap[i, j], i, j)
             for i in range(k) for j in range(k)]
    pairs.sort(reverse=True)
    taken_now, taken_prev, mapping = set(), set(), {}
    for _, i, j in pairs:
        if i in taken_now or j in taken_prev:
            continue
        mapping[i] = j
        taken_now.add(i)
        taken_prev.add(j)
    for i in range(k):
        if i not in mapping:
            rest = [j for j in range(k) if j not in taken_prev]
            mapping[i] = rest[0]
            taken_prev.add(mapping[i])
    return np.array([mapping[l] for l in lab_now])


def bilinear_to(src, slat, slon, dlat, dlon):
    """The field on the display grid, bilinearly."""
    out = np.empty((src.shape[0], dlat.size, dlon.size), dtype="float32")
    if slat[0] > slat[-1]:
        src = src[:, ::-1, :]
        slat = slat[::-1]
    s0 = np.clip(np.searchsorted(slat, dlat) - 1, 0, slat.size - 2)
    s1 = s0 + 1
    wy = np.where(slat[s1] == slat[s0], 0.0,
                  (dlat - slat[s0]) / (slat[s1] - slat[s0]))
    lon0 = slon[0]
    w0 = np.mod(dlon - lon0, 360.0)
    w0 = np.where(w0 > 180.0, w0 - 360.0, w0)
    i0 = np.floor((w0 - slon[0]) / (slon[1] - slon[0])).astype(int)
    i0 = np.mod(i0, slon.size)
    i1 = (i0 + 1) % slon.size
    wx = (w0 - slon[i0]) / (slon[(i0 + 1) % slon.size] - slon[i0] + 1e-9)
    wx = np.clip(wx, 0.0, 1.0)
    top = src[:, s0[:, None], i0[None, :]] * (1 - wx)[None, None, :] + \
        src[:, s0[:, None], i1[None, :]] * wx[None, None, :]
    bot = src[:, s1[:, None], i0[None, :]] * (1 - wx)[None, None, :] + \
        src[:, s1[:, None], i1[None, :]] * wx[None, None, :]
    return (top * (1 - wy)[None, :, None] + bot * wy[None, :, None]).astype("float32")


def campaign_chart(path, labels, ncamp=2, title="", subtitle=""):
    """THE CAMPAIGN CHART: which camp each member is in, day by day.

    One row per member, one column per lead, the letter of the camp.  A
    member that changes camp shows it as a step in its row; the camps
    themselves are followed across the leads, so a letter means the same
    thing on every column.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    nmem, nlead = labels.shape
    letters = [chr(ord("A") + i) for i in range(ncamp)]
    cols = ["#b2182b", "#2166ac", "#1a9850", "#762a83", "#e08214"]
    fig_w = 13.0
    fig_h = 2.05 + 0.30 * nmem
    fig = plt.figure(figsize=(fig_w, fig_h), dpi=130)
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0.075, 0.105, 0.90, 1.0 - 2.25 / fig_h])
    for j in range(ncamp):
        # ONLY this camp's cells are painted: a cell that belongs to the
        # other camp is left out, or the layer below would be painted
        # over and every cell would come out the same colour.
        # The cell is masked - left transparent - when the member is NOT
        # in this camp.
        here = np.array([[1 if v == j else 0 for v in row] for row in labels])
        m = np.ma.masked_where(here == 0, np.ones(labels.shape, float))
        # THE ROWS ARE DRAWN WITH THE DATA: the colour grid's first
        # row is the first row of the axis - the bottom - which is where
        # the letter of member 1 and the row label "m01" are.  Turning
        # the rows over here painted every cell with the OTHER member's
        # camp, which is what the picture showed.
        ax.pcolormesh(np.arange(nlead + 1), np.arange(nmem + 1), m,
                      cmap=ListedColormap([cols[j % len(cols)]]),
                      edgecolors="white", linewidth=0.35, shading="flat")
    for i in range(nmem):
        for d in range(nlead):
            # the letter sits in ITS OWN row: the colour grid's first row
            # is drawn at the bottom of the plot, and the row labels count
            # from the bottom too, so the letter of member i goes in row i
            ax.text(d + 0.5, i + 0.5, letters[labels[i, d]],
                    ha="center", va="center", fontsize=8.0, color="white",
                    fontweight="bold")
    ax.set_xlim(0, nlead)
    ax.set_ylim(0, nmem)
    ax.set_xticks(np.arange(nlead) + 0.5)
    ax.set_xticklabels(["%d" % (d + 1) for d in range(nlead)], fontsize=9.5)
    ax.set_yticks(np.arange(nmem) + 0.5)
    ax.set_yticklabels(["m%02d" % (i + 1) for i in range(nmem)], fontsize=7.5)
    ax.set_xlabel("forecast day", fontsize=10.5, color="#202020")
    ax.set_ylabel("ensemble member", fontsize=10.5, color="#202020")
    for sp in ax.spines.values():
        sp.set_edgecolor("#303030")
    fig.text(0.012, 1 - 0.42 / fig_h, title, fontsize=16, fontweight="bold",
             ha="left", va="center", color="#111111")
    fig.text(0.012, 1 - 0.88 / fig_h, subtitle, fontsize=10.5, ha="left",
             va="center", color="#4a4a4a")
    fig.text(0.987, 0.022, "@Massachusettswx", fontsize=13, fontweight="bold",
             ha="right", va="bottom", color="#111111")
    fig.savefig(path, dpi=130, facecolor="white")
    plt.close(fig)


def day_dates(init, nday):
    """The calendar date of each day after the init."""
    y, m = int(init[:4]), int(init[4:6])
    d0 = dt.date(y, m, 1)
    return [d0 + dt.timedelta(days=i + 1) for i in range(nday)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--init", default="202611",
                    help="the forecast init, YYYYMM")
    ap.add_argument("--days", type=int, default=12,
                    help="the daily leads to cluster")
    ap.add_argument("--lead", type=int, default=0,
                    help="which lead to draw (1 = the first lead)")
    ap.add_argument("--window", type=int, default=1,
                    help="how many days each pattern is averaged over")
    ap.add_argument("--k", type=int, default=2,
                    help="how many scenarios")
    ap.add_argument("--area", default="east", choices=sorted(AREAS))
    ap.add_argument("--outdir", default=os.path.join(ROOT, "output"))
    args = ap.parse_args()

    import s3fs
    fs = s3fs.S3FileSystem(anon=True)
    say("reading the %s init from NOAA's store" % args.init)
    fc, slat, slon, leads = read_forecast(fs, args.init, args.days)
    month = int(args.init[4:6])
    clim, clat, clon, cidx = read_climatology(fs, month, fc.shape[1])
    if not np.allclose(clat, slat) or not np.allclose(clon, slon):
        raise SystemExit("the forecast and the reforecast are on different grids")
    if clim.shape[0] != fc.shape[1]:
        raise SystemExit("the forecast has %d days and the reforecast %d"
                         % (fc.shape[1], clim.shape[0]))

    anom = fc - clim[None, :, :, :]
    say("the anomaly: against the model's own climate for the month")

    lo0, lo1, la0, la1 = AREAS[args.area]
    i0 = int(np.searchsorted(slon, lo0))
    i1 = int(np.searchsorted(slon, lo1))
    j0 = int(np.searchsorted(slat, la0))
    j1 = int(np.searchsorted(slat, la1))
    nday = fc.shape[1]
    W = max(1, min(args.window, nday))

    # THE PATTERN OF EACH LEAD: the window mean of the anomaly over the
    # area.  A window of one day is the day itself.
    patt = np.empty((fc.shape[0], nday, (j1 - j0) * (i1 - i0)), dtype="float32")
    for d in range(nday):
        a = anom[:, max(0, d - W + 1):d + 1, j0:j1, i0:i1]
        patt[:, d, :] = np.nanmean(a, axis=1).reshape(fc.shape[0], -1)
    patt = np.nan_to_num(patt, nan=0.0)
    # the pattern, not the magnitude: the scale of every point is removed
    # so a deep trough does not decide the split on its own
    patt = patt - patt.mean(axis=0, keepdims=True)
    sd = patt.std(axis=0, keepdims=True)
    patt = patt / np.where(sd > 1e-6, sd, 1.0)

    labels = []
    prev = None
    seps = []
    for d in range(nday):
        lab, sep = cluster_day(patt[:, d, :].astype("float64"), args.k)
        lab = follow(lab, prev, args.k)
        labels.append(lab)
        seps.append(sep)
        prev = lab
        say("day %d: %s  (the leading pattern holds %.0f%% of the spread)"
            % (d + 1, ", ".join("%d in %s" % (int((lab == j).sum()),
                                             chr(ord("A") + j))
                                for j in range(args.k)), 100 * sep))
    labels = np.array(labels)

    d = max(0, min(nday - 1, args.lead - 1))
    lab = labels[d]
    # the field that is drawn is the same window the split was made on
    fld = np.nanmean(anom[:, max(0, d - W + 1):d + 1, :, :], axis=1)
    mean_field = np.nanmean(fld, axis=0)
    camp_fields = []
    for j in range(args.k):
        m = lab == j
        camp_fields.append(np.nanmean(fld[m], axis=0) if m.any() else mean_field)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.colors as mcolors
    from plot_snow_models import setup_grid, draw_map

    X, Y, LAT, LON, in_us, in_mex, relief, countries, states, provs = setup_grid()
    grid_lat, grid_lon = LAT[:, 0], LON[0, :]

    def on_grid(field):
        return bilinear_to(field[None, :, :], slat, slon, grid_lat, grid_lon)[0]

    os.makedirs(args.outdir, exist_ok=True)
    stem = os.path.join(args.outdir, "clusters_500mb_%s_%s"
                        % (args.init, args.area))
    dates = day_dates(args.init, nday)
    if W == 1:
        when = "%s %d" % (MONTH_NAMES[month], dates[d].day)
        win = ""
    else:
        when = "%s %d to %s %d" % (MONTH_NAMES[month],
                                   dates[max(0, d - W + 1)].day,
                                   MONTH_NAMES[dates[d].month],
                                   dates[d].day)
        win = " - %d-day mean" % W
    subtitle = ("NOAA SFS Beta v3.0 - 500 mb height anomaly (m) - %s%s"
                % (when, win))
    cbar = "500 mb height anomaly vs the model's own climate (m)"
    credit = "NOAA SFS Beta v3.0 - NOAA NODD"

    panels = [("mean", "Ensemble mean - %d members" % fc.shape[0], mean_field)]
    for j in range(args.k):
        n = int((lab == j).sum())
        panels.append((chr(ord("a") + j),
                       "Scenario %s - %d of %d members (%d%%)"
                       % (chr(ord("A") + j), n, fc.shape[0],
                          int(round(100.0 * n / fc.shape[0]))),
                       camp_fields[j]))
    vals = np.concatenate([np.asarray(on_grid(f)).ravel() for _, _, f in panels])
    vals = vals[np.isfinite(vals)]
    # the scale has to COVER the field: a panel whose extreme sits outside
    # the bar is a panel whose extreme is not on the bar
    over_us = np.concatenate([np.asarray(on_grid(f))[in_us].ravel()
                               for _, _, f in panels])
    over_us = over_us[np.isfinite(over_us)]
    lim = max(10.0, float(np.nanmax(np.abs(over_us))) if over_us.size else
              float(np.nanmax(np.abs(vals))))
    # 22 levels are 21 bins, and the middle one straddles the zero - so
    # the white of the ramp is in the middle of the bar
    levels = np.linspace(-lim, lim, 22)
    norm = mcolors.TwoSlopeNorm(vmin=-lim, vcenter=0.0, vmax=lim)
    for key, name, field in panels:
        fn = "%s_%s.png" % (stem, key)
        draw_map(fn, name, subtitle, on_grid(field), X, Y, in_us, relief, states,
                 provs, countries, plt.get_cmap("BrBG"), norm, levels, cbar,
                 credit=credit, unit="m",
                 ticks=np.linspace(-lim, lim, 11).tolist())
        say("wrote %s" % os.path.basename(fn))

    camp = "%s_campaign.png" % stem
    campaign_chart(
        camp, labels.T, args.k,
        title="NOAA SFS Beta v3.0 - the 500 mb scenarios, day by day",
        subtitle=("the %d members of the %s init, split by their 500 mb "
                  "pattern over %s and followed from one day to the next"
                  % (fc.shape[0], MONTH_NAMES[month], AREA_NAMES[args.area])))
    say("wrote %s" % os.path.basename(camp))

    with open("%s.json" % stem, "w") as fh:
        json.dump({"init": args.init, "area": args.area, "days": int(nday),
                   "window": int(W), "members": int(fc.shape[0]),
                   "leads": [int(x) for x in leads],
                   "labels": [[int(x) for x in labels[d]] for d in range(nday)],
                   "counts": [[int((labels[d] == j).sum()) for j in range(args.k)]
                              for d in range(nday)],
                   "spread_share": [float(x) for x in seps],
                   "letters": [chr(ord("A") + j) for j in range(args.k)]},
                  fh, indent=1)
    say("the counts are written beside the picture")


if __name__ == "__main__":
    main()
