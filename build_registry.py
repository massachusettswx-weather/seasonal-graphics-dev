"""Assemble docs/data/models.json + models_public.json from the rendered assets.

Walks output/ for the rendered snowfall panels (accumulation totals, monthly
totals, monthly anomalies) and output/ for the 10 hPa SPV charts, copies them
into docs/assets/, and writes the registry the site reads.

Run after any re-render:  python3 build_registry.py
"""
import os, re, json, shutil, time, subprocess

import init_info
from snow_baseline import ERA5_BASELINE, clim_baseline
# THE INIT OF EVERY PRODUCT OF A MODEL, read out of the files themselves.
# The same reader the init audit uses, so the registry and the gate ask
# the same question of the same files.
try:
    from audit_inits import products as product_inits
except Exception:                       # the audit is a script; this only
    product_inits = None                # keeps the build from stopping

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
SITE = os.path.join(HERE, "docs")
ASSETS = os.path.join(SITE, "assets")
MAPDIR = os.path.join(ASSETS, "maps")

ENSODIR = os.path.join(SITE, "assets", "enso")
os.makedirs(ENSODIR, exist_ok=True)
SPVDIR = os.path.join(ASSETS, "spv")
DATA = os.path.join(SITE, "data")
MDIR = os.path.join(HERE, "data", "models")


# THE POLAR-CAP CHARTS THE GENERAL BUILD OWNS.  The other three have
# their own publishers and their own nightly jobs.
try:
    from build_polar_charts import OWNED as OWNED_POLAR
except Exception:                       # the list is a constant; this only
    OWNED_POLAR = ("ecmwf-seas5",)      # keeps the build from stopping
# AND THE THREE THAT HAVE THEIR OWN PUBLISHER.
NARROW_POLAR = init_info.NARROW_POLAR


def anomaly_baseline(tag):
    """What this card's anomaly is measured against, in the card's words.

    THE CAPTION USED TO SAY "anomaly vs this model's own hindcast
    climate" for every model, and that is a lie for the cards whose
    baseline is ERA5's (a declared approximation, because the model has
    no hindcast of its own).  The declaration is read out of the
    climatology file's own metadata - the same place the map's legend and
    the panel's descriptor read it from, so the three cannot drift apart.

    THE DECLARATION IS READ FROM THE PUBLISHED MAP MANIFEST AS WELL.
    The climatology file lives in data/models/, which is NOT IN GIT, so a
    build on a tree without the working data found no declaration at all
    and fell back to the default - and the card was published claiming
    the model had its own hindcast climate while the map's legend beside
    it said ERA5.  The two disagreed on the live site.

    So the manifest - which IS in git, and which is what the map's legend
    actually shows - is the second place the declaration is read from, and
    it is the one that survives a rebuild.  The working file is still read
    first: it is the route that fetched the data, and when it is there it
    is the freshest word.
    """
    d = os.path.join(MDIR, tag)
    cg = os.path.join(d, "snowfall_hindcast.grib")
    if not os.path.exists(cg):
        cg = os.path.join(d, "snowfall_hindcast.npz")
    b = clim_baseline(cg)
    if b and b.get("caption"):
        return b["caption"]
    # THE PUBLISHED MAP MANIFEST.  Its anom_note is the same declaration
    # the map's legend shows, so the card and the map cannot disagree.
    mp = os.path.join(DATA, "snowmap_%s.json" % tag)
    if os.path.exists(mp):
        try:
            man = json.load(open(mp))
        except Exception:                       # noqa: BLE001
            man = {}
        # THE DECLARATION ITSELF, COMPARED EXACTLY.  The manifest's
        # label and note are ERA5_BASELINE's own two strings, so an
        # exact comparison against them reads the declaration without
        # matching on a word that might turn up in another sentence.
        if (man.get("anom_label") == ERA5_BASELINE["label"]
                and man.get("anom_note") == ERA5_BASELINE["note"]):
            return ERA5_BASELINE["caption"]
    return "anomaly vs this model's own hindcast climate"


FULLMONTHS = ["January", "February", "March", "April", "May", "June", "July",
              "August", "September", "October", "November", "December"]
MONTH_ABBR = {"Jan": "January", "Feb": "February", "Mar": "March",
              "Apr": "April", "May": "May", "Jun": "June", "Jul": "July",
              "Aug": "August", "Sep": "September", "Oct": "October",
              "Nov": "November", "Dec": "December"}


def init_of_run(z):
    """The run's own date, from a run written as 20261121 00Z or as
    2026-11-20 00Z.  A run is the model's init; the first valid time is a
    forecast's first step and can be a day later."""
    run = str(z.get("run") or "")
    m = re.match(r"(\d{4})-?(\d{2})-?(\d{2})", run)
    if m:
        return "%s-%s-%s" % m.groups()
    t = z.get("times") or []
    return str(t[0])[:10] if t else ""


def init_text(init):
    """'1 Nov 2026' for an init like '2026-11'.

    A seasonal run starts on the first of its month, so that is the date
    the cards quote.  ECCC's own canSIPS is the exception: its members
    are initialized on the LAST day of the month before the forecast
    starts, and it carries that day ('2026-11-30'), so the card quotes
    '30 Nov 2026'.
    """
    if not init or len(init) < 7:
        return ""
    try:
        m = int(init[5:7])
    except ValueError:
        return ""
    if not 1 <= m <= 12:
        return ""
    day = 1
    # '2026-11-30': the month ends at the seventh character and the day
    # is the last two.
    if len(init) >= 10 and init[7] == "-" and init[8:10].isdigit():
        day = int(init[8:10])
    abbr = [k for k, v in MONTH_ABBR.items() if v == FULLMONTHS[m - 1]]
    return "%d %s %s" % (day, abbr[0] if abbr else FULLMONTHS[m - 1], init[:4])

# the model registry: id -> display info
# The sentence a HELD card carries, so that it can be taken off a
# published note before it is written on again.
HELD_NOTE_RE = re.compile(r"\s*Held at the [^.]*?showing two months at once\.")

