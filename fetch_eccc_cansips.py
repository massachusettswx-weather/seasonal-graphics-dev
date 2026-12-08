"""ECCC's OWN canSIPS - the release of the 1st, nine days before the C3S.

THE OWNER'S DECISION (30 November 2026): the site's ECCC canSIPS card
follows **ECCC's own release**, and the C3S multi-model mean keeps the
archive's pooled pair, released on the 10th.  The owner's words: *"We
would prefer having a singular CanSIPS model 9d earlier, C3S mean
wouldn't update until the 10th using whatever guidance has been
released before and during C3S"*.

WHY THERE ARE TWO ROUTES AT ALL.  The card on this site was the two
ECCC systems - CanESM5.1p1bc and GEM5.2-NEMO - **as the C3S archive
serves them**, pooled into one forty-member product by
`build_cansips.py`.  The archive released them on 11 November 2026 at
17:27 UTC, the 10th's cycle, +29.5 h.  **ECCC's own canSIPS is the same
two systems**, and ECCC publishes them itself: the MSC Datamart readme
says the forecasts are *"issued on the first day of each month"*, built
from runs initialized on the **last day of the month** (members 1-10 and
21-30) and four days before that (members 11-20 and 31-40).  The
owner's "November 30th" is that initialization; the data is published
on the 1st.

THE LAYOUT (ECCC's own documentation, the MSC Datamart readme):

    https://dd.weather.gc.ca/today/model_cansips/100km/forecast/{YYYY}/{MM}/
    https://dd.weather.gc.ca/today/model_cansips/100km/hindcast/{YYYY}/{MM}/

    {YYYYMM}_MSC_CanSIPS_{Var}_{Level}_LatLon1.0_P{Month}M.grib2
    {YYYYMM}_MSC_CanSIPS-Hindcast_{Var}_{Level}_LatLon1.0_P{Month}M.grib2

    Var   AirTemp, GeopotentialHeight, PrecipRate, SeaSfcHeight-Geoid,
          Pressure, WindU, WindV
    Level Sfc (the surface) and AGL-2m (2 m above ground)

    each file holds 40 records - one per ensemble member - on a 1 deg
    grid (ni 360, nj 180, first point 89.5S 0.5E).  P00M is the init
    month, so ECCC's P01M is this site's lead month 2.

**THE PRODUCT CARRIES NO UPPER-AIR FIELD.**  The levels are the surface
and 2 m above ground, so ECCC's own release has no 10 hPa wind.  The
card's zonal-wind chart is therefore the ARCHIVE's release of the same
two systems - one ECCC panel, published under the card's own tag and
drawn from the pooled member - and the card's note says so.  The site's
cards say where a panel's data comes from.

THE SNOWFALL IS DERIVED, because ECCC publishes no snowfall field:
the same way the ERA5 and the CFSv2 routes do it, the precipitation
multiplied by the fraction of the month that is cold enough to snow -
here the model's OWN 2 m temperature, which ECCC does publish.

THE ANOMALY BASELINE IS THE MODEL'S OWN HINDCAST where it has been
downloaded (`--hindcast`, a one-off bulk pull of the 1991-2020
retroactive forecasts), and the ERA5 climatology - an approximation,
and one the figure says so - until then.

Run:  python3 fetch_eccc_cansips.py [--hindcast] [--init YYYY-MM]
"""
import calendar
import datetime
import json
import os
import re
import sys
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)          # tools/seasonal_release_times.py
from snow_baseline import ERA5_BASELINE   # noqa: E402
DATA = os.path.join(HERE, "data")
MDIR = os.path.join(DATA, "models")
TAG = "eccc-cansips"
NAME = "ECCC canSIPS"

# THE DATAMART'S OWN HOST, AND A SECOND ONE THAT SERVES THE SAME TREE.
#
# The canonical host is refused by this sandbox's TLS gateway - the
# handshake reads 0 bytes - and the collection's own host serves the
# same directory tree.  Measured on 30 November 2026: that host's
# listing of forecast/2026/12 carried the same 1452 files as
# forecast/2026/11 (the same inventory, so the product is whole), and
# the files' own Last-Modified was 12:36:38 GMT on the 30th of
# November - the December product, the day it was written.  So the
# fetch tries the canonical host first and falls back to the second.
BASES = ("https://dd.weather.gc.ca/today/model_cansips/100km",
         "https://hpfx.collab.science.gc.ca/today/model_cansips/100km")
