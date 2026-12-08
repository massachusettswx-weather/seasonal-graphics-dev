"""Export the seasonal snowfall fields for the interactive map.

The maps page paints the snowfall on the world, so the browser needs the
field itself - not a picture of it.  This script reads the same monthly
snowfall GRIBs the panels are drawn from, with the same readers and the
same unit arithmetic (metres of water equivalent per second, accumulated
over the month and turned into inches of snow depth with the 10:1 ratio),
and writes one JSON manifest per model for the browser:

    docs/data/snowmap_<tag>.json
    docs/data/snowmap_<tag>_m<k>_total.png     the snowfall
    docs/data/snowmap_<tag>_m<k>_anom.png      the anomaly

WHAT CHANGED FROM THE FIRST VERSION
-----------------------------------
The first version exported a 1 degree box over the eastern United States -
which is what the static panels cover - and painted it on the world.  The
field is now the WHOLE WORLD, on the model's OWN grid: no interpolation,
no resampling, no regridding.  The monthly product of every centre is a
global field at its native resolution (1 degree for most of them), so the
map can be as sharp as the model that made it.

The anomaly is the second half of the job: the field against **the model's
own hindcast climate**, which is the only baseline that is honest for these
systems - the ECCC is genuinely about three times drier than the others,
and that is a model property, not a bug.  Where the model's own climate
expects essentially no snow the anomaly is masked, because "drier than
normal" is not a statement worth making about a place that never sees
snow.

THE RASTER
----------
Each field is written as an 8-bit greyscale PNG, one byte per cell, and
the browser turns the byte into the house colour (the published 0-300 in
snow-depth ladder for the totals, the house brown-white-teal palette for
the anomalies).  A PNG of a smooth field compresses far better than the
same numbers in JSON, and the browser can hand the pixels straight to the
canvas.

usage:  python3 export_snow_map.py
"""
import os
import sys
import json
import shutil
import warnings
import numpy as np
import init_info

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
# THE ARCHIVE BUILDER exports an EARLIER run of a model against a shadow
# tree and a scratch output, so these three can be pointed elsewhere.
# The defaults are the ordinary ones: the models on disk and the site's
# own data directory.
MDIR = os.environ.get("MAP_MDIR") or os.path.join(DATA, "models")
OUT = os.environ.get("MAP_OUT") or os.path.join(HERE, "docs", "data")
STATE_FILE = (os.environ.get("MAP_STATE")
              or os.path.join(DATA, "models_fetched.json"))
# the ARCHIVE: one directory per model and run, so a reader can go back
# to an earlier run and compare it with the current one.  The current
# run's files stay at the top of docs/data (the page already fetches
# them from there); every run that has been superseded is copied under
# docs/data/maps/<tag>/<init>/.
ARCHIVE = os.path.join(OUT, "maps")
ARCHIVE_INDEX = os.path.join(OUT, "maps_index.json")

# the models whose own panels are not published (they are pooled)
POOLED_INTO = init_info.POOLED_INTO

# the C3S systems that go into the multi-model mean (the ECCC counts ONCE,
# as the pooled canSIPS)
# the mean is over these six systems - the same canonical list the audit
# reads (init_info.MULTI_MODEL), so there is one membership and not two
MULTI_MEMBERS = list(init_info.MULTI_MODEL)

# the byte that means "nothing to show here": for the totals it is the top
# of the ladder (over 300 in), for the anomalies it is the mask
OVER = 255


def write_png(path, arr):
    """Write an 8-bit greyscale PNG.  arr is (rows, cols), uint8."""
    from PIL import Image
    im = Image.fromarray(arr, mode="L")
    im.save(path, optimize=True)


def quantise_total(field_in, levels):
    """inches of snow depth -> a byte on the PUBLISHED ladder.

    The published snow-depth ladder is a log scale (0.01 in at the bottom,
    300 in at the top), so the byte is the position on that ladder and not a
    linear scale: a byte of 128 then means the same colour as the middle of
    the colour bar, and a light snowfall still lands in the light end
    instead of being crushed into the first byte.

    0 is white (no snow), 255 is over the top of the ladder.
    """
    lo = float(levels[0])
    hi = float(levels[-1])
    v = np.where(np.isfinite(field_in), field_in, hi)
    t = (np.log10(np.maximum(v, lo)) - np.log10(lo)) / (np.log10(hi) - np.log10(lo))
    out = np.round(np.clip(t, 0.0, 1.0) * 254.0).astype(np.uint8)  # NaN-safe
    out[v > hi] = OVER
    out[v <= 0.0] = 0
    return out


def quantise_anom(field_in, scale):
    """signed anomaly -> 0..254 over +-scale, 255 = masked."""
    a = np.clip((field_in + scale) / (2.0 * scale), 0.0, 1.0) * 254.0
    a = np.where(np.isfinite(a), a, 0.0)
    out = np.round(a).astype(np.uint8)
    out[~np.isfinite(field_in)] = OVER
    out[field_in < -scale] = 0
    out[field_in > scale] = 254
    return out