MODELS = {
    "ecmwf-seas5":     ("ECMWF SEAS5",
                        "ECMWF SEAS5 \u00b7 51-member ensemble \u00b7 1\u00b0 global grid \u00b7 init 1 Nov 2026"),
    "ukmo-gloseas6":   ("UKMO GloSeas6-GC5.1",
                        "UK Met Office GloSeas6-GC5.1 \u00b7 ensemble \u00b7 init 1 Oct 2026"),
    "eccc-cansips":    ("ECCC canSIPS",
                        "Environment Canada canSIPS \u00b7 40-member "
                        "multi-model ensemble \u00b7 ECCC's own release, "
                        "init 1 Nov 2026 \u00b7 written on the last day of "
                        "the month before the forecast starts (measured: the "
                        "December product was written on 30 November 2026 at "
                        "12:36 UTC) and ten days before the C3S archive "
                        "releases the same two systems on the 10th \u00b7 "
                        "CanESM5.1p1bc and GEM5.2-NEMO, twenty members "
                        "each. Both systems run on the same grid and the same "
                        "lead months, so every panel on this card is the mean "
                        "over all forty members. ECCC's own product carries "
                        "no upper-air field and no Nino indices of its own, so "
                        "this card's 10 hPa wind and its ENSO plume are the "
                        "C3S archive's release of the same two systems \u2014 "
                        "the one of the 10th \u2014 while the snowfall "
                        "follows ECCC's own release."),
    "cmcc-sps4":       ("CMCC SPS4",
                        "CMCC SPS4 \u00b7 ensemble \u00b7 init 1 Oct 2026"),
    "dwd-gcfs2":       ("DWD GCFS2.2",
                        "DWD GCFS2.2 \u00b7 ensemble \u00b7 init 1 Oct 2026"),
    "meteo-france-s9": ("METFR System 9",
                        "Meteo-France System 9 \u00b7 ensemble \u00b7 init 1 Oct 2026"),
    "jma-jra3":       ("JMA CPS4",
                        "Japan Meteorological Agency CPS4 seasonal prediction "
                        "system \u00b7 ensemble \u00b7 init 1 Nov 2026 \u00b7 no "
                        "snowfall \u2014 this centre publishes no snowfall field "
                        "in the seasonal archive. The ENSO plume is published; "
                        "the 10 hPa wind is still queued."),
    "bom-access-s2":  ("BOM ACCESS-S2",
                        "Australian Bureau of Meteorology ACCESS-S2 \u00b7 "
                        "ensemble \u00b7 init 1 Nov 2026 \u00b7 no snowfall \u2014 "
                        "this centre publishes no snowfall field in the seasonal "
                        "archive. The ENSO plume is published; the 10 hPa wind "
                        "is still queued."),
    "c3s-multi":       ("C3S Multi-Model Mean", ""),   # filled in below
    "cfsv2":           ("NOAA CFSv2",
                        "NOAA CFSv2 \u00b7 40-member ensemble \u00b7 init 1 Nov 2026 \u00b7 read "
                        "directly from NCEP CPC. The absolute snowfall is ERA5's "
                        "1991-2020 climatology plus the CFSv2 hindcast anomaly "
                        "(an approximation \u2014 CPC publishes the anomaly only). "
                        "The ENSO plume is built from CPC's own published Nino "
                        "indices, so it carries the member spread. "
                        "NOAA publishes no 10 hPa winds, so this model has snowfall "
                        "panels only \u2014 no zonal-wind panel."),
    "ecmwf-s4s":       ("ECMWF Subseasonal",
                        "ECMWF Subseasonal Prediction System (S4S) \u00b7 ensemble "
                        "\u00b7 weekly means out to 46 days \u00b7 read from ECMWF's own "
                        "climate store. A sub-seasonal system: its plume covers the "
                        "first six weeks of the run, not whole seasons."),
    "gefsv12":         ("NOAA GEFSv12",
                        "NOAA GEFS v12 sub-seasonal ensemble \u00b7 35 days, from "
                        "the 00Z cycle, which is the one that carries the "
                        "extended range \u00b7 the ensemble mean of all 31 "
                        "members (the control and the thirty perturbations), "
                        "which the archive serves at every one of those 35 "
                        "days, so the mean does not change membership half "
                        "way through the chart \u00b7 the polar cap's "
                        "geopotential height anomaly on the same scale as the "
                        "reanalysis"),
    "ec46":            ("ECMWF EC46",
                        "ECMWF sub-seasonal ensemble (EC46) \u00b7 101 members \u00b7 a "
                        "daily run with a 48-hour delay \u00b7 the whole 46-day "
                        "extended range, so this section covers the run to its "
                        "end rather than whole seasons. The polar-cap "
                        "geopotential height is read from ECMWF's own climate "
                        "store, which carries ten pressure levels rather than "
                        "the twelve the seasonal archive carries."),
    "eps":             ("ECMWF EPS",
                        "ECMWF medium-range ensemble (EPS) \u00b7 51 members "
                        "(the control and the fifty perturbations) \u00b7 the "
                        "first fifteen days of the run \u00b7 one cycle of "
                        "it at a time - the 00Z suite in the morning window "
                        "and the 12Z suite in the evening one \u00b7 a daily "
                        "run, read from ECMWF's own open "
                        "data as it is published \u00b7 the polar-cap "
                        "geopotential height at the ten pressure levels the "
                        "section is drawn on."),
    "sfsv1":           (init_info.SFS_NAME,
                        "Experimental \u00b7 NOAA SFS Beta {ver} ({exp} experiment) \u00b7 "
                        "31-member ensemble \u00b7 0.5\u00b0 grid \u00b7 init 1 Nov 2026 \u00b7 "
                        "read directly from NOAA. The SFS is a pre-operational prototype, "
                        "so its panels are marked Experimental. NOAA publishes no 10 hPa "
                        "winds, so this model has snowfall panels only \u2014 no zonal-wind "
                        "panel."),
}

