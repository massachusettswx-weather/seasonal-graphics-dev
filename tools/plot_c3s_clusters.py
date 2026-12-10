#!/usr/bin/env python3
"""THE 500 mb CLUSTERS: the drawer for the C3S centres.

The members of every C3S seasonal system, split into two scenarios by the
PATTERN of their 500 mb height over an area, and drawn on the house map:
the ensemble mean and the two scenarios, one card per centre.

THE SPLIT IS THE SAME ONE THE NOAA SFS PROTOTYPE USES, so the two are
comparable: the spread of the ensemble - how each member differs from the
ensemble mean - is projected on the patterns that carry it, and the
leading one splits the members in two.  The camps are then followed from
one lead month to the next by the overlap, so a letter means the same
thing in every lead month.

THE ANOMALY IS AGAINST THE MODEL'S OWN CLIMATE: the hindcast climate of
the same dataset and the same system, which is what the puller asked for.

THE GRID IS THE HOUSE GRID: the axes and the interpolation are the ones
the panels on the site use, so a scenario map and a snowfall map are the
same map.

    python3 tools/plot_c3s_clusters.py --only ukmo-gloseas6
    python3 tools/plot_c3s_clusters.py --lead 2
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from plot_snow_models import (setup_grid, draw_map, interp_to,   # noqa: E402
                              grid_axes, to_2d)
from plot_500mb_clusters import (cluster_day, follow, AREAS,            # noqa: E402
                                   AREA_NAMES, campaign_chart)
from fetch_models import SYSTEMS                                  # noqa: E402

DATA = os.path.join(ROOT, "data")
MDIR = os.path.join(DATA, "models")
OUT = os.path.join(ROOT, "output")
G = 9.80665

BY_TAG = {t: (n, c, s, l) for t, n, c, s, l in SYSTEMS}
MONTH_NAMES = {1: "January", 2: "February", 3: "March", 4: "April",
               5: "May", 6: "June", 7: "July", 8: "August",
               9: "September", 10: "October", 11: "November",
               12: "December"}


def say(msg):
    print("   %s" % msg, flush=True)


def read_members(path):
    """-> {month: {member: (lat, lon, values)}} for a GRIB of members.

    The month a record belongs to is the month the lead ENDS in, not the
    month the lead starts in: a member that starts on a different day
    (UKMO perturbs its start date) has a different lead for the same
    valid month.
    """
    import eccodes
    from datetime import datetime as _dt, timedelta as _td
    out = {}
    with open(path, "rb") as f:
        while True:
            try:
                gid = eccodes.codes_grib_new_from_file(f)
            except Exception:
                break
            if gid is None:
                break
            try:
                def g(k, d=0):
                    try:
                        return eccodes.codes_get(gid, k)
                    except Exception:
                        return d
                member = int(g("perturbationNumber", 0))
                step = int(g("step", 0))
                dd = int(g("dataDate", 0))
                if not dd:
                    continue
                ni = int(g("Ni", 0)); nj = int(g("Nj", 0))
                if not ni or not nj:
                    continue
                vals = np.asarray(eccodes.codes_get_array(gid, "values"), float)
                if vals.size < ni * nj:
                    continue
                lats = np.asarray(eccodes.codes_get_array(gid, "latitudes"), float)
                lons = np.asarray(eccodes.codes_get_array(gid, "longitudes"), float)
                d0 = _dt(dd // 10000, (dd // 100) % 100, dd % 100)
                valid = d0 + _td(hours=step)
                ym = (valid - _td(days=1)).year, (valid - _td(days=1)).month
                out.setdefault(ym, {})[member] = (lats, lons, vals)
            finally:
                eccodes.codes_release(gid)
    return out


def to_house(field2d, lats, lons, LAT, LON):
    """The field on the house display grid."""
    return interp_to(LAT.ravel(), LON.ravel(), lats, lons,
                     field2d).reshape(LAT.shape)


def area_mask(lats, lons, area):
    """The points of the source grid that are inside the area."""
    lo0, lo1, la0, la1 = area
    m = ((lats[:, None] >= la0) & (lats[:, None] <= la1) &
         (lons[None, :] >= lo0) & (lons[None, :] <= lo1))
    return m


def draw_centre(tag, lead_month, area, k=2, outdir=OUT, mdir=None):
    if tag not in BY_TAG:
        say("%s is not a centre we draw" % tag)
        return None
    name, centre, system, sys_leads = BY_TAG[tag]
    mdir = mdir or MDIR
    fg = os.path.join(mdir, tag, "z500_monthly.grib")
    cg = os.path.join(mdir, tag, "z500_hindcast.grib")
    if not (os.path.exists(fg) and os.path.exists(cg)):
        say("%s: no 500 mb fields yet" % tag)
        return None
    fc = read_members(fg)
    cl = read_members(cg)
    months = [m for m in sorted(fc.keys()) if m in cl]
    if not months:
        say("%s: the forecast and the climate do not share a month" % tag)
        return None
    if lead_month:
        months = [m for m in months if m == tuple(lead_month)] or months[:1]
    X, Y, LAT, LON, in_us, in_mex, relief, countries, states, provs = setup_grid()
    out = {}
    # THE CAMPS ARE FOLLOWED FROM ONE LEAD MONTH TO THE NEXT, so that a
    # letter means the same thing in every month of the run.  The split
    # of every month is made first, and the camps are matched afterwards
    # by the overlap of their members.
    split = {}
    for ym in months:
        recs = fc[ym]
        clim = cl[ym]
        if not recs:
            continue
        members = sorted(recs)
        lats, lons, order = grid_axes(recs[members[0]])
        mask = area_mask(lats, lons, AREAS[area])
        if not mask.any():
            say("%s: the area is not on the model's grid" % tag)
            return None
        # the model's own climate, in metres of height
        c2d = to_2d(clim[0], lats, lons, order) / G
        cfield = to_house(c2d, lats, lons, LAT, LON)
        fields = {}
        for mem in members:
            rec = recs[mem]
            f2d = to_2d(rec, lats, lons, order) / G
            fields[mem] = to_house(f2d, lats, lons, LAT, LON) - cfield
        stack = np.array([fields[m] for m in members])
        # the pattern over the area, on the model's own grid
        patt = []
        for mem in members:
            rec = recs[mem]
            f2d = to_2d(rec, lats, lons, order) / G
            patt.append(f2d[mask])
        patt = np.array(patt)
        sd = patt.std(axis=0, keepdims=True)
        patt = patt / np.where(sd > 1e-6, sd, 1.0)
        lab, sep = cluster_day(patt, k)
        split[ym] = (members, stack, lab, sep)
    prev = None
    for ym in months:
        if ym not in split:
            continue
        members, stack, lab, sep = split[ym]
        lab = follow(lab, prev, k)
        prev = lab
        mean_field = stack.mean(axis=0)
        camps = [stack[lab == j].mean(axis=0) if (lab == j).any()
                 else mean_field for j in range(k)]
        panels = [("mean", "Ensemble mean - %d members" % len(members),
                   mean_field)]
        for j in range(k):
            n = int((lab == j).sum())
            panels.append((chr(ord("a") + j),
                           "Scenario %s - %d of %d members (%d%%)"
                           % (chr(ord("A") + j), n, len(members),
                              int(round(100.0 * n / len(members)))), camps[j]))
        vals = np.concatenate([p[2].ravel() for p in panels])
        vals = vals[np.isfinite(vals)]
        lim = max(10.0, float(np.nanpercentile(np.abs(vals), 99)))
        levels = np.linspace(-lim, lim, 21)
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.colors as mcolors
        norm = mcolors.TwoSlopeNorm(vmin=-lim, vcenter=0.0, vmax=lim)
        title0 = ("%s - 500 mb height anomaly (m) - %s %d"
                  % (name, MONTH_NAMES[ym[1]], ym[0]))
        cbar = "500 mb height anomaly vs the model's own climate (m)"
        credit = "C3S seasonal prediction (%s system %s)" % (centre, system)
        os.makedirs(outdir, exist_ok=True)
        stem = os.path.join(outdir, "c3s_clusters_%s_m%04d%02d"
                            % (tag, ym[0], ym[1]))
        for key, ttl, field in panels:
            fn = "%s_%s.png" % (stem, key)
            draw_map(fn, ttl, title0, field, X, Y, in_us, relief, states, provs,
                     countries, plt.get_cmap("BrBG"), norm, levels, cbar,
                     credit=credit, unit="m",
                     ticks=np.linspace(-lim, lim, 11).tolist())
            say("wrote %s" % os.path.basename(fn))
        out["%04d%02d" % ym] = {"members": len(members),
                                "counts": [int((lab == j).sum()) for j in range(k)],
                                "spread_share": float(sep),
                                "labels": [int(x) for x in lab]}
        with open("%s.json" % stem, "w") as fh:
            json.dump({"tag": tag, "name": name, "centre": centre,
                       "system": system, "area": area, "by_month": out},
                      fh, indent=1)
    # THE CAMPAIGN CHART: which camp each member is in, lead month by
    # lead month.  The camps are followed, so a letter means the same
    # thing in every month of the run.
    if out:
        months = sorted(out.keys())
        grid = np.array([out[m]["labels"] for m in months]).T
        camp = os.path.join(outdir, "c3s_clusters_%s_campaign.png" % tag)
        campaign_chart(
            camp, grid, k,
            title="%s - the 500 mb scenarios, lead month by lead month" % name,
            subtitle=("the %d members of the %s run, split by their 500 mb "
                      "pattern over %s and followed from one lead month to "
                      "the next" % (out[months[0]]["members"], name,
                                    AREA_NAMES[area])))
        say("wrote %s" % os.path.basename(camp))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", default="", help="the tags to draw, comma separated")
    ap.add_argument("--lead", type=int, default=0,
                    help="which lead month to draw (1 = the first)")
    ap.add_argument("--k", type=int, default=2, help="how many scenarios")
    ap.add_argument("--area", default="east", choices=sorted(AREAS))
    ap.add_argument("--models-dir", default=MDIR)
    ap.add_argument("--outdir", default=OUT)
    args = ap.parse_args()
    tags = [t.strip() for t in args.only.split(",") if t.strip()]
    if not tags:
        tags = [t for t in BY_TAG if t != "ecmwf-seas5"]
    for tag in tags:
        draw_centre(tag, args.lead, args.area, args.k, args.outdir,
                    args.models_dir)


if __name__ == "__main__":
    main()