# --------------------------------------------------------------------------
# the land mask
# --------------------------------------------------------------------------
# The models' "snowfall" over the sea is not a snowfall: it is the
# precipitation the model classified as snow over the water, and the
# house's 10:1 water-equivalent-to-depth ratio turns it into nonsense -
# the SEAS5 puts 48 inches of "snow" on the North Atlantic for the run.
# The static panels never showed it: they are cut to the eastern United
# States, and their own mask (the model's climate expects no snow) covers
# the water inside that box.  A map of the whole world does show it.
#
# So the map paints the field on the land and leaves the sea as sea, and
# the anomaly's colour scale is worked out over the land as well - over
# the sea the anomaly is a large number about a quantity that means
# nothing, and it would swallow the whole scale.
LAND_GEO = os.path.join(DATA, "ne_50m_land.geojson")
_LAND_CACHE = {}


def land_mask(grid):
    """A boolean mask of the land on the model's own grid.

    The same Natural Earth 1:50m land the map page draws its earth from,
    read once per grid and then kept."""
    key = (grid["nlat"], grid["nlon"], grid["lat0"], grid["dlat"],
           grid["lon0"], grid["dlon"])
    if key in _LAND_CACHE:
        return _LAND_CACHE[key]
    from matplotlib.path import Path
    gj = json.load(open(LAND_GEO))
    polys, verts = [], []
    for feat in gj.get("features", []):
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates")
        if not coords:
            continue
        parts = coords if geom.get("type") == "MultiPolygon" else [coords]
        for poly in parts:
            for ring in poly:
                pts = np.asarray(ring, dtype=float)
                if len(pts) < 3:
                    continue
                verts.append(pts)
                polys.append(Path(pts))
    la = grid["lat0"] - np.arange(grid["nlat"]) * grid["dlat"]
    lo = grid["lon0"] + np.arange(grid["nlon"]) * grid["dlon"]
    LON, LAT = np.meshgrid(lo, la)
    pts = np.column_stack([LON.ravel(), LAT.ravel()])
    inside = np.zeros(len(pts), bool)
    for path in polys:
        inside |= path.contains_points(pts)
    m = inside.reshape(LAT.shape)
    _LAND_CACHE[key] = m
    return m


def nice_scale(v, floor=4.0):
    """A round number for the anomaly scale, so the legend reads well."""
    if not np.isfinite(v) or v <= 0:
        return floor
    for m in (1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.5, 10.0):
        c = m * 10.0 ** np.floor(np.log10(v))
        if c >= v:
            return max(c, floor)
    return max(10.0 ** (np.floor(np.log10(v)) + 1), floor)


def ladder_lut(levels, colors):
    """The 256-entry table: the quantised byte -> the colour the STATIC
    panels give it.

    The byte is the position on the published ladder (0.01 in at the
    bottom, 300 in at the top).  The static panels turn a value into a
    bucket with BoundaryNorm(clip=True), so over the top of the ladder is
    the TOP COLOUR and not a hole, and a trace of snow is the bottom
    colour.  This table makes exactly the same decision for every cell,
    which is what makes the interactive map the same map as the static
    panels and not merely a map of the same data.
    """
    from matplotlib.colors import ListedColormap, BoundaryNorm, to_hex
    cmap = ListedColormap(colors, name="snow_depth")
    norm = BoundaryNorm(levels, cmap.N, clip=True)
    lo, hi = float(levels[0]), float(levels[-1])
    # the bottom bucket is "no snow", and on the map that is the earth
    # showing through and not a white fringe round every snow field.
    # It has to be EXACTLY the colour the browser looks for, or the
    # fringe comes back.
    none = to_hex(cmap(norm(lo)))
    lut = []
    for b in range(256):
        if b >= OVER:
            lut.append(colors[-1])          # over the top of the ladder
            continue
        t = b / 254.0
        v = 10 ** (np.log10(lo) + t * (np.log10(hi) - np.log10(lo)))
        c = to_hex(cmap(norm(v)))
        lut.append("#ffffff" if c == none else c)
    return lut


def anom_lut(scale, colors, levels):
    """The anomaly's own table: the quantised byte -> the colour the STATIC
    panels give it.

    The panels draw the anomaly with their own BoundaryNorm over
    ANOM_LEVELS, so the colour of a cell is decided by the VALUE the byte
    stands for, not by where the byte sits in a ramp.  The map holds the
    byte, so the table is built here - byte -> value -> bucket -> colour -
    with the panels' own norm.  A ramp of our own would have been the
    map reading as a different product from the static panels.
    """
    from matplotlib.colors import ListedColormap, BoundaryNorm, to_hex
    cmap = ListedColormap(colors, name="house")
    norm = BoundaryNorm(levels, cmap.N, clip=True)
    lut = []
    for b in range(256):
        if b >= OVER:
            lut.append(colors[0])          # masked: the browser makes it clear
            continue
        v = (b / 254.0) * 2.0 * scale - scale
        lut.append(to_hex(cmap(norm(v))))
    return lut


def house_palette():
    """The house colours the browser needs: the published snow-depth ladder
    for the totals, and the house brown-white-teal palette for the
    anomalies.

    The browser is given the ladder's own table, bucket for bucket.  An
    interpolated ramp of its own was what made the first version of the
    map read as a different product from the static panels - softer greys,
    muddied blues, and a magenta that was not the published one.
    """
    import plot_snow_models as PSM
    from plot_snow_totals import boost_saturation

    d = json.load(open(os.path.join(DATA, "snow_depth_scale.json")))
    levels = list(reversed(list(d["levels"])))         # ascending
    colors = list(reversed(list(boost_saturation(list(d["colors"])))))
    colors[0] = "#ffffff"          # zero snowfall is white

    anom_colors = [c for c in PSM.anom_cmap().colors]
    return levels, colors, ladder_lut(levels, colors), anom_colors