# The two ECCC systems are pooled into the official canSIPS ensemble, so
# they are one card on the site, not two.  Their own panels are not
# published and their assets are cleared away.  The list is written down
# once, in init_info, so the membership cannot drift between the
# renderers - it used to be copied into five of them.
POOLED_INTO = init_info.POOLED_INTO
# A MEMBER OF THE MULTI-MODEL MEAN is not a card either.  The mean needs
# it in the fetch state, and every renderer that walks that state file
# used to publish it as a card of its own - a second ECCC card, with its
# own panels, beside the real one.
MEMBER_ONLY = init_info.MEMBER_ONLY

# the month label for each rendered file, written by plot_snow_models.py
def count_members(tag):
    """How many ensemble members a centre's snowfall actually has.

    The fetch state records the member count for most centres, but not for
    all of them - Meteo-France came through a different path and was left
    blank on the site.  Counting them from the data is the honest answer.
    """
    d = os.path.join(HERE, "data", "models", tag)
    for fn in ("snowfall_monthly.npz", "snowfall_monthly.grib"):
        p = os.path.join(d, fn)
        if not os.path.exists(p):
            continue
        try:
            if fn.endswith(".npz"):
                import numpy as np
                z = np.load(p, allow_pickle=True)
                if "member_numbers" in z.files:
                    return int(len(z["member_numbers"]))
                return int(z["values"].shape[0])
            import eccodes
            mem = set()
            with open(p, "rb") as f:
                while True:
                    try:
                        gid = eccodes.codes_grib_new_from_file(f)
                    except Exception:
                        break
                    if gid is None:
                        break
                    try:
                        mem.add(int(eccodes.codes_get(gid, "number")))
                    except Exception:
                        pass
            if mem:
                return len(mem)
        except Exception:
            pass
    return "?"


def info_of_file(fn):
    """-> {'label': ..., 'lead': ...} for a rendered file."""
    return MANIFEST.get(fn, {"label": "", "lead": 0})


SNOW_TOTAL_RE = re.compile(r"^snow_(?P<tag>[a-z0-9\-]+)_total_run_in(?P<we>_we)?\.png$")
SNOW_MONTH_RE = re.compile(r"^snow_(?P<tag>[a-z0-9\-]+)_month(?P<m>\d{2})_in(?P<we>_we)?\.png$")
SNOW_ANOM_RE = re.compile(
    r"^SNOW_(?P<tag>[A-Z0-9\-]+?)_(?P<mon>January|February|March|April|May|June|July"
    r"|August|September|October|November|December)(?P<yr>\d{4})_anom_in(?P<we>_we)?\.png$")
ENSO_RE = re.compile(r"^ENSO_(?P<tag>[A-Z0-9_]+?)_(?P<basin>Nino3\.4|Nino3|Nino4|Nino1p2)_(?P<kind>ONI|RONI)\.png$")
SPV_RE = re.compile(r"^SPV_(?P<tag>[a-z0-9\-]+)_(?P<dom>60N|NH)\.png$")
TBL_RE = re.compile(r"^SPV_(?P<tag>[a-z0-9\-]+)_(?P<dom>60N|NH)_table\.json$")


MANIFEST = {}


def copy(src, dst):
    shutil.copyfile(src, dst)
    return os.path.relpath(dst, SITE)


def clear_assets(tag):
    """Take a model's own panels off the site and out of the published files.

    A model that is not a card - the two systems the canSIPS is pooled
    from, or the pooled member itself - must leave nothing behind: the
    panels it rendered once, and the copies of them in the published
    asset folders, are a second card on the site that no one asked for.
    """
    n = 0
    for fn in os.listdir(OUT):
        if fn.startswith("snow_%s_" % tag) or \
           fn.startswith("SNOW_%s_" % tag.upper()) or \
           fn.startswith("SPV_%s_" % tag) or \
           fn.startswith("ENSO_%s_" % tag.upper().replace("-", "_")):
            os.remove(os.path.join(OUT, fn))
            n += 1
    for fn in os.listdir(MAPDIR):
        if fn.startswith("snow_%s_" % tag) or \
           fn.startswith("SNOW_%s_" % tag.upper()):
            os.remove(os.path.join(MAPDIR, fn))
    for d, pref in ((SPVDIR, "SPV_%s_" % tag),
                    (ENSODIR, "ENSO_%s_" % tag.upper().replace("-", "_"))):
        if os.path.isdir(d):
            for fn in os.listdir(d):
                if fn.startswith(pref):
                    os.remove(os.path.join(d, fn))
    if n:
        print("   %s: %d panel(s) cleared away - it is not a card" % (tag, n))


def remote_narrow_entries(ref="origin/main"):
    """-> the three products with their own publisher, as they are on the remote.

    The remote is where their own publishers write their entries.  If the
    remote cannot be read, or it carries no entry for one of them, the
    tree's own published copy is kept - a card a day out is better than
    no card at all.
    """
    out = {}
    p = subprocess.run(["git", "show", "%s:docs/data/models.json" % ref],
                       cwd=HERE, capture_output=True, text=True)
    if p.returncode != 0:
        return out
    try:
        reg = json.loads(p.stdout)
    except Exception:
        return out
    for e in (reg.get("models") or []):
        if e.get("id") in NARROW_POLAR:
            out[e["id"]] = e
    return out


def remote_entries(ref="origin/main"):
    """-> every entry the remote's published registry carries.

    The remote is where the site as it stands is written.  A card that
    cannot be drawn from the working tree keeps the published one, so a
    card that is a day out is better than no card at all.
    """
    out = {}
    p = subprocess.run(["git", "show", "%s:docs/data/models.json" % ref],
                       cwd=HERE, capture_output=True, text=True)
    if p.returncode != 0:
        return out
    try:
        reg = json.loads(p.stdout)
    except Exception:
        return out
    for e in (reg.get("models") or []):
        if e.get("id"):
            out[e["id"]] = e
    return out


