"""Put the EC46 on the interactive map: the 46-day snowfall, and the 5-day
and 7-day anomalies.

THE OWNER'S ASK (30 November 2026): *"create 5 and 7d snowfall anomalies
for the 0-46d run as well as regular snowfall, in the snowfall section,
but only utilizing the interactive maps."*

WHAT THIS DOES.  It reads the EC46's daily snowfall - the ensemble mean
of the 46-day run, written by `fetch_ec46_snow.py` - and writes the
fields the map draws:

    docs/data/snowmap_ec46.json              the manifest
    docs/data/snowmap_ec46_w5_00_total.png   a 5-day window's snowfall
    docs/data/snowmap_ec46_w5_00_anom.png    the same window's anomaly
    docs/data/snowmap_ec46_w7_00_total.png   a 7-day window's snowfall
    docs/data/snowmap_ec46_w7_00_anom.png    the same window's anomaly
    docs/data/snowmap_ec46_total.png         the whole run's snowfall
    docs/data/snowmap_ec46_total_anom.png    the whole run's anomaly

THE UNITS ARE THE HOUSE'S.  The map's field is INCHES OF SNOW DEPTH, the
same as every other panel on this site: the water equivalent turned into
depth with the 10:1 ratio, and the colour ladder is the published
0-300 in one.  The anomaly is in inches too, against the scale the
exporter works out over the land.

THE BASELINE, AND WHERE IT IS AN APPROXIMATION.  Every other model on
this site is normalised by ITS OWN hindcast climate, because a model
that is three times drier than the others should say so.  The EC46 has
no hindcast to normalise against, so ERA5's own daily snowfall
climatology for 1991-2020 stands in for it - a DECLARED APPROXIMATION,
written into the manifest and into the legend so the reader knows what
the anomaly is measured against.  Both sides are made the same way: the
precipitation times the fraction of the day cold enough to snow, from
the day's own mean temperature.

THE GRID.  The ERA5 climatology is on the ARCO store's grid - the
latitude from the south pole north, the longitude from 0 eastwards -
and the EC46 is on its own: the latitude from the north pole south, the
longitude from 180 westwards.  Both are 240 x 121 at 1.5 degrees, so
the two are put on the same grid by turning one of them over and
rolling the other round; nothing is interpolated.

Run:  python3 export_ec46_map.py
"""
import datetime
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
DATA = os.path.join(HERE, "data")
OUT = os.path.join(HERE, "docs", "data")

TAG = "ec46"
SNOW = os.path.join(DATA, "models", TAG, "snowfall_daily.npz")
CLIM = os.path.join(DATA, "era5_snow_daily_clim.npz")
# the window lengths the run is read in
WINDOWS = (5, 7)
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def log(msg):
    print("   %s" % msg, flush=True)


def bring_index_forward(init):
    """Put the EC46's label in the maps index on the run just written.

    THE MAPS PAGE'S PICKER is built from docs/data/maps_index.json, and
    only export_snow_map.py writes that file.  So when the EC46's own
    export draws a new run, the picker kept showing the OLD run: the
    map and its section a day apart, which is the thing this house
    checks for.  The label is taken from the manifest - the run the map
    is drawn from - and this is the same entry write_index() would
    write, so the file is the same either way.

    The other models' entries are left exactly as they are: this file
    is not the EC46's to rewrite.
    """
    p = os.path.join(OUT, "maps_index.json")
    if not os.path.exists(p):
        log("there is no maps index at %s - the label is left alone"
            % os.path.relpath(p, HERE))
        return
    try:
        index = json.load(open(p))
    except Exception as e:
        log("the maps index could not be read (%s) - the label is left alone"
            % e)
        return
    if not isinstance(index, list):
        log("the maps index is not a list - the label is left alone")
        return
    hits = 0
    for e in index:
        if isinstance(e, dict) and e.get("tag") == TAG:
            if e.get("init") != init:
                e["init"] = init
                hits += 1
    if not hits:
        log("the maps index has no %s entry to bring forward" % TAG)
        return
    with open(p, "w") as f:
        json.dump(index, f, indent=1)
    log("the maps index: the %s label is now the %s run" % (TAG, init))