CACHE = os.path.join(DATA, "cansips_msc")

# the members' own structure, from ECCC's readme: members 1-10 and 21-30
# are initialized on the last day of the month, members 11-20 and 31-40
# four days before that
MEMBERS = 40
MEMBER_MODEL = {**{i: "GEM5.2-NEMO" for i in range(1, 11)},
                **{i: "GEM5.2-NEMO" for i in range(11, 21)},
                **{i: "CanESM5" for i in range(21, 31)},
                **{i: "CanESM5" for i in range(31, 41)}}
HINDCAST_YEARS = list(range(1991, 2021))
# the leads this site draws: seven monthly windows plus the extension -
# ECCC's P00M to P07M, because ECCC's P00M is this site's lead month 1
LEADS = 8
MONTHLY_LEADS = 7


def log(msg):
    print("   %s" % msg, flush=True)


def init_of_product(y, m):
    """The initialization date of ECCC's product for the month (y, m).

    ECCC builds the product for the month M from runs initialized on the
    LAST DAY of the month before (members 1-10 and 21-30) and four days
    before that (members 11-20 and 31-40).  Measured: the product for
    December 2026 was written at 12:36:38 GMT on the 30th of November
    2026, and the product for November 2026 at 13:38 on the 31st of
    October.  So the card's init is that day - the "November 30th" the
    owner remembered - and not the month the forecast starts in.
    """
    py, pm = (y - 1, 12) if m == 1 else (y, m - 1)
    return "%04d-%02d-%02d" % (py, pm, calendar.monthrange(py, pm)[1])