def write_index(tags, state):
    """The list the maps page reads to build its model picker.

    ONE place writes it.  The page's picker is built from this file, so a
    model that is listed but not there is a broken entry in the picker (and
    a 404 for its rasters) - and that is exactly what a test run that
    leaves its own model behind used to publish.

    A MODEL WHOSE EXPORT IS ALREADY ON DISK IS KEPT, even when this run
    did not export it.  The working tree is disposable: the model's GRIB
    can be gone while its rasters and manifest are still committed, and
    the picker must not lose a model just because the source data is
    missing for the moment.  The exporter used to write the index from
    this run's summary alone, so every rebuild dropped every model whose
    GRIB was not on disk - and that is how the ECMWF's export was lost
    even though it had been made.  The rule is the same one the queue
    learned: the list is the WHOLE set, and the "is it there?" check is
    separate.
    """
    # everything this run exported, plus everything that is already on
    # disk with its rasters beside it
    keep = list(tags)
    for fn in sorted(os.listdir(OUT)):
        if not fn.startswith("snowmap_") or not fn.endswith(".json"):
            continue
        if fn == "snowmap_tags.json":
            continue
        tag = fn[len("snowmap_"):-len(".json")]
        if tag in keep:
            continue
        # A MEMBER OF THE MULTI-MODEL MEAN is not a card.  Its rasters can
        # be on disk from a run before the split, and the rule above keeps
        # whatever is on disk - but the picker must not offer a second
        # ECCC entry, so the member is dropped here as well.
        if tag in init_info.MEMBER_ONLY:
            continue
        # it counts only if its rasters are there too - a manifest with no
        # PNGs is a broken entry in the picker
        man = os.path.join(OUT, fn)
        try:
            m = json.load(open(man))
        except Exception:
            continue
        files = []
        for lead in m.get("leads", []):
            for k in ("total", "anom"):
                if lead.get(k):
                    files.append(lead[k])
        # the total's own entry carries the field's RANGE as well as the
        # two file names, and a number is not a file - so only the names
        # are collected
        for k in ("total", "anom"):
            v = (m.get("total") or {}).get(k)
            if isinstance(v, str):
                files.append(v)
        if not files or not all(os.path.exists(os.path.join(OUT, f))
                                for f in files):
            continue
        keep.append(tag)
    index = []
    for tag in keep:
        meta = state.get(tag, {})
        # THE NAME AND THE INIT OF A MODEL THAT IS NOT A SEASONAL ONE.
        # The fetch state knows the seasonal models; the EC46 is a 46-day
        # run and has no entry there, so the picker was calling it
        # "ec46" with no init.  Its own manifest knows both.
        name = meta.get("name")
        init = meta.get("init", "")
        if not name or not init:
            try:
                man = json.load(open(os.path.join(OUT,
                                                 "snowmap_%s.json" % tag)))
                name = name or man.get("name")
                init = init or man.get("init", "")
            except Exception:
                pass
        index.append({"tag": tag,
                      "name": "C3S Multi-Model Mean" if tag == "c3s-multi"
                      else (name or tag),
                      "init": init})

    # THE ORDER OF THE PICKER IS THE ORDER THE PAGE OPENS IN: the page
    # loads the FIRST model in this file, so the multi-model mean has to
    # be first for it to be what a reader sees when the page opens.
    # It also belongs at the top of the list on its own merits - it is
    # the product the whole site is about, and the mean of every centre
    # is the one card a reader should land on.
    #
    # The rest of the list is put in a fixed order rather than the order
    # the export happened to run in, so the picker does not reshuffle
    # itself between rebuilds (the multi-model is built last, and used
    # to land at the bottom of the list).
    index.sort(key=lambda m: (0 if m["tag"] == "c3s-multi" else 1,
                               m["name"].lower()))
    with open(os.path.join(OUT, "snowmap_tags.json"), "w") as f:
        json.dump(index, f)
    with open(os.path.join(DATA, "snowmap_tags.json"), "w") as f:
        json.dump([t["tag"] for t in index], f)
    return index


def archive_run(tag, init):
    """Keep this run's exports so a reader can go back to them later.

    THE MAP IS THE CURRENT RUN; THE ARCHIVE IS EVERY RUN THAT CAME
    BEFORE.  Without this the site can only ever show one run: each
    export overwrites the last one's manifest and rasters, so a reader
    who wants to see what the November run said has nothing to look at.

    The copy lives in docs/data/maps/<tag>/<init>/ with the same file
    names inside it, and the manifest's own paths are rewritten to point
    there - so an archived manifest is read exactly like the current one.

    A run with no init date is not archived: the multi-model mean was
    written without one for a long time, and an archive entry with no
    date cannot be told apart from another.
    """
    if not init:
        return None
    src_man = os.path.join(OUT, "snowmap_%s.json" % tag)
    if not os.path.exists(src_man):
        return None
    try:
        man = json.load(open(src_man))
    except Exception:
        return None
    d = os.path.join(ARCHIVE, tag, init)
    os.makedirs(d, exist_ok=True)
    names = []
    for m in man.get("months", []):
        for k in ("total", "anom", "avg3_total", "avg3_anom"):
            if m.get(k):
                names.append(m[k])
    for k in ("total", "anom"):
        if (man.get("total") or {}).get(k):
            names.append(man["total"][k])
    for fn in names:
        s = os.path.join(OUT, fn)
        if os.path.exists(s):
            shutil.copyfile(s, os.path.join(d, fn))
    rel = "maps/%s/%s" % (tag, init)
    for m in man.get("months", []):
        for k in ("total", "anom", "avg3_total", "avg3_anom"):
            if m.get(k):
                m[k] = "%s/%s" % (rel, m[k])
    for k in ("total", "anom"):
        if (man.get("total") or {}).get(k):
            man["total"][k] = "%s/%s" % (rel, man["total"][k])
    man["archived"] = True
    with open(os.path.join(d, "snowmap_%s.json" % tag), "w") as f:
        json.dump(man, f)
    return {"tag": tag, "init": init}