def main():
    mp = os.path.join(HERE, "data", "render_manifest.json")
    if os.path.exists(mp):
        MANIFEST.update(json.load(open(mp)))
    os.makedirs(MAPDIR, exist_ok=True)
    os.makedirs(SPVDIR, exist_ok=True)
    os.makedirs(DATA, exist_ok=True)

    reg = {"models": []}
    snow = {}
    enso = {}
    spv = {}

    for fn in sorted(os.listdir(OUT)):
        m = SNOW_TOTAL_RE.match(fn)
        if m:
            d = snow.setdefault(m.group("tag"), {})
            d["total_we" if m.group("we") else "total"] = fn
            continue
        m = SNOW_MONTH_RE.match(fn)
        if m:
            d = snow.setdefault(m.group("tag"), {})
            lst = d.setdefault("months_we" if m.group("we") else "months", [])
            lst.append((int(m.group("m")), fn))
            continue
        m = SNOW_ANOM_RE.match(fn)
        if m:
            tag = m.group("tag").lower()
            d = snow.setdefault(tag, {})
            lst = d.setdefault("anom_we" if m.group("we") else "anom", [])
            lst.append((m.group("mon"), int(m.group("yr")), fn))
            continue
        m = ENSO_RE.match(fn)
        if m:
            tag = m.group("tag").lower().replace("_", "-")
            basin = m.group("basin").replace("Nino3.4", "Nino 3.4").replace(
                "Nino1p2", "Nino 1+2").replace("Nino3", "Nino 3").replace(
                "Nino4", "Nino 4")
            enso.setdefault(tag, {}).setdefault(basin, {})[
                m.group("kind").lower()] = fn
            continue
        m = SPV_RE.match(fn)
        if m:
            spv.setdefault(m.group("tag"), {}).setdefault(m.group("dom"), {})["img"] = fn
            continue
        m = TBL_RE.match(fn)
        if m:
            spv.setdefault(m.group("tag"), {}).setdefault(m.group("dom"), {})["tbl"] = fn

    # per-model member counts and inits, from the fetch state
    fp = os.path.join(HERE, "data", "models_fetched.json")
    fstate = json.load(open(fp)) if os.path.exists(fp) else {}

    # The multi-model mean's card names the systems that actually went into
    # it, which is not the same as every C3S centre - a centre whose data
    # has not arrived is not in the average.
    MULTI_COUNT = 0
    mp = os.path.join(HERE, "data", "multi_members.json")
    if os.path.exists(mp):
        try:
            mm = json.load(open(mp))
            names = [x["name"] for x in mm.get("models", [])]
            if names:
                # THE INIT THE MEAN WAS DRAWN AT.  The date below is a
                # PLACEHOLDER: the loop further down replaces it with
                # the mean's own init, which the renderer records when
                # it draws the mean.  It used to be typed in and never
                # replaced, so the mean's card said November for ever.
                MODELS["c3s-multi"] = (
                    "C3S Multi-Model Mean",
                    "Mean of %d seasonal systems (%s) \u00b7 init 1 Nov 2026"
                    % (mm.get("count", len(names)), ", ".join(names)))
                # the member count has to match the note - it used to say
                # "6 members" while the note listed nine systems
                MULTI_COUNT = mm.get("count", len(names))
        except Exception:
            pass

    # A note that says what is still missing has to be checked against what
    # has actually arrived: JMA and BoM carried a "the 10 hPa wind is still
    # queued" line long after their wind came down, and a stale note is a
    # lie told to the reader.
    for tag in list(MODELS):
        note = MODELS[tag][1]
        if "the 10 hPa wind is still queued" not in note:
            continue
        if tag in spv and spv.get(tag):
            MODELS[tag] = (MODELS[tag][0],
                           note.replace(
                               "The ENSO plume is published; the 10 hPa wind "
                               "is still queued.",
                               "The ENSO plume and the 10 hPa wind are "
                               "published."))
        else:
            MODELS[tag] = (MODELS[tag][0],
                           note.replace(
                               "The ENSO plume is published; the 10 hPa wind "
                               "is still queued.",
                               "The ENSO plume is published; the 10 hPa wind "
                               "has not come down yet."))

    # The date in a note has to be the date the model is actually on.  The
    # notes used to carry the init that was current when they were written,
    # so a card could claim an October init months after the model had
    # moved to November.  The date is now taken from the model's own data.
    for tag in list(MODELS):
        init = (fstate.get(tag, {}) or {}).get("init")
        txt = init_text(init)
        if not txt:
            continue
        note = re.sub(r"init \d{1,2} [A-Z][a-z]{2,8} \d{4}",
                      "init " + txt, MODELS[tag][1])
        note = re.sub(r"init \d{4}-\d{2}", "init " + txt, note)
        MODELS[tag] = (MODELS[tag][0], note)

    # THE SFS's NAME AND VERSION.
    #
    # NOAA publishes the SFS as a beta, in experiments, and every
    # experiment is a version of it: beta3 is v3.0, from the November
    # 2026 run onwards.  The card says which one the run was made with,
    # because the MODEL CHANGES between the versions - the v3.0 update
    # changed the land surface and the ocean parameterisations - and a
    # reader comparing two runs has to know that they are not the same
    # model.  The version comes from the fetch, which knows which
    # experiment the init was taken from.
    sfs_st = fstate.get("sfsv1") or {}
    sfs_exp = sfs_st.get("experiment") or "beta3"
    sfs_ver = sfs_st.get("sfs_version") or init_info.sfs_version(sfs_exp)
    if sfs_ver:
        MODELS["sfsv1"] = ("%s %s" % (init_info.SFS_NAME, sfs_ver),
                           MODELS["sfsv1"][1].format(ver=sfs_ver,
                                                   exp=sfs_exp))

    for tag in sorted(snow.keys()):
        if tag in POOLED_INTO or tag in MEMBER_ONLY:
            # and its panels are not left behind in the published assets
            clear_assets(tag)
            continue
        d = snow[tag]
        # A CARD THAT IS HALF MOVED IS HELD, NOT MIXED.
        #
        # When a centre's monthly fields move to the new init and the
        # series that go with them - the daily wind, the sea surface
        # temperature - are still on the old one, the card would carry
        # two months at once: the new snowfall beside the old plume.  The
        # site must never show that, and it must not sit frozen until
        # the rest arrives either.
        #
        # So a model whose own products are on two inits is HELD: the
        # card keeps the published one, whole, and says why.  When the
        # missing series arrives the card moves, in one step, to the new
        # init - the same as any other update.
        held = None
        if product_inits is not None:
            uniq = sorted({v for v in (product_inits(tag) or {}).values() if v})
            if len(uniq) > 1:
                pub = remote_entries().get(tag)
                if pub is None:
                    try:
                        for e in (json.load(open(os.path.join(
                                HERE, "data", "models.json"))).get("models") or []):
                            if e.get("id") == tag:
                                pub = e
                                break
                    except Exception:
                        pub = None
                if pub is not None:
                    held = dict(pub)
                    held["held"] = True
                    why = ("Held at the %s init: the %s monthly fields are in "
                           "and the series that go with them are not, so the "
                           "card waits rather than showing two months at "
                           "once." % (init_text(held.get("init")),
                                      init_text(uniq[-1])))
                    # THE HELD SENTENCE IS WRITTEN ONCE.
                    #
                    # The published note already carries it - the card was
                    # held when it was published - so appending it again
                    # made the sentence grow with every publish, and the
                    # UKMO's note ended up saying the same thing twice.
                    # The old sentence is taken off the published note
                    # before the new one goes on.
                    base_note = re.sub(HELD_NOTE_RE, "",
                                       pub.get("note") or "").strip()
                    held["note"] = ((base_note + " ") if base_note
                                    else "") + why
                    reg["models"].append(held)
                    print("   the %s card is HELD at %s (its own products are "
                          "on %s)" % (tag, held.get("init"), ", ".join(uniq)))
                    continue
        name, note = MODELS.get(tag, (tag.replace("-", " ").title(), ""))
        st = fstate.get(tag, {})
        nmem = st.get("members", "?")
        if tag == "c3s-multi" and MULTI_COUNT:
            nmem = MULTI_COUNT
        if nmem == "?":
            # count them from the data rather than leave the card blank
            nmem = count_members(tag)
        entry = {
            "id": tag,
            "name": name,
            "note": note,
            "members": nmem,
            "init": st.get("init", "?"),
        }
        if d.get("total"):
            # the window the panels actually cover (init -> the end of the
            # last lead month)
            init = st.get("init", "")
            idate = ""
            edate = ""
            mlabels = [info_of_file(fn)["label"]
                       for k, fn in sorted(d.get("months", []))]

            def month_start(lab):
                """The first of the month a panel's label names."""
                parts = (lab or "").split()
                if not parts:
                    return ""
                mm = None
                for i, (k, v) in enumerate(MONTH_ABBR.items(), start=1):
                    if v.lower() == parts[0].lower():
                        mm = i
                if not mm:
                    return ""
                return "%02d/01/%s" % (mm, parts[-1])

            # THE WINDOW IS THE PANELS' OWN, NOT THE INIT'S.  The panels
            # start in the forecast's first month, and for ECCC's own
            # canSIPS that is a month AFTER its init: the members are
            # initialized on the 30th of November and the forecast starts
            # in December.  The caption has to say what the panels cover.
            if mlabels:
                idate = month_start(mlabels[0])
                lab = mlabels[-1]                      # e.g. "June 2027"
                parts = lab.split()
                if not parts:
                    parts = ["January", "2000"]
                mm = None
                for i, (k, v) in enumerate(MONTH_ABBR.items(), start=1):
                    if v.lower() == parts[0].lower():
                        mm = i
                if mm:
                    nxt = mm + 1
                    yr = parts[-1]
                    if nxt > 12:
                        nxt, yr = 1, str(int(yr) + 1)
                    edate = "%02d/01/%s" % (nxt, yr)
            entry["total"] = {
                "file": copy(os.path.join(OUT, d["total"]),
                             os.path.join(MAPDIR, d["total"])),
                "caption": ("Total accumulation %s to %s, in inches."
                            % (idate, edate))
                           if (idate and edate) else
                           ("Total accumulation from the init to the end of the run, "
                            "in inches.")}
        if d.get("months"):
            ms = []
            for k, fn in sorted(d["months"]):
                info = info_of_file(fn)
                ms.append({"label": info["label"],
                           "file": copy(os.path.join(OUT, fn),
                                        os.path.join(MAPDIR, fn)),
                           "caption": "Lead month %d - inches." % info["lead"]})
            entry["months"] = ms
        frames = []
        if d.get("anom"):
            rev = {v: k for k, v in MONTH_ABBR.items()}   # full -> abbr
            bybase = {}
            abase = anomaly_baseline(tag)
            for (mon, yr, fn) in sorted(d["anom"],
                                        key=lambda a: (a[1], list(MONTH_ABBR).index(rev[a[0]]))):
                info = info_of_file(fn)
                fr = {
                    "label": info["label"] or ("%s %d" % (mon, yr)),
                    "file": copy(os.path.join(OUT, fn), os.path.join(MAPDIR, fn)),
                    "caption": "Lead month %d - %s, in inches." % (info["lead"],
                                                                  abase)}
                frames.append(fr)
                bybase[fn] = fr
        if frames:
            entry["frames"] = frames
        if entry.get("total") or entry.get("frames"):
            reg["models"].append(entry)

    # a model that has ENSO plumes but no snowfall panels (the ECMWF
    # Subseasonal system) still needs its own entry
    have = {e["id"] for e in reg["models"]}
    for tag in sorted(enso):
        if tag in have:
            continue
        if tag in POOLED_INTO:
            continue           # pooled into the canSIPS card
        if tag in MEMBER_ONLY:
            # a member of the multi-model mean: the ECCC's plume is
            # published on the card, and a plume of its own would be the
            # same chart twice
            clear_assets(tag)
            continue
        name, note = MODELS.get(tag, (tag.replace("-", " ").title(), ""))
        st = fstate.get(tag, {})
        reg["models"].append({
            "id": tag,
            "name": name,
            "note": note,
            "members": st.get("members", "?"),
            "init": st.get("init", "?"),
        })

    # THE PUBLISHED REGISTRY, read before this one overwrites it.
    #
    # Three of the polar products - the EC46, the EPS and the GEFSv12 -
    # have their own publishers and their own nightly jobs, and they
    # write their own entries.  The general build does not own them: it
    # took the GEFS's entry from the shared series cache, which is a
    # working file and can be a run behind, so the card said one day and
    # the chart beside it said another.
    #
    # So their entries are taken from the published registry - the one
    # their own publisher wrote - and the general build leaves them be.
    published = {}
    reg_path = os.path.join(DATA, "models.json")
    if os.path.exists(reg_path):
        try:
            for e in (json.load(open(reg_path)).get("models") or []):
                if e.get("id"):
                    published[e["id"]] = e
        except Exception:
            published = {}
    # AND THE REMOTE'S COPY, FOR THE THREE THAT HAVE THEIR OWN PUBLISHER.
    #
    # The registry in the tree is the registry as it was last built HERE,
    # and it can be a general build's own - a build that wrote one of
    # those three entries from its own series, which is a working file
    # and can be a run behind - while the remote carries the entry their
    # own publisher wrote.  So for those three the remote's copy wins:
    # the card then says the same day as the chart beside it, which is
    # the whole point of them having their own publisher.
    #
    # It was read on 9 December 2026: the general build put the EC46's
    # card back to the 4th, the run before the section that was published
    # on the 6th, and the two sat on the site together.
    for tag, entry in remote_narrow_entries().items():
        published[tag] = entry

    # a model whose only published product is the polar-cap section (the
    # ECMWF sub-seasonal ensemble, EC46) still needs its own entry
    have = {e["id"] for e in reg["models"]}
    pdir = os.path.join(OUT, "polar_cap")
    if os.path.isdir(pdir):
        for fn in sorted(os.listdir(pdir)):
            if not fn.startswith("polar_cap_") or not fn.endswith(".png"):
                continue
            tag = fn[len("polar_cap_"):-4]
            if tag in have:
                continue
            # A PRODUCT WITH ITS OWN PUBLISHER KEEPS ITS OWN ENTRY.
            if tag in NARROW_POLAR and tag in published:
                reg["models"].append(published[tag])
                have.add(tag)
                print("   the %s entry is its own publisher's and is kept"
                      % tag)
                continue
            name, note = MODELS.get(tag, (tag.replace("-", " ").title(), ""))
            nmem = "?"
            init = "?"
            cyc = []
            z = {}
            # the numbers come from the series cache itself, so a card is
            # never published with a member count nobody checked
            #
            # THE MODEL'S OWN FILE FIRST.  The EC46 and the EPS are
            # separate products and keep their own series file - the one
            # the plotter reads (plot_polar_cap.py's cache_for) and the
            # one their own fetcher writes.  The shared cache is a COPY,
            # and a copy can be a run behind: the EC46's run of the 27th
            # November was in its own file and in the card the narrow
            # publisher wrote, while the shared copy still held the 26th.
            # Reading the shared cache first put the card a day behind the
            # chart beside it.
            own = {"ec46": "polar_ec46_z.json", "eps": "polar_eps_z.json",
                   "gefsv12": "polar_gefs_z.json"}
            paths = []
            if tag in own:
                paths.append(os.path.join(HERE, "data", own[tag]))
            for nm in ("polar_model_z.json", "polar_ec46_z.json",
                       "polar_eps_z.json", "polar_gefs_z.json"):
                p = os.path.join(HERE, "data", nm)
                if p not in paths:
                    paths.append(p)
            for zp in paths:
                if not os.path.exists(zp):
                    continue
                try:
                    z = json.load(open(zp)).get(tag) or {}
                except Exception:
                    continue
                if not z:
                    continue
                nmem = z.get("members", "?")
                # The INIT is the run's own date, not the first valid time:
                # the EC46's first plotted point is a day after its run and
                # the card used to say the day after the run.
                init = init_of_run(z) or init
                cyc = z.get("cycles") or []
                break
            entry = {
                "id": tag,
                "name": name,
                "note": note,
                "members": nmem,
                "init": init,
            }
            # A RUN THAT IS A CYCLE SAYS SO.  The ECMWF's EPS is published
            # one cycle at a time - the 00Z cycle in the morning window and
            # the 12Z in the evening one - so two runs of the same day are
            # two different runs, and the entry carries the cycle and the
            # full run label.
            if cyc:
                entry["cycle"] = list(cyc)
                entry["run"] = str(z.get("run") or "")
            reg["models"].append(entry)

    # THE THREE PRODUCTS WITH THEIR OWN PUBLISHER ARE IN THE REGISTRY
    # WHATEVER THE GENERAL BUILD HAS ON THE DISK.  Their charts are
    # published by their own jobs, and their entries are written by
    # them; the general build has neither the chart nor the series (for
    # the GEFS, whose series is a working file), so it takes the entry
    # from the published registry.
    have = {e["id"] for e in reg["models"]}
    for tag in NARROW_POLAR:
        if tag in have:
            continue
        if tag in published:
            reg["models"].append(published[tag])
            print("   the %s entry is its own publisher's and is kept" % tag)

    # A MODEL WHOSE WORKING FILES ARE GONE KEEPS ITS PUBLISHED CHARTS.
    #
    # The snowfall, the SST and the daily wind are working files - they
    # are gitignored, so a sandbox rebuild takes them - and a card must
    # not lose its pictures because the file that draws them is gone.
    # The same rule the 10 hPa panels and the polar charts already
    # follow: a missing update never becomes an empty one, and a chart
    # is only taken down when the model behind it is gone.
    #
    # It is the reason a card is on the site with November's pictures on
    # it while the model's own init has moved on: the pictures are the
    # ones that were published, and they are better than no pictures.
    for entry in reg["models"]:
        tag = entry["id"]
        old_entry = published.get(tag) or {}
        for key in ("months", "total", "spv", "enso"):
            if not entry.get(key) and old_entry.get(key):
                entry[key] = old_entry[key]
                print("   the %s %s is the published one and is kept"
                      % (tag, key))

    # attach the ENSO plume charts
    for entry in reg["models"]:
        tag = entry["id"]
        if entry.get("held"):
            # A HELD CARD KEEPS ITS PUBLISHED CHARTS.
            #
            # The card is the published one, whole, and its charts have to
            # be the published ones too.  The new render is not copied
            # over them: a card that says "1 Nov 2026" and shows December
            # charts is the one thing a held card must never be.
            continue
        ed = enso.get(tag)
        if not ed:
            # A CENTRE WHOSE INDICES ARE NOT ON DISK KEEPS ITS PUBLISHED
            # PLUMES.  The indices are computed from the centre's SST, and
            # the SST is a working file - a rebuild took it, and a plume
            # must not be taken down because the file that draws it is
            # gone.  The same rule as the polar charts: a missing update
            # never becomes an empty one.
            old_enso = (published.get(tag) or {}).get("enso")
            if old_enso:
                entry["enso"] = old_enso
                entry["enso_ok"] = True
                print("   the %s plumes are the published ones and are kept"
                      % tag)
            continue
        order = ["Nino 3.4", "Nino 3", "Nino 4", "Nino 1+2"]
        lst = []
        for b in order:
            d = ed.get(b)
            if not d:
                continue
            for kind in ("oni", "roni"):
                fn = d.get(kind)
                if not fn:
                    continue
                lst.append({
                    "basin": b,
                    "index": kind,
                    "file": copy(os.path.join(OUT, fn), os.path.join(ENSODIR, fn)),
                    "caption": "%s \u00b7 %s %s plume" %
                               (entry["name"], b, kind.upper())})
        if lst:
            entry["enso"] = lst
            entry["enso_ok"] = True

    # A CARD THAT IS HALF MOVED IS HELD, NOT MIXED - THE CARDS WITH NO
    # SNOWFALL PANEL.
    #
    # The cards that carry a snowfall panel are held above, when their
    # own products are on two inits.  The cards that do not - the BoM
    # and the JMA, which publish no snowfall at all - are held here, for
    # the same reason: their wind has moved on and the series that go
    # with it have not, and a card with two months at once is not
    # published.
    #
    # The card keeps the published one, whole, and says why.  When the
    # missing series arrives the card moves, in one step, to the new
    # init - the same as any other update.
    if product_inits is not None:
        remote = remote_entries()
        for i, entry in enumerate(list(reg["models"])):
            tag = entry["id"]
            if entry.get("held") or tag in POOLED_INTO or tag in MEMBER_ONLY:
                continue
            uniq = sorted({v for v in (product_inits(tag) or {}).values() if v})
            if len(uniq) < 2:
                continue
            pub = remote.get(tag)
            if pub is None:
                continue
            held = dict(pub)
            held["held"] = True
            why = ("Held at the %s init: the %s monthly fields are in and the "
                   "series that go with them are not, so the card waits "
                   "rather than showing two months at once."
                   % (init_text(held.get("init")), init_text(uniq[-1])))
            base_note = re.sub(HELD_NOTE_RE, "", pub.get("note") or "").strip()
            held["note"] = ((base_note + " ") if base_note else "") + why
            reg["models"][i] = held
            print("   the %s card is HELD at %s (its own products are on %s)"
                  % (tag, held.get("init"), ", ".join(uniq)))

    # THE 10 hPa PANEL'S OWN RECORD.
    #
    # What is published for a centre is a KIND (a daily series or a
    # monthly one) and an INIT (the run the chart was drawn from).  The
    # panel builder writes it, and the card reads it: while a centre's
    # new daily series is queued at the archive, the panel on the site is
    # still the previous run's - which is the right chart, and taking it
    # down for a monthly one would be a step back - but the card has to
    # say which run it is showing.
    def panel_record(tag):
        # the record lives in the repo's data folder, not in the site's
        p = os.path.join(HERE, "data", "spv_panel_kind.json")
        if not os.path.exists(p):
            return {}
        try:
            v = json.load(open(p)).get(tag)
        except Exception:
            return {}
        if isinstance(v, dict):
            return v
        return {"kind": v} if v else {}

    # attach the SPV panels
    for entry in reg["models"]:
        tag = entry["id"]
        if entry.get("held"):
            continue           # a held card keeps its published 10 hPa panel
        sd = spv.get(tag)
        if not sd:
            # AND THE SAME FOR THE 10 hPa PANEL: the panel is drawn from
            # the centre's daily series, which is a working file, and a
            # panel that is on the site now is still real.  It is only
            # taken down when the model behind it is gone.
            old_spv = (published.get(tag) or {}).get("spv")
            if old_spv:
                entry["spv"] = old_spv
                print("   the %s 10 hPa panel is the published one and is kept"
                      % tag)
            continue
        entry["spv"] = {}
        # only the 60 deg N domain is published - the NH (0-90 deg N) option
        # was dropped from the site
        for dom in ("60N",):
            d = sd.get(dom)
            if not d or "img" not in d:
                continue
            info = {
                "file": copy(os.path.join(OUT, d["img"]), os.path.join(SPVDIR, d["img"])),
                "caption": "%s \u00b7 10 hPa zonal-mean zonal wind (%s)"
                           % (entry["name"], "60\u00b0N" if dom == "60N"
                              else "Northern Hemisphere")}
            if "tbl" in d:
                info["table"] = json.load(open(os.path.join(OUT, d["tbl"])))
                # the table is published with the chart: when a chart is
                # kept because the series behind it has not come down, the
                # table that goes with it is kept as well
                shutil.copyfile(os.path.join(OUT, d["tbl"]),
                                os.path.join(SPVDIR, d["tbl"]))
            entry["spv"]["60" if dom == "60N" else "NH"] = info
        # THE CARD SAYS WHICH RUN THE 10 hPa PANEL IS FROM.
        #
        # The panel keeps its own init: a daily chart is drawn from a
        # daily series, and the new series of a centre that has just
        # moved is still queued at the archive.  So the published daily
        # panel stays up - a monthly fallback in its place would be a
        # step back - and the card says, in words, that the chart is the
        # previous run's.
        pinfo = panel_record(tag)
        if pinfo.get("kind") == "daily" and pinfo.get("init"):
            pinit = pinfo["init"]
            cinit = entry.get("init") or ""
            if cinit and pinit != cinit:
                entry["note"] = (
                    (entry.get("note") or "").rstrip() + " " +
                    "The 10 hPa panel is the %s run; the %s daily series is "
                    "still queued at the archive."
                    % (init_text(pinit), init_text(cinit)))

    # the polar-cap time-height sections
    POLARDIR = os.path.join(ASSETS, "polar")
    os.makedirs(POLARDIR, exist_ok=True)
    # The ECMWF IFS 15-day section used to be copied here.  It is gone: the
    # section is for the seasonal guidance, and a medium-range forecast is a
    # different product.
    ifs_stale = os.path.join(POLARDIR, "polar_cap_ifs.png")
    if os.path.exists(ifs_stale):
        os.remove(ifs_stale)
        print("   the medium-range polar-cap chart removed")
    for entry in reg["models"]:
        src = os.path.join(OUT, "polar_cap", "polar_cap_%s.png" % entry["id"])
        fn = "polar_cap_%s.png" % entry["id"]
        pub = os.path.join(POLARDIR, fn)
        if not os.path.exists(src):
            # The chart is published but this machine has no series for it -
            # the working files are not in the repository.  A missing working
            # file is not a reason to take a published chart off the site, so
            # the published chart stays and stays in the registry.
            if os.path.exists(pub):
                entry["polar"] = {
                    "file": "assets/polar/" + fn,
                    "caption": "Polar cap (60-90N) geopotential height "
                               "anomaly - %s." % entry["name"],
                }
                sfn = "polar_sectors_%s.png" % entry["id"]
                if os.path.exists(os.path.join(POLARDIR, sfn)):
                    entry["polar_sectors"] = {
                        "file": "assets/polar/" + sfn,
                        "caption": "North Pacific and North Atlantic (60-90N) "
                                   "geopotential height anomaly - %s."
                                   % entry["name"],
                    }
                print("   the %s polar-cap chart is published and is kept"
                      % entry["id"])
            continue
        # A CHART THE GENERAL BUILD DOES NOT OWN IS NOT COPIED.
        # The EC46's, the EPS's and the GEFSv12's sections have their own
        # publishers and their own nightly jobs; they publish their own
        # file.  The general build used to copy its own drawing of them
        # over the published one, and - the GEFS's series is a working
        # file, not a tracked one - that put the published chart back a
        # day every time the general build ran.
        if entry["id"] not in OWNED_POLAR:
            if os.path.exists(pub):
                print("   the %s polar-cap chart belongs to its own job and"
                      % entry["id"])
                print("      is kept as published")
            continue
        shutil.copyfile(src, os.path.join(POLARDIR, fn))
        entry["polar"] = {
            "file": "assets/polar/" + fn,
            "caption": "Polar cap (60-90N) geopotential height "
                       "anomaly - %s." % entry["name"],
        }
        # the same section split into the North Pacific and the North
        # Atlantic: the two do not warm together, and the polar-cap mean
        # hides the difference between them
        ssrc = os.path.join(OUT, "polar_cap", "polar_sectors_%s.png"
                            % entry["id"])
        if os.path.exists(ssrc):
            sfn = "polar_sectors_%s.png" % entry["id"]
            shutil.copyfile(ssrc, os.path.join(POLARDIR, sfn))
            entry["polar_sectors"] = {
                "file": "assets/polar/" + sfn,
                "caption": "North Pacific and North Atlantic (60-90N) "
                           "geopotential height anomaly - %s." % entry["name"],
            }

    # Cache-bust every asset URL.  GitHub Pages serves the PNGs with a long
    # cache lifetime, so without a version query the browser keeps showing the
    # previous build even though the files on the server have changed.
    version = time.strftime("%Y%m%d%H%M%S")
    reg["version"] = version

    def bust(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "file" and isinstance(v, str) and "?" not in v:
                    node[k] = "%s?v=%s" % (v, version)
                else:
                    bust(v)
        elif isinstance(node, list):
            for it in node:
                bust(it)

    bust(reg["models"])

    # the medium-range (ECMWF IFS) polar-cap section used to be carried here
    # as a top-level entry.  It is gone: the section is for the seasonal
    # guidance only.
    if "polar_ifs" in reg:
        del reg["polar_ifs"]

    json.dump(reg, open(os.path.join(DATA, "models.json"), "w"), indent=1)

    pub = {"models": []}
    for m in reg["models"]:
        p = dict(m)
        pub["models"].append(p)
    json.dump(pub, open(os.path.join(DATA, "models_public.json"), "w"), indent=1)

    print("registry: %d model(s)" % len(reg["models"]))
    for m in reg["models"]:
        print("  %-16s init=%-8s frames=%-3d months=%-3d total=%-5s spv=%s"
              % (m["id"], m.get("init"), len(m.get("frames", [])),
                 len(m.get("months", [])), bool(m.get("total")),
                 sorted(m.get("spv", {}).keys())))


if __name__ == "__main__":
    main()