def fetch_url(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "seasonal-graphics/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def listing(url):
    """The file names in a datamart directory.

    THE LISTING IS THE AUTHORITY.  The datamart gives a plain HTML
    listing of links, so the files that are there are read from it
    rather than guessed from the naming convention - a convention that
    can change, and a guess that would fail silently.
    """
    html = fetch_url(url).decode("utf-8", "replace")
    out = []
    for m in re.finditer(r'href="([^"]+\.grib2)"', html):
        name = m.group(1).split("/")[-1]
        if name not in out:
            out.append(name)
    return sorted(out)


def download(url, dest, force=False):
    if os.path.exists(dest) and os.path.getsize(dest) > 1000 and not force:
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    log("downloading %s" % os.path.basename(dest))
    with open(dest + ".part", "wb") as fh:
        fh.write(fetch_url(url, timeout=300))
    os.replace(dest + ".part", dest)
    return dest


def decode(path):
    """-> (lat, lon, [(month, values), ...]) the records of one file.

    The datamart's files hold one record per ensemble member, so the
    order of the records IS the member order.
    """
    import eccodes
    recs = []
    lat = lon = None
    with open(path, "rb") as f:
        while True:
            try:
                gid = eccodes.codes_grib_new_from_file(f)
            except Exception:
                break
            if gid is None:
                break
            try:
                step = int(eccodes.codes_get(gid, "step"))
                dd = int(eccodes.codes_get(gid, "dataDate"))
                d0 = datetime.datetime(dd // 10000, (dd // 100) % 100,
                                       dd % 100)
                valid = d0 + datetime.timedelta(hours=step)
                month = valid - datetime.timedelta(days=1)
                la = np.asarray(eccodes.codes_get_array(gid, "latitudes"), float)
                lo = np.asarray(eccodes.codes_get_array(gid, "longitudes"), float)
                vals = np.asarray(eccodes.codes_get_array(gid, "values"), float)
                ni = int(eccodes.codes_get(gid, "Ni"))
                nj = int(eccodes.codes_get(gid, "Nj"))
                # THE VALUES COME BACK FLAT: one long array of the grid,
                # row by row, with the LONGITUDE varying fastest.  The
                # latitudes and the longitudes come back the same way -
                # one value per grid point - so the grid's own edges are
                # taken from the first row and the first column.
                #
                # The first run against the real datamart (30 November
                # 2026) took the flat array for a field and handed the
                # renderers a 64800-point "latitude".
                vals = vals.reshape(nj, ni)
                if lat is None:
                    # THE LONGITUDE VARIES FASTEST: a row of the grid is
                    # ni points long, so the distinct latitudes are every
                    # ni-th value and the distinct longitudes are the
                    # FIRST ROW.
                    lat, lon = la[::ni][:nj], lo[:ni]
                recs.append(((month.year, month.month), vals))
            except Exception:
                pass
            eccodes.codes_release(gid)
    return lat, lon, recs


def lead_month(init, k):
    """The calendar month of ECCC's lead k (P00M is the init month)."""
    y, m = init
    m += k
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return (y, m)


def snow_fraction(temp, below=273.15, band=2.0):
    """The fraction of the month that is cold enough to snow.

    THE HOUSE'S RULE, THE SAME ONE EVERY OTHER CARD USES: one at or
    below -1 degC, half at 0 degC, none at or above +1 degC (the ERA5
    route's `clip(0.5 - (tmean - T0) / SNOW_BAND, 0, 1)` with a band of
    two).

    The rule here used to be its own - `clip((273.15 - t) / 10, 0, 1)`,
    half snow only at -5 degC - and the card's snowfall came out about
    HALF of every other card's for the same month, so a reader comparing
    the ECCC with the ECMWF on the same map was comparing two rules and
    not two forecasts.  A card that is not the house's rule is not a
    card of this site.

    The approximation that remains is declared: the fraction comes from
    the MONTHLY MEAN 2 m temperature, where the ERA5 route uses the
    fraction of the day's six-hourly steps.  The model's own temperature
    is used, not ERA5's, so the pattern is the model's own.
    """
    return np.clip(0.5 - (temp - below) / band, 0.0, 1.0)


def pack(values, months, lat, lon):
    """The npz convention this site's renderers read.

    A rate in m w.e. s-1, the latitudes DESCENDING and the longitudes
    ascending - the same convention the NOAA CFSv2 route writes, and
    the one `plot_snow_models.read_any` expects.
    """
    a = np.stack(values)                      # (nmonth, nlat, nlon) mm w.e.
    a = np.clip(a, 0.0, None)                 # snowfall cannot be negative
    order = np.argsort(lon)
    lon = np.asarray(lon)[order]
    lat = np.asarray(lat)
    if lat[0] < lat[-1]:                      # the datamart's grid runs
        lat = lat[::-1].copy()                # from the south pole up
        a = a[:, ::-1, :]
    a = a[:, :, order]
    sec = np.array([calendar.monthrange(*m)[1] * 86400.0 for m in months])
    return (a[None, :, :, :] / 1000.0 /
            sec[None, :, None, None]).astype(np.float32), lat, lon


def era5_climatology(lon, lat, months):
    """The ERA5 1991-2020 snowfall climatology on the model's grid.

    THE APPROXIMATION: this is ERA5's climatology, not the model's own
    hindcast, and the figure says so.  It is the same approximation
    the NOAA CFSv2 card carries, and it is only used until the
    model's own hindcast has been downloaded.
    """
    # THE GLOBAL FILE FIRST.  There are three: a global one (1.5 deg),
    # a CONUS one and a small sample, and the list used to start at the
    # CONUS one - so a GLOBAL model's baseline was a corner of the world
    # and most of the anomaly panels would have been the model's own
    # snowfall wearing a baseline's name.
    for name in ("era5_snow_clim_arco_global.npz",
                 "era5_snow_clim_arco_conus.npz",
                 "era5_snow_clim_arco.npz"):
        p = os.path.join(DATA, name)
        if os.path.exists(p):
            break
    else:
        return None
    d = np.load(p, allow_pickle=True)
    clat = np.asarray(d["lat"], float)
    clon = np.asarray(d["lon"], float)
    clon = np.where(clon > 180, clon - 360, clon)
    # A BASELINE THAT DOES NOT COVER THE MODEL'S OWN GRID IS NOT USED.
    lat = np.asarray(lat, float)
    if (float(clat.max()) < float(lat.max()) - 1.0
            or float(clat.min()) > float(lat.min()) + 1.0):
        return None
    clim = np.asarray(d["clim"], float)       # (nmonth, nlat, nlon) mm
    cmon = [int(x) for x in d["months"]]
    out = []
    for (y, m) in months:
        if m not in cmon:
            out.append(np.zeros((len(lat), len(lon))))
            continue
        out.append(interp(clim[cmon.index(m)], clat, clon, lat, lon))
    return out


def interp(src, slat, slon, lat, lon):
    """The source field on the target grid - nearest in latitude, linear
    in longitude (the same interpolation the CFSv2 route uses).

    THE LONGITUDES HAVE TO BE ON THE SAME FOOTING ON BOTH SIDES.  The
    climatology's are wrapped to -180..180 and the model's own run from
    0.5 to 359.5, so without this the eastern half of the model was
    matched to the MIRROR of the climatology's western half.
    """
    lon = np.asarray(lon, float)
    lon = np.where(lon > 180, lon - 360, lon)
    # THE SOURCE INDEX FOR EVERY POINT OF THE TARGET GRID.  The
    # difference matrix is (target, source), so the reduction is over the
    # SOURCE axis - it was over the target axis, and the index it
    # produced (358) pointed past the end of the source's own 240
    # longitudes.  The first run against the real datamart died on it.
    i = np.abs(slat[None, :] - lat[:, None]).argmin(axis=1)
    j = np.abs(slon[None, :] - lon[:, None]).argmin(axis=1)
    return src[np.ix_(i, j)]


def hindcast_climatology(init, months, lat, lon):
    """The model's OWN climatology, from the 1991-2020 hindcast.

    ONE-OFF AND BIG: the hindcast is thirty years of forty members for
    every lead, so it is pulled once and cached.  Until it is there the
    ERA5 approximation is used and the figure says so.
    """
    acc = {m: [] for m in months}
    for y in HINDCAST_YEARS:
        for m in range(1, 13):
            # THE HOST IS TRIED IN TURN, LIKE THE FORECAST'S.
            #
            # The hindcast path read a name that was never defined -
            # "BASE" is not a constant in this script; the hosts are the
            # tuple BASES - so the whole hindcast route died with a
            # NameError the moment it was asked for.  It was never
            # asked for, because the fetch runs without --hindcast and
            # falls back to the ERA5 approximation, so the defect sat
            # there quietly.
            names = []
            for base in BASES:
                u = "%s/hindcast/%04d/%02d/" % (base, y, m)
                try:
                    names = [n for n in listing(u)
                             if "PrecipRate_Sfc" in n]
                except Exception as e:
                    log("   %s is not reachable (%s)" % (base, str(e)[:70]))
                    continue
                if names:
                    break
            for n in names:
                k = re.search(r"_P(\d+)M\.grib2", n)
                if not k:
                    continue
                p = download("%s/hindcast/%04d/%02d/%s" % (base, y, m, n),
                             os.path.join(CACHE, "hindcast", "%04d%02d" % (y, m), n))
                _, _, recs = decode(p)
                for (mm, vals) in recs:
                    if mm in acc:
                        acc[mm].append(vals)
    out = []
    for mm in months:
        if acc[mm]:
            out.append(np.mean(np.stack(acc[mm]), axis=0))
        else:
            out.append(np.zeros((len(lat), len(lon))))
    return out


def fetch(init=None, do_hindcast=False):
    """The forecast route: the 1st's release, in the site's layout.

    THE INIT COMES FROM THE DATA.  The datamart's directory is keyed by
    the month the forecast starts in, and the release of the 1st is the
    NEXT month's directory - the December product sits in forecast/2026/12
    and appears on 1 December.  So the candidate months are tried and the
    newest one that holds files is the release; nothing is assumed about
    the date.
    """
    candidates = []
    if init:
        y, m = (int(init[:4]), int(init[5:7])) if isinstance(init, str) else init
        candidates = [(y, m)]
    else:
        now = datetime.datetime.now(datetime.timezone.utc)
        for k in (1, 0, -1):
            mm = now.month + k
            yy = now.year + (mm - 1) // 12
            mm = (mm - 1) % 12 + 1
            candidates.append((yy, mm))

    names = []
    url = ""
    init = None
    for base in BASES:
        for (y, m) in candidates:
            u = "%s/forecast/%04d/%02d/" % (base, y, m)
            log("the datamart: %s" % u)
            try:
                n = listing(u)
            except Exception as e:
                log("   not reachable (%s)" % str(e)[:90])
                continue
            if n:
                names, url, init = n, u, (y, m)
                break
        if names:
            break
    if not names:
        log("THE ECCC's OWN RELEASE COULD NOT BE REACHED from here.")
        log("the card keeps the data it has - the release cannot be "
            "fetched from this machine")
        return 0
    y, m = init
    # THE INIT IS THE PRODUCT'S OWN MONTH - "2026-12" - because that is
    # what ECCC calls it (the datamart's file names are 202612_...) and
    # because it is the first month of the forecast, which is what every
    # other card's init is too.  The members are initialized on the last
    # day of the month BEFORE (and, for a second group of them, four days
    # before that), and the product is written the same day - measured:
    # the December product was written at 12:36:38 GMT on 30 November
    # 2026.  So the card's note says that, and the card's init says the
    # month the forecast starts in.
    label = "%04d-%02d" % init
    log("the release: %s, written on %s" % (label, init_of_product(y, m)))

    want = {}
    for n in names:
        k = re.search(r"_P(\d+)M\.grib2", n)
        if not k:
            continue
        lead = int(k.group(1))
        # THE LEADS THIS SITE DRAWS ARE P00M TO P07M.  The datamart
        # carries the product out to P11M, and the test was "more than
        # eight", which let P08M through and then asked for a list that
        # has no ninth entry - the first run against the real datamart
        # died on it.
        if lead >= LEADS:
            continue
        # THE LEVEL MATTERS, AND IT IS NOT A MATTER OF THE VARIABLE'S
        # NAME.  ECCC publishes the 2 m temperature AND the 850 hPa
        # temperature under the same variable name (AirTemp), and the
        # release carries both: the first run against the real datamart
        # (30 November 2026) took them both, and the snow fraction was
        # then the MEAN of a surface and an upper-air temperature.  The
        # snow falls where the SURFACE is cold, so the 2 m file is the
        # one that counts, and the 850 hPa one is not wanted at all.
        # THE SEA SURFACE TEMPERATURE CARRIES NO LEVEL SEGMENT: its name
        # is "202612_MSC_CanSIPS_SeaSfcHeight-Geoid_LatLon1.0_P00M.grib2"
        # and not "..._Sfc_...", so a level-qualified pattern finds
        # nothing and the card's own SST is never fetched.
        for var, pat in (("PrecipRate", "_MSC_CanSIPS_PrecipRate_Sfc_"),
                         ("AirTemp", "_MSC_CanSIPS_AirTemp_AGL-2m_"),
                         ("SeaSfcHeight-Geoid",
                          "_MSC_CanSIPS_SeaSfcHeight-Geoid_")):
            if pat in n and n not in want:
                want[n] = (var, lead)

    d = os.path.join(MDIR, TAG)
    os.makedirs(d, exist_ok=True)
    months = [lead_month(init, k) for k in range(LEADS)]
    monthly_months = months[:MONTHLY_LEADS]
    lat = lon = None
    precip = {k: [] for k in range(LEADS)}
    temp = {k: [] for k in range(LEADS)}
    sst = []
    for n, (var, lead) in sorted(want.items(), key=lambda kv: (kv[1][1], kv[1][0])):
        p = download(url + n, os.path.join(CACHE, "forecast", "%04d%02d" % (y, m), n))
        la, lo, recs = decode(p)
        if la is None:
            continue
        if lat is None:
            lat, lon = la, lo
        for (mm, vals) in recs:
            if var == "PrecipRate":
                precip[lead].append(vals)
            elif var == "AirTemp":
                temp[lead].append(vals)
            elif var == "SeaSfcHeight-Geoid":
                sst.append((mm, vals))
        log("%s: %d record(s)" % (n, len(recs)))

    if not precip or not any(precip.values()):
        log("no precipitation in the datamart's release - nothing written")
        return 0

    # the monthly accumulation: the rate times the seconds of the month
    fcst = []
    for k in range(LEADS):
        if not precip[k]:
            fcst.append(np.zeros((len(lat), len(lon))))
            continue
        rate = np.mean(np.stack(precip[k]), axis=0)      # kg m-2 s-1
        mm = months[k]
        sec = calendar.monthrange(*mm)[1] * 86400.0
        frac = (np.mean(np.stack(temp[k]), axis=0) * 1.0
                if temp[k] else np.zeros_like(rate))
        f = snow_fraction(frac)
        fcst.append(rate * sec * f)                       # mm w.e.

    packed, la, lo = pack(fcst[:MONTHLY_LEADS], monthly_months, lat, lon)
    np.savez_compressed(os.path.join(d, "snowfall_monthly.npz"),
                        months=np.array(["%04d-%02d" % mm
                                         for mm in monthly_months]),
                        member_numbers=np.arange(1, MEMBERS + 1),
                        values=packed, lat=la, lon=lo,
                        meta=np.array(json.dumps(
                            dict(tag=TAG, name=NAME, init=label,
                                 members=MEMBERS,
                                 source="ECCC's own canSIPS, the MSC Datamart",
                                 note="the snowfall is derived: the "
                                      "precipitation times the fraction of "
                                      "the month that is cold enough to snow, "
                                      "from the model's own 2 m temperature"))))

    # THE EXTENSION: the lead past the sixth, in metres of water
    # equivalent (the renderer's convention for this file), with the
    # days the month actually covers.
    ext = fcst[MONTHLY_LEADS] if len(fcst) > MONTHLY_LEADS else None
    if ext is not None:
        order = np.argsort(lon)
        lo2 = np.asarray(lon)[order]
        la2 = np.asarray(lat)
        if la2[0] < la2[-1]:
            la2 = la2[::-1].copy()
            ext = ext[::-1, :]
        ext = ext[:, order] / 1000.0            # mm -> metres
        np.savez_compressed(os.path.join(d, "snowfall_ext.npz"),
                            months=np.array(["%04d-%02d" % months[MONTHLY_LEADS]]),
                            lat=la2, lon=lo2,
                            meta=np.array(json.dumps(dict(init=label))),
                            # (members, months, lat, lon): the ensemble
                            # mean is one member, and the extension is
                            # one month.  The reader indexes it that way.
                            acc=ext[None, None, :, :].astype(np.float32),
                            ndays=np.array([calendar.monthrange(
                                *months[MONTHLY_LEADS])[1]]))
        log("the extension (the lead past the sixth) is in place")

    # THE POOLED LEFTOVERS GO.
    #
    # The card's directory held the archive's pooled product until this
    # moment, and two of those files would be drawn in preference to the
    # card's own data - the renderer reads the GRIB before the npz - so
    # the card would show the ARCHIVE's snowfall while claiming ECCC's
    # own init.  That is exactly the drift this site keeps fixing.
    #
    # The upper air goes as well: ECCC's own product carries none, and
    # the card's 10 hPa panel is the ARCHIVE's release of the same two
    # systems, read from the pooled member (init_info.WIND_SOURCE) and
    # published under the card's own tag - one ECCC panel, not two.
    for stale in ("snowfall_monthly.grib", "snowfall_hindcast.grib",
                  "u10_daily.npz", "u10_monthly.grib", "enso.json"):
        p_stale = os.path.join(d, stale)
        if os.path.exists(p_stale):
            os.remove(p_stale)
            log("removed the card's %s - the archive's pooled copy" % stale)

    # the anomaly baseline
    clim = None
    if do_hindcast:
        clim = hindcast_climatology(init, months, lat, lon)
    if clim is None:
        # THE GRID THE BASELINE IS BUILT ON IS THE DATAMART'S OWN GRID -
        # THE SAME ONE THE FORECAST IS PACKED ON.
        #
        # The baseline used to be built on the grid pack() had just
        # REWRITTEN (the pack returns the latitudes descending), and then
        # packed again with the datamart's own ascending latitudes.  That
        # is two flips where there should be one, so the baseline ended up
        # on the NORTHERN hemisphere's values sitting over the SOUTHERN
        # one's places - and the anomaly panel came out blank, because the
        # ERA5 snowfall the mask looks for was nowhere to be found.
        #
        # The hindcast route above is given the same grid, and so is this
        # one: `lat` and `lon` are the datamart's own, untouched by the
        # pack of the forecast.
        clim = era5_climatology(lon, lat, months)
        note = ("the anomaly is against ERA5's 1991-2020 climatology - an "
                "approximation, until the model's own hindcast is pulled "
                "(--hindcast)")
        # THE DECLARATION THE FIGURES READ.  The baseline is ERA5's, not
        # the model's own, and the map's legend, the panel's descriptor
        # and the card's caption all have to say so - they read it from
        # here, so the three of them can never drift apart.
        baseline = ERA5_BASELINE
    else:
        note = "the anomaly is against the model's own 1991-2020 hindcast"
        baseline = None
    if clim is not None:
        packed, la, lo = pack(clim, months, lat, lon)
        np.savez_compressed(os.path.join(d, "snowfall_hindcast.npz"),
                            months=np.array(["%04d-%02d" % mm for mm in months]),
                            values=packed, lat=la, lon=lo,
                            meta=np.array(json.dumps(
                                dict(init=label, note=note, baseline=baseline))))

    # the sea surface temperature the ENSO plume is built on
    if sst:
        import eccodes
        with open(os.path.join(d, "sst_monthly.grib"), "wb") as out:
            src = os.path.join(CACHE, "forecast", "%04d%02d" % (y, m),
                               [n for n, (v, l) in want.items()
                                if v == "SeaSfcHeight-Geoid"][0])
            with open(src, "rb") as fh:
                out.write(fh.read())
        log("the sea surface temperature is in place")

    # register it
    sp = os.path.join(DATA, "models_fetched.json")
    st = json.load(open(sp)) if os.path.exists(sp) else {}
    st[TAG] = {"name": NAME, "centre": "eccc", "system": "cansips-msc",
               "init": label, "members": MEMBERS,
               "source": "ECCC's own canSIPS (the MSC Datamart)",
               "leads": LEADS,
               "note": "ECCC's own release, initialized on the last day of "
                       "the month before the forecast starts (measured: the "
                       "December product was written on 30 November 2026 at "
                       "12:36 UTC), ten days before the C3S archive releases "
                       "the same two systems on the 10th.  No upper-air "
                       "field of its own: the card's 10 hPa wind chart is "
                       "the C3S archive's release of the same two systems."}
    json.dump(st, open(sp, "w"), indent=1, sort_keys=True)
    log("registered %s on the %s init" % (TAG, label))

    # THE ARRIVAL TIME.  The recorder writes down when each new init
    # actually turned up, so the next month's schedule is planned
    # against the measurement and not against the calendar.
    try:
        import tools.seasonal_release_times as rel
        d = rel.load()
        rel.seed(d, ["%s=%s@%s" % (TAG, label, rel.stamp())])
        rel.save(d)
        log("the arrival is recorded")
    except Exception as e:
        log("the arrival could not be recorded (%s)" % str(e)[:90])
    return 0


def rebuild_clim(init=None):
    """Rebuild the anomaly baseline alone, from what is already here.

    THE BASELINE IS LOCAL.  It is ERA5's climatology, read from
    data/era5_snow_clim_arco_global.npz, and the only thing it needs from
    the datamart is the grid - which is in the cache, because the
    forecast was fetched from the same place.

    So a fault in the baseline can be repaired without pulling the
    forecast again: the grid comes from the cached file and the baseline
    is built on it.

    usage: python3 fetch_eccc_cansips.py --clim-only
    """
    d = os.path.join(MDIR, TAG)
    sp = os.path.join(DATA, "models_fetched.json")
    st = json.load(open(sp)) if os.path.exists(sp) else {}
    label = (init or st.get(TAG, {}).get("init") or "")
    if not label:
        print("no init is known - pass --init")
        return 1

    # THE GRID, FROM THE CACHE.
    lat = lon = None
    cache = os.path.join(CACHE, "forecast", label.replace("-", ""))
    for root, _dirs, files in os.walk(cache):
        for fn in sorted(files):
            if not fn.endswith(".grib2"):
                continue
            la, lo, _recs = decode(os.path.join(root, fn))
            if la is not None:
                lat, lon = la, lo
                break
        if lat is not None:
            break
    if lat is None:
        print("no cached datamart file to read the grid from (%s)" % cache)
        return 1
    log("the grid: %d latitudes, %d longitudes (ascending)"
        % (len(lat), len(lon)))

    y, m = int(label[:4]), int(label[5:7])
    months = [lead_month((y, m), k) for k in range(LEADS)]
    clim = era5_climatology(lon, lat, months)
    if clim is None:
        print("no ERA5 climatology to build the baseline from")
        return 1
    packed, la, lo = pack(clim, months, lat, lon)
    np.savez_compressed(os.path.join(d, "snowfall_hindcast.npz"),
                        months=np.array(["%04d-%02d" % mm for mm in months]),
                        values=packed, lat=la, lon=lo,
                        meta=np.array(json.dumps(
                            dict(init=label,
                                 note=("the anomaly is against ERA5's 1991-2020 "
                                      "climatology - an approximation, until "
                                      "the model's own hindcast is pulled "
                                      "(--hindcast)"),
                                 baseline=ERA5_BASELINE))))
    log("the baseline is rebuilt on the datamart's own grid")
    return 0


def main():
    do_hindcast = "--hindcast" in sys.argv
    init = None
    if "--init" in sys.argv:
        init = sys.argv[sys.argv.index("--init") + 1]
    if "--clim-only" in sys.argv:
        return rebuild_clim(init)
    return fetch(init, do_hindcast)


if __name__ == "__main__":
    sys.exit(main())