def write_archive_index():
    """The list of runs the page's archive picker reads.

    It is rebuilt from what is on disk, the same rule the model index
    follows: the current run (its manifest at the top of docs/data) and
    every archived run (a directory under docs/data/maps).  The current
    run comes first, then the archives newest first.
    """
    runs = []
    for fn in sorted(os.listdir(OUT)):
        if not fn.startswith("snowmap_") or not fn.endswith(".json"):
            continue
        if fn == "snowmap_tags.json":
            continue
        tag = fn[len("snowmap_"):-len(".json")]
        try:
            man = json.load(open(os.path.join(OUT, fn)))
        except Exception:
            continue
        runs.append({"tag": tag, "init": man.get("init", ""),
                     "name": man.get("name", tag), "current": True,
                     "manifest": fn})
    if os.path.isdir(ARCHIVE):
        for tag in sorted(os.listdir(ARCHIVE)):
            td = os.path.join(ARCHIVE, tag)
            if not os.path.isdir(td):
                continue
            # the run that is on disk at the top of docs/data is the
            # CURRENT one, and the index already lists it - the copy under
            # maps/ is the same run and would show up twice
            cur = ""
            for r in runs:
                if r["tag"] == tag and r["current"]:
                    cur = r["init"]
                    break
            for init in sorted(os.listdir(td), reverse=True):
                if init == cur:
                    continue
                p = os.path.join(td, init, "snowmap_%s.json" % tag)
                if not os.path.exists(p):
                    continue
                try:
                    man = json.load(open(p))
                except Exception:
                    continue
                runs.append({"tag": tag, "init": init,
                             "name": man.get("name", tag), "current": False,
                             "manifest": "maps/%s/%s/snowmap_%s.json"
                                        % (tag, init, tag)})
    with open(ARCHIVE_INDEX, "w") as f:
        json.dump(runs, f, indent=1)
    return runs