def align_clim(clim, nlat, nlon):
    """The ERA5 daily climatology on the model's grid.

    The ARCO store's grid has the latitude from the south pole north and
    the longitude from 0 eastwards; the model's own grid has the
    latitude from the north pole south and the longitude from 180
    westwards.  Both are 240 x 121 at 1.5 degrees, so the two are put
    on the same grid by turning one over and rolling the other round -
    nothing is interpolated.
    """
    if clim.shape[1] != nlat or clim.shape[2] != nlon:
        raise RuntimeError("the climatology is %dx%d and the model is %dx%d"
                           % (clim.shape[1], clim.shape[2], nlat, nlon))
    out = clim[:, ::-1, :]                   # the latitude, north to south
    out = np.roll(out, nlon // 2, axis=2)   # the longitude, 0 eastwards -> 180 westwards
    return out


def day_label(day):
    d = datetime.date(int(day[:4]), int(day[5:7]), int(day[8:10]))
    return "%d %s" % (d.day, _MONTHS[d.month - 1])


def window_sums(n, length):
    """The windows of `length` days a run of n days makes.

    The windows start at the run's first day and do not overlap, and a
    window the run does not reach is not drawn - a 46-day run makes nine
    windows of five days and six of seven, and the run's own total covers
    the days that are left over.
    """
    out = []
    k = 0
    while k + length <= n:
        out.append((k, k + length))
        k += length
    return out


def main():
    import export_snow_map as ESM
    import plot_snow_models as PSM

    if not os.path.exists(SNOW):
        print("   there is no %s - the EC46's snowfall has not been fetched"
              % os.path.relpath(SNOW, HERE))
        return 1
    if not os.path.exists(CLIM):
        print("   there is no %s - the ERA5 daily climatology is not here"
              % os.path.relpath(CLIM, HERE))
        return 1

    z = np.load(SNOW, allow_pickle=True)
    days = [str(d) for d in z["days"]]
    vals = np.asarray(z["values"], float)[0]     # (ndays, nlat, nlon), metres w.e.
    lat = np.asarray(z["lat"], float)
    lon = np.asarray(z["lon"], float)
    meta = json.loads(str(z["meta"]))
    nlat, nlon = vals.shape[1], vals.shape[2]
    log("the run: %s, %d day(s), grid %dx%d, %s member(s)"
        % (meta.get("init"), len(days), nlat, nlon, meta.get("members")))

    # THE HOUSE'S UNITS: inches of snow depth, the 10:1 ratio.
    # A DAY'S SHARE IS A DIFFERENCE OF TWO CUMULATIVE VALUES, and the
    # store packs its numbers, so a difference can come out a hair below
    # zero (about a hundredth of a millimetre).  Snowfall is not
    # negative, so it is clipped.
    depth = np.clip(vals * 1000.0 / 25.4 * PSM.SNOW_RATIO, 0.0, None)

    # ---- the baseline ----
    c = np.load(CLIM, allow_pickle=True)
    clim_days = [str(d) for d in c["days"]]
    clim = np.asarray(c["clim"], float)          # (ndays, nlat, nlon), mm w.e.
    clim = align_clim(clim, nlat, nlon)
    clim_depth = clim * PSM.SNOW_RATIO / 25.4    # inches of depth
    clim_index = {d: i for i, d in enumerate(clim_days)}

    # THE MODEL'S DAY k AND THE ERA5 DAY.
    #
    # The model's day k is the day that ENDS at the initialisation plus k
    # days: the run starts at 00Z on its init date, so day 1 is the
    # calendar day the init date names, and day 46 is the day forty-six
    # days later.
    #
    # ERA5's "total_precipitation_24hr" at 00Z is the calendar day's own
    # accumulation - the day that starts at that 00Z.  MEASURED against
    # the store's own forecast accumulation (see notes/STATE.md): the
    # 24-hour product at 00Z on the 25th and the forecast's own
    # accumulation over the 25th's daytime agree, so the product looks
    # FORWARD - the day it names.
    init = meta.get("init", "")

    def calendar_of(k):
        """The ERA5 day label of the model's day k (k = 1 .. ndays)."""
        d = datetime.date(int(init[:4]), int(init[5:7]), int(init[8:10]))
        d = d + datetime.timedelta(days=k - 1)
        return "%02d-%02d" % (d.month, d.day)

    clim_of_day = []
    missing = []
    for k in range(1, len(days) + 1):
        lab = calendar_of(k)
        if lab not in clim_index:
            missing.append(lab)
            clim_of_day.append(None)
        else:
            clim_of_day.append(clim_index[lab])
    if missing:
        print("   the climatology has no %d day(s) (%s ...)"
              % (len(missing), ", ".join(missing[:4])))
        return 1
    clim_days_of = clim_depth[np.array(clim_of_day)]     # (ndays, nlat, nlon)

    levels, colors, lut, anom_colors = ESM.house_palette()
    mgrid = {"lat0": float(lat[0]),
             "dlat": float(abs(lat[1] - lat[0])) if len(lat) > 1 else 1.0,
             "nlat": int(nlat),
             "lon0": float(lon[0]),
             "dlon": float(abs(lon[1] - lon[0])) if len(lon) > 1 else 1.0,
             "nlon": int(nlon)}
    land = ESM.land_mask(mgrid)

    # ---- the anomaly scale, worked out over the land ----
    anoms = []
    for length in WINDOWS:
        for a, b in window_sums(len(days), length):
            anoms.append(depth[a:b].sum(axis=0) - clim_days_of[a:b].sum(axis=0))
    anoms.append(depth.sum(axis=0) - clim_days_of.sum(axis=0))
    finite = np.abs(np.concatenate([a[np.isfinite(a)] for a in anoms]))
    on_land = finite[land.ravel()] if land.size == finite.size else finite
    scale = ESM.nice_scale(np.percentile(on_land, 99.5) if on_land.size else 4.0)
    log("the anomaly scale: +-%.1f in" % scale)

    # the mask: where the climate expects essentially no snow, "drier than
    # normal" is not a statement worth making
    clim_total = clim_days_of.sum(axis=0)

    files = {}
    for length in WINDOWS:
        entries = []
        for i, (a, b) in enumerate(window_sums(len(days), length)):
            tot = depth[a:b].sum(axis=0)
            wclim = clim_days_of[a:b].sum(axis=0)
            anom = tot - wclim
            ft = "snowmap_%s_w%d_%02d_total.png" % (TAG, length, i)
            fa = "snowmap_%s_w%d_%02d_anom.png" % (TAG, length, i)
            ESM.write_png(os.path.join(OUT, ft), ESM.quantise_total(tot, levels))
            av = np.array(anom, float)
            av[wclim < PSM.ANOM_MASK_CLIM] = np.nan
            ESM.write_png(os.path.join(OUT, fa), ESM.quantise_anom(av, scale))
            fin = tot[np.isfinite(tot)]
            entries.append({
                "label": "%s - %s" % (day_label(days[a]), day_label(days[b - 1])),
                "start": days[a], "end": days[b - 1], "days": b - a,
                "total": ft, "anom": fa,
                "max": float(np.nanmax(fin)) + 0.0 if fin.size else None,
                "min": float(np.nanmin(fin)) + 0.0 if fin.size else None,
            })
        files[str(length)] = entries

    # ---- the run's total ----
    tot_all = depth.sum(axis=0)
    anom_all = tot_all - clim_total
    ft = "snowmap_%s_total.png" % TAG
    fa = "snowmap_%s_total_anom.png" % TAG
    ESM.write_png(os.path.join(OUT, ft), ESM.quantise_total(tot_all, levels))
    av = np.array(anom_all, float)
    av[clim_total < PSM.ANOM_MASK_CLIM] = np.nan
    ESM.write_png(os.path.join(OUT, fa), ESM.quantise_anom(av, scale))
    fin = tot_all[np.isfinite(tot_all)]
    total = {"total": ft, "anom": fa,
             "max": float(np.nanmax(fin)) + 0.0 if fin.size else None,
             "min": float(np.nanmin(fin)) + 0.0 if fin.size else None,
             "label": "%s - %s" % (day_label(days[0]), day_label(days[-1]))}

    out = {
        "tag": TAG,
        "name": meta.get("name", "ECMWF EC46"),
        "init": init,
        "kind": "windows",
        "members": int(meta.get("members") or 101),
        "grid": mgrid,
        "levels": levels,
        "colors": colors,
        "ramp": colors,
        "lut": lut,
        "anom_colors": anom_colors,
        "anom_lut": ESM.anom_lut(scale, anom_colors,
                                 PSM.ANOM_LEVELS * PSM.unit_mult()),
        "anom_scale": float(scale),
        "anom_available": True,
        # the window lengths the run is read in
        "window_lengths": list(WINDOWS),
        "windows": files,
        "total": total,
        # WHAT THE ANOMALY IS MEASURED AGAINST - and the fact that it is
        # an approximation, which the legend says out loud.
        "anom_note": "against the ERA5 1991-2020 daily snowfall climate - a "
                     "declared approximation, because the EC46 has no "
                     "hindcast of its own to measure against",
        "anom_label": "Anomaly vs the ERA5 climate",
        "source": meta.get("source", ""),
    }
    path = os.path.join(OUT, "snowmap_%s.json" % TAG)
    with open(path, "w") as f:
        json.dump(out, f)
    log("wrote %s: %d five-day window(s), %d seven-day window(s), the run's"
        " total and the run's anomaly"
        % (os.path.relpath(path, HERE), len(files["5"]), len(files["7"])))
    bring_index_forward(out["init"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