def main():
    import plot_snow_models as PSM
    from plot_snow_ref import MONTH_NAMES

    os.makedirs(OUT, exist_ok=True)
    state_p = STATE_FILE
    state = json.load(open(state_p)) if os.path.exists(state_p) else {}

    levels, colors, lut, anom_colors = house_palette()

    # the models we can export, and the global fields they produced
    exported = {}
    summary = []

    for tag, meta in sorted(state.items()):
        if tag in POOLED_INTO:
            continue
        if tag in init_info.MEMBER_ONLY:
            # a member of the multi-model mean, not a card: the map page
            # picks its models from the index below, and a member of the
            # mean there would be a second ECCC entry
            continue
        d = os.path.join(MDIR, tag)
        # the map is the WHOLE WORLD.  The centres that serve a global
        # field already have one; the NOAA systems are read over a box for
        # the panels, so their global field is written beside it as
        # snowfall_monthly_global.npz and is preferred here.
        fg = os.path.join(d, "snowfall_monthly_global.npz")
        cg = os.path.join(d, "snowfall_hindcast_global.npz")
        if not os.path.exists(fg):
            fg = os.path.join(d, "snowfall_monthly.grib")
            cg = os.path.join(d, "snowfall_hindcast.grib")
            if not os.path.exists(fg):
                fg = os.path.join(d, "snowfall_monthly.npz")
                cg = os.path.join(d, "snowfall_hindcast.npz")
        if not os.path.exists(fg):
            print("skip %s (no snowfall)" % tag)
            continue
        by_step = PSM.read_snowfall(fg)
        if not by_step:
            print("skip %s (unreadable)" % tag)
            continue
        ext = {}
        xp = os.path.join(d, "snowfall_ext.npz")
        if os.path.exists(xp):
            try:
                ext = PSM.read_extended(xp)
            except Exception as e:
                print("  %s: no extended months (%s)" % (tag, e))

        yms = [ym for ym in sorted(by_step) if PSM.month_end(ym) < PSM.SNOW_END]
        ext_yms = [ym for ym in sorted(ext)
                   if ym not in yms and PSM.month_end(ym) < PSM.SNOW_END
                   and (not ext[ym][3] or ext[ym][3] >= 20)]
        yms = yms + ext_yms
        if not yms:
            print("skip %s (nothing before the end)" % tag)
            continue

        lats0, lons0, order = PSM.grid_axes(by_step[yms[0]][0])

        # the model's OWN hindcast climate - the only honest baseline
        clim = {}
        has_clim = False
        if os.path.exists(cg):
            for step, ym, la0, lo0, v in PSM.read_any(cg):
                clim.setdefault(ym, []).append((la0, lo0, v))
            has_clim = bool(clim)
        if not has_clim:
            print("  %s: no hindcast climate - the anomaly cannot be drawn"
                  % tag, flush=True)
        # and what it is, when it is not the model's own: the two cards
        # with no hindcast of their own measure against ERA5's, which is
        # a declared approximation and has to be named on the map.
        base = PSM.clim_baseline(cg) if has_clim else None

        monthly_in = []
        labels = []
        for ym in yms:
            y, m = ym
            days = PSM.month_len(y, m)
            if ym in ext_yms:
                la, lo, v, nd = ext[ym]
                ens = PSM.interp_to(lats0, lons0, la, lo, v)
                field = ens * 1000.0 / 25.4 * PSM.SNOW_RATIO
            else:
                recs = by_step[ym]
                stack = np.array([PSM.to_2d(r, lats0, lons0, order)
                                  for r in recs])
                ens = stack.mean(axis=0)
                field = ens * days * 86400.0 * 1000.0 / 25.4 * PSM.SNOW_RATIO
            monthly_in.append(field)
            labels.append("%s %d" % (MONTH_NAMES[m - 1], y))

        total_in = np.sum(np.array(monthly_in), axis=0)

        # the anomaly against the model's own climate, month by month
        anom_in = []
        clim_in = []
        for k, ym in enumerate(yms):
            y, m = ym
            if ym not in clim:
                anom_in.append(np.full_like(monthly_in[k], np.nan))
                clim_in.append(np.zeros_like(monthly_in[k]))
                continue
            recs = clim[ym]
            stack = np.array([PSM.to_2d(r, lats0, lons0, order) for r in recs])
            cm = stack.mean(axis=0)
            days = PSM.month_len(y, m)
            cm_in = cm * days * 86400.0 * 1000.0 / 25.4 * PSM.SNOW_RATIO
            clim_in.append(cm_in)
            anom_in.append(monthly_in[k] - cm_in)
        # The run total's anomaly is the sum of the monthly anomalies - but
        # only of the months that HAVE a climate.  A month with no climate
        # contributes NaN, and np.sum() of a NaN is NaN, so the whole run
        # total came out masked and the map's "Total" button showed an
        # empty field with a diagonal line across it.
        #
        # So the sum skips the months with no climate, and the run total
        # is the anomaly over the months it can be measured on.  The
        # number of months is carried in the manifest so the caption can
        # say how many the total covers.
        have_clim = np.array([ym in clim for ym in yms])
        if have_clim.any():
            anom_stack = np.array(anom_in)
            clim_stack = np.array(clim_in)
            total_anom = np.nansum(np.where(have_clim[:, None, None],
                                            anom_stack, 0.0), axis=0)
            total_clim = np.sum(np.where(have_clim[:, None, None],
                                         clim_stack, 0.0), axis=0)
            # where NO month has a climate there is no anomaly to show
            total_anom = np.where(have_clim.any(), total_anom, np.nan)
        else:
            total_anom = np.full_like(np.array(anom_in[0]), np.nan)
            total_clim = np.zeros_like(np.array(anom_in[0]))

        # the anomaly scale: a round number that covers the field, so the
        # legend is readable and the timeline does not rescale as it moves
        #
        # THE SCALE IS WORKED OUT OVER THE LAND.  Over the sea the
        # anomaly is a large number about a quantity that means nothing
        # (the model's ocean "snowfall" is precipitation classified as
        # snow, and the 10:1 depth ratio makes it enormous), and the sea
        # is most of the world: left in, it swallows the whole scale and
        # the continents come out washed out.
        mgrid = {"lat0": float(lats0[0]),
                 "dlat": float(abs(lats0[1] - lats0[0])) if len(lats0) > 1 else 1.0,
                 "nlat": int(len(lats0)),
                 "lon0": float(lons0[0]),
                 "dlon": float(abs(lons0[1] - lons0[0])) if len(lons0) > 1 else 1.0,
                 "nlon": int(len(lons0))}
        land = land_mask(mgrid)
        finite = np.abs(np.concatenate([a[np.isfinite(a)] for a in anom_in]
                                       + [total_anom[np.isfinite(total_anom)]]))
        on_land = finite[land.ravel()] if land.size == finite.size else finite
        scale = nice_scale(np.percentile(on_land, 99.5) if on_land.size else 4.0)
        # the mask is the model's OWN climate for the month the anomaly is
        # about: a place where the model expects no snow in December is not
        # "drier than normal in December", whatever it does in January
        masks = [c < PSM.ANOM_MASK_CLIM for c in clim_in]
        mask = total_clim < PSM.ANOM_MASK_CLIM

        # ---- the THREE-MONTH WINDOWS ----
        # The house already publishes these: the overlapping three-month
        # windows of the run, named for their three months (NDJ, DJF,
        # JFM, FMA), and the anomaly in them is the MEAN per month - the
        # panels say "in w.e. 3-month mean", because an anomaly summed
        # over three months is unreadable.  The map did not carry them.
        #
        # The window STARTS at the month it belongs to, which is how the
        # house's four windows sit: plot_snow_ref.py builds
        #   (0, 1, 2, "NDJ"), (1, 2, 3, "DJF"),
        #   (2, 3, 4, "JFM"), (3, 4, 5, "FMA")
        # so November's window is Nov-Dec-Jan and February's is
        # Feb-Mar-Apr.  A run of six months has four full windows; the
        # last two months have none, and the page says so.
        win3 = []
        for k in range(len(yms)):
            j0 = k
            j1 = k + 2
            win = list(range(j0, j1 + 1))
            # the house publishes FOUR windows of a run (NDJ, DJF, JFM,
            # FMA) and no more, so a longer run does not get a fifth
            full = (j1 < len(yms)) and (k < 4)
            if not full:
                # the last two months of a run have no full window
                win3.append(None)
                continue
            avg3_total = np.sum(np.array([monthly_in[j] for j in win]), axis=0)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                avg3_anom = np.nanmean(np.array([anom_in[j] for j in win]),
                                       axis=0)
                avg3_clim = np.nanmean(np.array([clim_in[j] for j in win]),
                                       axis=0)
            # the label names the window the way the house names it: the
            # three months' own first letters - NDJ, DJF, JFM, FMA
            win3.append({"total": avg3_total, "anom": avg3_anom,
                         "clim": avg3_clim,
                         "label": "".join(labels[j][0] for j in win),
                         "months": len(win),
                         "full": full})

        # ---- write the rasters ----
        files = []
        for k, lab in enumerate(labels):
            fn_t = "snowmap_%s_m%02d_total.png" % (tag, k + 1)
            fn_a = "snowmap_%s_m%02d_anom.png" % (tag, k + 1)
            write_png(os.path.join(OUT, fn_t),
                      quantise_total(monthly_in[k], levels))
            a = np.array(anom_in[k], dtype=float)
            a[masks[k]] = np.nan
            write_png(os.path.join(OUT, fn_a), quantise_anom(a, scale))
            # THE THREE-MONTH PAIR: the window's accumulation and the
            # window's anomaly as a mean per month.  Only the months with
            # a FULL window carry one - the house publishes four windows
            # for a six-month run, not six.
            fn_3t = "snowmap_%s_m%02d_avg3_total.png" % (tag, k + 1)
            fn_3a = "snowmap_%s_m%02d_avg3_anom.png" % (tag, k + 1)
            entry = {"ym": "%04d-%02d" % yms[k], "label": lab,
                     "total": fn_t, "anom": fn_a}
            # THE FIELD'S OWN RANGE.  The legend's ladder is the published
            # 0-300 in scale, and a single month of snow never comes near
            # the top of it - so the legend used to quote a scale the
            # picture never reached, and the reader's own numbers and the
            # graphic beside them disagreed.  The range is written here so
            # the legend can say what is actually on the map.
            fin = monthly_in[k][np.isfinite(monthly_in[k])]
            if fin.size:
                entry["max"] = float(np.nanmax(fin))
                entry["min"] = float(np.nanmin(fin))
            if win3[k] is not None:
                write_png(os.path.join(OUT, fn_3t),
                          quantise_total(win3[k]["total"], levels))
                a3 = np.array(win3[k]["anom"], dtype=float)
                a3[win3[k]["clim"] < PSM.ANOM_MASK_CLIM] = np.nan
                write_png(os.path.join(OUT, fn_3a), quantise_anom(a3, scale))
                entry["avg3_total"] = fn_3t
                entry["avg3_anom"] = fn_3a
                fin3 = win3[k]["total"][np.isfinite(win3[k]["total"])]
                if fin3.size:
                    entry["avg3_max"] = float(np.nanmax(fin3))
                    entry["avg3_min"] = float(np.nanmin(fin3))
                entry["avg3_label"] = win3[k]["label"]
                entry["avg3_months"] = win3[k]["months"]
            # THIS lead month's own key - the outer loop's ym is the LAST
            # month of the model, so every entry of the list used to carry
            # the same one and the manifest said the wrong thing
            files.append(entry)
        fn_t = "snowmap_%s_m00_total.png" % tag
        fn_a = "snowmap_%s_m00_anom.png" % tag
        write_png(os.path.join(OUT, fn_t), quantise_total(total_in, levels))
        ta = np.array(total_anom, dtype=float)
        ta[mask] = np.nan
        write_png(os.path.join(OUT, fn_a), quantise_anom(ta, scale))

        init = meta.get("init") or ""
        # the run total's own range, for the legend
        total_range = {}
        fint = total_in[np.isfinite(total_in)]
        if fint.size:
            total_range = {"max": float(np.nanmax(fint)),
                           "min": float(np.nanmin(fint))}
        out = {
            "tag": tag,
            "name": meta.get("name", tag),
            "init": init,
            # the number of members the mean is made of: the .npz fields
            # carry the ensemble MEAN, so the file holds one "member" - the
            # real count comes from the registry
            "members": int(meta.get("members") or len(by_step[yms[0]])),
            # the model's own grid, north to south and west to east
            "grid": {"lat0": float(lats0[0]), "dlat": float(abs(lats0[1] - lats0[0]))
                     if len(lats0) > 1 else 1.0,
                     "nlat": int(len(lats0)),
                     "lon0": float(lons0[0]), "dlon": float(abs(lons0[1] - lons0[0]))
                     if len(lons0) > 1 else 1.0,
                     "nlon": int(len(lons0))},
            "levels": levels,
            "colors": colors,
            "ramp": colors,          # the legend bar: the published ladder
            "lut": lut,
            "anom_colors": anom_colors,
            "anom_lut": anom_lut(scale, anom_colors,
                                 PSM.ANOM_LEVELS * PSM.unit_mult()),
            "anom_scale": float(scale),
            "anom_available": bool(has_clim),
            # WHAT THE ANOMALY IS MEASURED AGAINST.  The legend used to
            # say "the model's own hindcast climate" for every model, and
            # that is a lie for the two cards whose baseline is ERA5's
            # (a declared approximation).  The declaration is read out of
            # the climatology file's own metadata, so the map, the panel
            # and the card all say the same thing.  A model with no
            # declaration is measured against its own hindcast, and the
            # legend's default wording is right for it.
            "months": files,
            "total": dict({"total": fn_t, "anom": fn_a}, **total_range),
        }
        if base:
            out["anom_label"] = base["label"]
            out["anom_note"] = base["note"]
        path = os.path.join(OUT, "snowmap_%s.json" % tag)
        with open(path, "w") as f:
            json.dump(out, f)
        size = os.path.getsize(path) / 1024.0
        png = sum(os.path.getsize(os.path.join(OUT, f[k])) for f in files
                  for k in ("total", "anom")) / 1024.0
        print("  %-16s %d months, grid %dx%d, manifest %.0f kB, rasters %.0f kB"
              % (tag, len(yms), len(lats0), len(lons0), size, png))
        summary.append(tag)
        exported[tag] = {"months": files, "grid": out["grid"],
                         "anom_available": bool(has_clim),
                         # the lead months this model reaches, so the
                         # multi-model mean can take the months EVERY
                         # member has
                         "months_ym": ["%04d-%02d" % ym for ym in yms],
                         "monthly_in": monthly_in, "total_in": total_in,
                         "anom_in": anom_in, "total_anom": total_anom,
                         "total_clim": total_clim}

    # ---- the C3S multi-model mean, on the same grid ----
    #
    # THE MEAN IS NOT DRAWN FROM A MIXED SET.  The mean is the average
    # of its members, so every member has to be on the same init -
    # otherwise it is an average of two months.  The members move on
    # their own release clocks, so there is a window every month where
    # they are on two inits; in that window the mean is simply not
    # drawn, and the map's mean stays the one that is already
    # published, until every member has moved.
    member_inits = sorted(set(state.get(t, {}).get("init")
                              for t in MULTI_MEMBERS
                              if state.get(t, {}).get("init")))
    if len(member_inits) > 1:
        print("  c3s-multi: the members are on %s - the mean is NOT drawn "
              "from a mixed set" % ", ".join(member_inits))
    elif all(t in exported for t in MULTI_MEMBERS):
        tag = "c3s-multi"
        ref = exported[MULTI_MEMBERS[0]]
        # The members do not all reach as far: the ECMWF carries on past
        # the sixth lead month with its extension, so it has seven months
        # where the others have six.  The mean is taken over the months
        # EVERY member has - a mean over months that only some of them
        # reach would be a mean of different things.
        #
        # The months are keyed by their "YYYY-MM" string, which is what
        # the manifest carries.
        common = None
        for t in MULTI_MEMBERS:
            have = set(exported[t]["months_ym"])
            common = have if common is None else (common & have)
        common = sorted(common) if common else []
        if not common:
            print("  c3s-multi: the members share no lead month")
        else:
            idx = {t: [exported[t]["months_ym"].index(ym)
                       for ym in common]
                   for t in MULTI_MEMBERS}
            # THE MONTH INDEX MUST NOT BE SHADOWED.  This used to be
            #     [exported[t]["monthly_in"][k]
            #      for t, k in zip(MULTI_MEMBERS, idx[t])]
            # and the inner `for t, k in ...` binds ITS OWN k - so every
            # month got the same six fields: November's ECMWF, December's
            # UKMO, January's METFR and so on.  The six monthly rasters
            # came out byte-identical, and the run total was six times
            # that same blend.  The member's own index for THIS month is
            # idx[t][k], and nothing else.
            monthly = [np.mean([exported[t]["monthly_in"][idx[t][k]]
                                for t in MULTI_MEMBERS], axis=0)
                       for k in range(len(common))]
            total = np.sum(np.array(monthly), axis=0)
            # the mean of the members' anomalies: a member that is masked
            # (no snow expected) must not take the mean down with it
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                # the same shadowing, and the same fix: the member's own
                # index for this month is idx[t][k]
                anoms = [np.nanmean([exported[t]["anom_in"][idx[t][k]]
                                     for t in MULTI_MEMBERS], axis=0)
                         for k in range(len(common))]
                total_anom = np.nanmean([exported[t]["total_anom"]
                                         for t in MULTI_MEMBERS], axis=0)
            # the mask follows the MEAN climate, not the members' own masks:
            # the mean model expects snow wherever enough of the members do
            #
            # The mean is over the members that HAVE a climate.  A member
            # without one contributes zeros, and zeros say "the model
            # expects no snow here", so including them washed the mean
            # climate down and the mask came out with nothing masked at
            # all.  The members with no climate are simply left out of
            # the mean.
            with_clim = [t for t in MULTI_MEMBERS
                         if exported[t].get("anom_available")]
            if with_clim:
                total_clim = np.mean([exported[t]["total_clim"]
                                      for t in with_clim], axis=0)
            else:
                total_clim = np.zeros_like(exported[ref]["total_clim"])
            finite = np.abs(np.concatenate([a[np.isfinite(a)] for a in anoms]
                                           + [total_anom[np.isfinite(total_anom)]]))
            # over the land only: the sea's numbers are about nothing
            # (see the per-model scale above)
            land = land_mask(ref["grid"])
            on_land = finite[land.ravel()] if land.size == finite.size else finite
            scale = nice_scale(np.percentile(on_land, 99.5) if on_land.size else 4.0)
            # the mask is the model's OWN climate for the month the anomaly
            # is about: a place where the model expects no snow in December
            # is not "drier than normal in December", whatever it does in
            # January
            masks = [c < PSM.ANOM_MASK_CLIM for c in clim_in]
            mask = total_clim < PSM.ANOM_MASK_CLIM
            files = []
            for k, ym in enumerate(common):
                lab = None
                for t in MULTI_MEMBERS:
                    for f in exported[t]["months"]:
                        if f["ym"] == ym:
                            lab = f["label"]
                            break
                    if lab:
                        break
                fn_t = "snowmap_%s_m%02d_total.png" % (tag, k + 1)
                fn_a = "snowmap_%s_m%02d_anom.png" % (tag, k + 1)
                write_png(os.path.join(OUT, fn_t), quantise_total(monthly[k], levels))
                write_png(os.path.join(OUT, fn_a), quantise_anom(anoms[k], scale))
                # THE THREE-MONTH PAIR, on the same terms as every other
                # model: the window's accumulation, and the window's
                # anomaly as a mean per month (the house's own 3-month
                # panels are "in w.e. 3-month mean").  The window STARTS
                # at its month - the house's own four windows are
                # NDJ, DJF, JFM, FMA - so only the months with a full
                # window carry one.
                j0 = k
                j1 = k + 2
                win = list(range(j0, j1 + 1))
                full = (j1 < len(common)) and (k < 4)
                entry = {"ym": ym, "label": lab,
                         "total": fn_t, "anom": fn_a}
                if full:
                    avg3_total = np.sum(np.array([monthly[j] for j in win]),
                                        axis=0)
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", RuntimeWarning)
                        avg3_anom = np.nanmean(np.array([anoms[j] for j in win]),
                                               axis=0)
                        avg3_clim = np.nanmean(np.array([clim_in[j] for j in win]),
                                               axis=0)
                    fn_3t = "snowmap_%s_m%02d_avg3_total.png" % (tag, k + 1)
                    fn_3a = "snowmap_%s_m%02d_avg3_anom.png" % (tag, k + 1)
                    write_png(os.path.join(OUT, fn_3t),
                              quantise_total(avg3_total, levels))
                    a3 = np.array(avg3_anom, dtype=float)
                    a3[avg3_clim < PSM.ANOM_MASK_CLIM] = np.nan
                    write_png(os.path.join(OUT, fn_3a), quantise_anom(a3, scale))
                    # the label names the window the way the house names
                    # it: the three months' own first letters
                    wlab = []
                    for j in win:
                        lbl = None
                        for t in MULTI_MEMBERS:
                            for f in exported[t]["months"]:
                                if f["ym"] == common[j]:
                                    lbl = f["label"]
                                    break
                            if lbl:
                                break
                        wlab.append(lbl or "")
                    entry["avg3_total"] = fn_3t
                    entry["avg3_anom"] = fn_3a
                    entry["avg3_label"] = "".join(x[0] for x in wlab)
                    entry["avg3_months"] = len(win)
                files.append(entry)
            fn_t = "snowmap_%s_m00_total.png" % tag
            fn_a = "snowmap_%s_m00_anom.png" % tag
            write_png(os.path.join(OUT, fn_t), quantise_total(total, levels))
            # the run total's anomaly is masked where the mean climate
            # expects no snow, exactly as the monthly ones are
            ta = np.array(total_anom, dtype=float)
            ta[mask] = np.nan
            write_png(os.path.join(OUT, fn_a), quantise_anom(ta, scale))
            out = {
                "tag": tag,
                "name": "C3S Multi-Model Mean",
                # the mean of several centres has no init of its own, so
                # it takes the newest of the inits that went into it -
                # otherwise the archive cannot tell one run of the mean
                # from another.
                "init": (state.get(tag, {}) or {}).get("init", ""),
                "members": 6,
                "grid": ref["grid"],
                "levels": levels, "colors": colors, "ramp": colors,
                "lut": lut,
                "anom_colors": anom_colors,
                "anom_lut": anom_lut(scale, anom_colors,
                                     PSM.ANOM_LEVELS * PSM.unit_mult()),
                "anom_scale": float(scale),
                "anom_available": all(exported[t].get("anom_available", False)
                                      for t in MULTI_MEMBERS),
                "months": files,
                "total": {"total": fn_t, "anom": fn_a},
            }
            with open(os.path.join(OUT, "snowmap_%s.json" % tag), "w") as f:
                json.dump(out, f)
            print("  %-16s %d months, multi-model mean" % (tag, len(files)))
            summary.append(tag)

    # the list the maps page reads to build its model picker
    write_index(summary, state)
    # THE ARCHIVE: every run's exports are kept, so the page can offer a
    # reader the runs that came before this one.  The archive is written
    # AFTER the current run's files, because it copies them.
    for tag in summary:
        try:
            archive_run(tag, (state.get(tag, {}) or {}).get("init", ""))
        except Exception as e:                       # noqa: BLE001
            print("  %-16s the archive failed: %s" % (tag, str(e)[:70]))
    runs = write_archive_index()
    print("exported %d models, %d runs in the archive"
          % (len(summary), len(runs)))


if __name__ == "__main__":
    main()
