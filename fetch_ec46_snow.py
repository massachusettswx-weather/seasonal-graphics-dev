"""The EC46's SNOWFALL: the 46-day run, its 5-day and 7-day windows.

THE OWNER'S ASK (30 November 2026): *"Out ahead of today's EC46, is create
5 and 7d snowfall anomalies for the 0-46d run as well as regular
snowfall, in the snowfall section, but only utilizing the interactive
maps."*

WHERE THE DATA COMES FROM.  The same store the polar-cap section already
uses: ECMWF's own Data Store (the ECDS service), the `s2s-forecasts`
process, the 46-day system.  The request is the same shape with the
surface fields instead of the pressure levels:

    POST https://ecds.ecmwf.int/api/retrieve/v1/processes/s2s-forecasts/execute
    {
      "inputs": {
        "origin": "ecmwf",
        "year": "2026", "month": "11", "day": "25", "time": "00:00",
        "level_type": "single_level",
        "variable": ["total_precipitation"],
        "forecast_type": ["control_forecast", "perturbed_forecast"],
        "leadtime_hour": ["24", "48", "72", ...],
        "area": [-90, -180, 90, 180], "data_format": "grib"
      }
    }

MEASURED (30 November 2026, the store's own answers):

  * The store serves the sub-seasonal system on a **240 x 121** grid -
    1.5 degrees, the same grid the site's ERA5 climatology is built on.
  * `total_precipitation` at a single step is the accumulation **since
    the start of the forecast**: the value at 24 h is the first day's
    rain and snow, the value at 48 h is the first two days together
    (measured: 1.44141 mm at 24 h and 2.30859 mm at 48 h, the same
    numbers as the six-hourly pull).  The day's own accumulation is
    therefore the DIFFERENCE between one step and the one before it.
  * `2_m_temperature` comes as the **daily average** over a 24-hour
    range: the range "24_48" is the average from 24 h to 48 h after the
    initialisation, and "0_24" is the first day.  A six-hourly request
    for the temperature returns only the FIRST day's average, so the
    temperature is asked for in 24-hour ranges, one per day.
  * One request for two variables comes back with two assets, one file
    each, and both have to be fetched.

THE SNOWFALL IS DERIVED, the way every other route on this site derives
it: the day's precipitation times the fraction of the day cold enough to
snow, from the model's **own** 2 m temperature:

    snow(day) = precip(day) x clip(0.5 - T_day / 2, 0, 1)

The fraction is one for a day whose mean temperature is at or below
-1 degC, half at 0 degC and none at or above +1 degC - the same rule
the ERA5 baseline is built with (`fetch_era5_snow_daily.py`), so the
model's snowfall and the climate it is measured against are made the
same way.

THE ANOMALY'S BASELINE is ERA5's own daily snowfall climatology for
1991-2020 - a DECLARED APPROXIMATION, because the EC46 has no hindcast
of its own to normalise against (every other model on this site is
normalised by its own hindcast).  The windows and the anomalies are
built from both by `export_ec46_map.py`, which is the script that puts
the EC46 on the interactive map.

WHAT IS WRITTEN.  `data/models/ec46/snowfall_daily.npz`: the ENSEMBLE
MEAN's daily snowfall as the water equivalent in METRES, on the model's
own grid - the site's convention - with the latitudes descending and the
longitudes ascending.

Run:  python3 fetch_ec46_snow.py [--run YYYY-MM-DD] [--days N]
"""
import datetime
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
DATA = os.path.join(HERE, "data")
MDIR = os.path.join(DATA, "models")
TAG = "ec46"
OUT = os.path.join(MDIR, TAG)
CACHE = os.path.join(DATA, "ec46_snow_cache")
# the decoded answer: the run's daily snowfall
SNOW = os.path.join(OUT, "snowfall_daily.npz")

# the run's length, in days
NDAYS = 46
# THE POLAR SECTION'S WINDOW: the series the charts are drawn from carries
# 45 days, and the map may only move to a run the section already has in
# hand - the map is the newer of the two only when the section is whole.
POLAR_DAYS = 45
# how many days one request asks for.  A week of the ensemble is about
# eighty megabytes, which the store serves happily, and the queue holds
# two jobs at a time.
CHUNK_DAYS = 7
# the model's own grid, measured off the store's own answer
NI, NJ = 240, 121
T0 = 273.15
# the fraction of a day that is cold enough to snow, from the day's mean
# temperature: one at or below -1 degC, half at 0 degC, none at or above
# +1 degC.  The ERA5 baseline is built with the SAME rule.
SNOW_BAND = 2.0


def log(msg):
    print("   %s" % msg, flush=True)


def site_run():
    """The run the site's EC46 section is on.

    IT IS READ FROM THE POLAR SERIES - the file the charts are drawn from
    and the file the publisher reads - and not from the jobs state.  The
    jobs state keeps every run it ever touched, so the FIRST entry in it
    is the OLDEST run the site ever had: the map was drawn for the
    2026-11-25 run while the section itself was on 2026-11-27, and the
    two halves of the same product were two days apart.  That is the one
    thing this house checks for, and it was checked against the wrong
    file.

    THE SERIES MUST BE WHOLE.  A run that is still being downloaded is
    not a run the site is on yet, and the map must not move ahead of the
    charts: the map keeps the run it has until the section has the new
    one.
    """
    p = os.path.join(DATA, "polar_ec46_z.json")
    if not os.path.exists(p):
        return None
    try:
        st = json.load(open(p))
    except Exception:
        return None
    rec = st.get(TAG) or {}
    run = rec.get("run")
    days = len(rec.get("times") or [])
    if not run:
        return None
    if days < POLAR_DAYS:
        log("the polar series is only %d of %d days - the map keeps the run"
            " it has" % (days, POLAR_DAYS))
        return None
    try:
        d, t = run.split()
    except ValueError:
        return None
    # THE POLAR SERIES WRITES THE CYCLE AS "00Z"; THE STORE WANTS "00:00",
    # and a request with the wrong form of the time is ACCEPTED and then
    # FAILS - so the cycle is put into the store's own shape here.
    if t.endswith("Z"):
        t = t[:-1] + ":00"
    try:
        return datetime.date(int(d[:4]), int(d[5:7]), int(d[8:10])), t
    except ValueError:
        return None


def day_steps(k0, n):
    """The lead steps of the days k0 .. k0+n-1 of the run.

    The step of day k is 24*k hours after the initialisation, so the
    first day is the step 24 and the fortysixth is the step 1104.
    """
    return ["%d" % (24 * (k + 1)) for k in range(k0, k0 + n)]


def day_ranges(k0, n):
    """The 24-hour ranges of the days k0 .. k0+n-1 of the run.

    The range of day k is "24(k-1)_24k", so the first day is "0_24".
    """
    return ["%d_%d" % (24 * k, 24 * (k + 1)) for k in range(k0, k0 + n)]


def submit(s, run_date, run_time, variable, leadtimes):
    """-> the job id of the request."""
    import fetch_polar_ec46 as FP
    req = {"origin": "ecmwf",
           "year": "%04d" % run_date.year, "month": "%02d" % run_date.month,
           "day": "%02d" % run_date.day, "time": run_time,
           "level_type": "single_level",
           "variable": [variable],
           "forecast_type": ["control_forecast", "perturbed_forecast"],
           "leadtime_hour": list(leadtimes),
           "area": [-90.0, -180.0, 90.0, 180.0],
           "data_format": "grib"}
    r = s.post(FP.EXEC, json={"inputs": req,
                              "outputs": {"asset": {"value": {"type": "file"}}}},
               timeout=900)
    if r.status_code == 403:
        raise SystemExit(FP.licence_refusal(r))
    if r.status_code >= 400:
        raise RuntimeError("submit failed HTTP %d: %s" % (r.status_code, r.text[:300]))
    j = r.json()
    return j.get("jobID") or j.get("processID")


def download_all(s, jid, out_dir, prefix):
    """Every asset of a job, one file each.

    THE STORE MAKES ONE ASSET PER VARIABLE.  The polar script only ever
    asked for one variable, so it took the first link; a request for two
    variables comes back with two, and the second one has to be fetched as
    well or the precipitation is missing.

    THE FILES ARE NAMED AFTER THE VARIABLE, not after their place in the
    list: two jobs write into the same directory, and the second job's
    first asset is the second job's first asset - so the names have to
    say which field they hold, or one of them is silently overwritten.
    """
    import fetch_polar_ec46 as FP
    os.makedirs(out_dir, exist_ok=True)
    r = s.get("%s/retrieve/v1/jobs/%s/results" % (FP.ECDS, jid), timeout=120)
    res = r.json()
    asset = res.get("asset") or {}
    value = asset.get("value") or {}
    links = []
    if "href" in value:
        links.append(value["href"])
    for extra in (asset.get("additional") or []):
        v = extra.get("value") or {}
        if "href" in v:
            links.append(v["href"])
    paths = []
    for i, link in enumerate(links):
        p = os.path.join(out_dir, "%s_%02d.grib" % (prefix, i))
        # THE ASSET LIVES ON THE STORE'S OWN OBJECT STORE, and that
        # connection drops now and then (measured 30 November 2026: the
        # TLS session closed half way through the download).  The file is
        # written to a .part and only moved into place when it is whole,
        # so a broken download is simply tried again.
        for attempt in range(4):
            try:
                with s.get(link, stream=True, timeout=1800) as dr:
                    with open(p + ".part", "wb") as fh:
                        for chunk in dr.iter_content(4 * 1024 * 1024):
                            if chunk:
                                fh.write(chunk)
                os.replace(p + ".part", p)
                break
            except Exception as e:
                if os.path.exists(p + ".part"):
                    os.remove(p + ".part")
                if attempt == 3:
                    raise RuntimeError("the download of %s failed: %s"
                                       % (p, str(e)[:160]))
                print("   the download broke (%s) - trying again"
                      % str(e)[:80], flush=True)
                time.sleep(10)
        paths.append(p)
    return paths


def decode(paths):
    """-> the messages of a chunk, grouped by variable and lead time.

    `tp` is keyed by the step (the accumulation since the start of the
    forecast) and `2t` by the range's end (the daily average); both are
    keyed by the member number.
    """
    import eccodes
    tp = {}
    t2 = {}
    members = set()
    lat = lon = None
    shape = None
    for p in paths:
        with open(p, "rb") as f:
            while True:
                try:
                    gid = eccodes.codes_grib_new_from_file(f)
                except Exception:
                    break
                if gid is None:
                    break
                try:
                    var = eccodes.codes_get(gid, "shortName")
                    step = str(eccodes.codes_get(gid, "step"))
                    num = int(eccodes.codes_get(gid, "number"))
                    vals = np.asarray(eccodes.codes_get_array(gid, "values"),
                                      np.float32)
                    if lat is None:
                        # THE GRID IS THE FILE'S OWN: Ni columns and Nj
                        # rows.  The "latitudes" key gives the value at
                        # EVERY point, not the axis, so the axis is taken
                        # from the first row and the first column.
                        ni = int(eccodes.codes_get(gid, "Ni"))
                        nj = int(eccodes.codes_get(gid, "Nj"))
                        la = np.asarray(eccodes.codes_get_array(gid, "latitudes"),
                                        float).reshape(nj, ni)
                        lo = np.asarray(eccodes.codes_get_array(gid, "longitudes"),
                                        float).reshape(nj, ni)
                        lat, lon = la[:, 0], lo[0, :]
                        # THE VALUES COME FLAT, in the grid's own order: the
                        # rows from the north pole south, and the columns
                        # from west to east - which is the order the site's
                        # own arrays use.
                        shape = (nj, ni)
                    if shape is not None:
                        vals = vals.reshape(shape)
                    members.add(num)
                    if var == "tp":
                        tp.setdefault(int(step), {})[num] = vals
                    elif var == "2t":
                        # the step of a daily average is written "24-48"
                        end = int(step.split("-")[-1])
                        t2.setdefault(end, {})[num] = vals
                except Exception:
                    pass
                eccodes.codes_release(gid)
    return tp, t2, members, lat, lon


def daily_snowfall(tp, t2, k0, n, carry=None):
    """-> the ensemble mean's daily snowfall, in mm w.e.

    The precipitation of a day is the difference between the step that
    ends the day and the step that ended the day before; the fraction
    that falls as snow comes from the day's own mean temperature.

    `carry` is the cumulative value at the end of the PREVIOUS chunk, per
    member.  It is needed because a chunk's FIRST day has its
    predecessor's step in the chunk before - and without it the day's
    "share" is the whole accumulation since the start of the run, which
    is a number that grows with every chunk (and the fields came out
    with a spike on the first day of every chunk).
    """
    out = np.zeros((n, NJ, NI), np.float64)
    for k in range(k0, k0 + n):
        h = 24 * (k + 1)
        cum = tp.get(h)
        prev = tp.get(h - 24)
        if prev is None:
            prev = carry or {}
        temp = t2.get(h)
        if cum is None or temp is None:
            raise RuntimeError("day %d: the store sent no %s"
                               % (k + 1, "precipitation" if cum is None
                                  else "temperature"))
        nums = sorted(set(cum) & set(temp))
        if not nums:
            raise RuntimeError("day %d: no member has both" % (k + 1))
        acc = np.zeros((NJ, NI), np.float64)
        for num in nums:
            inc = cum[num].astype(np.float64)
            if num in prev:
                inc = inc - prev[num].astype(np.float64)
            # the fraction of the day cold enough to snow
            frac = np.clip(0.5 - (temp[num].astype(np.float64) - T0) / SNOW_BAND,
                           0.0, 1.0)
            acc += inc * frac
        out[k - k0] = acc / len(nums)
    return out


def main():
    import fetch_polar_ec46 as FP
    run_date = None
    run_time = "00:00"
    if "--run" in sys.argv:
        v = sys.argv[sys.argv.index("--run") + 1]
        # the run's own parser, so that a run named on the command line
        # comes out in the store's shape whichever way it was written
        run_date, run_time = FP.parse_run(v)
    ndays = NDAYS
    if "--days" in sys.argv:
        ndays = int(sys.argv[sys.argv.index("--days") + 1])

    s = FP.session()
    if run_date is None:
        found = site_run()
        if found is None:
            d, t, _ = FP.latest_run(s)
            if d is None:
                print("   the store has no EC46 run that serves the window")
                return 1
            run_date, run_time = d, t
        else:
            run_date, run_time = found
    log("the run: %s %s" % (run_date, run_time))

    # THE RUN ON DISK.  The polar fetch does not ask the archive for a
    # run it already has, and neither does this one: the snowfall of a
    # run is half a gigabyte, and the store's queue is slow.
    if os.path.exists(SNOW):
        try:
            z = np.load(SNOW, allow_pickle=True)
            meta = json.loads(str(z["meta"]))
            days = int(len(z["days"]))
            # the run must be the run AND it must be WHOLE: a file
            # written by an interrupted pull carries fewer days and
            # would publish a map with a hole in it.
            if meta.get("init") == run_date.isoformat() and days == NDAYS:
                log("the snowfall of that run is already on disk (%d days) - "
                    "nothing to pull" % days)
                return 0
        except Exception:
            pass

    os.makedirs(OUT, exist_ok=True)
    os.makedirs(CACHE, exist_ok=True)

    all_days = []
    all_snow = []
    lat = lon = None
    # the cumulative value at the end of the previous chunk
    carry = {}
    for k0 in range(0, ndays, CHUNK_DAYS):
        n = min(CHUNK_DAYS, ndays - k0)
        cdir = os.path.join(CACHE, "%s_%02d" % (run_date, k0))
        os.makedirs(cdir, exist_ok=True)
        # THE TWO FIELDS ARE FETCHED AND CACHED ON THEIR OWN.  The store
        # fails a job now and then (measured 30 November 2026: the very
        # same request failed three times running and then served), and a
        # download can break half way through, so a field that is already
        # on disk is not asked for again.
        for variable, leads, path, what in (
                ("total_precipitation", day_steps(k0, n),
                 os.path.join(cdir, "total_precipitation_00.grib"),
                 "the precipitation"),
                ("2_m_temperature", day_ranges(k0, n),
                 os.path.join(cdir, "2_m_temperature_00.grib"),
                 "the temperature")):
            if os.path.exists(path):
                continue
            ok = False
            for attempt in range(6):
                jid = submit(s, run_date, run_time, variable, leads)
                log("submitted %s for days %d-%d (job %s)"
                    % (what, k0 + 1, k0 + n, jid[:8]))
                state = FP.wait(s, jid)
                if state == "done":
                    try:
                        download_all(s, jid, cdir, variable)
                    except Exception as e:
                        log("   the download failed (%s) - trying again"
                            % str(e)[:100])
                        FP.wait_for_queue(s, 1, tries=60)
                        continue
                    if os.path.exists(path):
                        ok = True
                        break
                log("   the store answered '%s' - asking again" % state)
                FP.wait_for_queue(s, 1, tries=60)
            if not ok:
                log("   the store would not serve %s for days %d-%d"
                    % (what, k0 + 1, k0 + n))
                return 1
        paths = [os.path.join(cdir, "total_precipitation_00.grib"),
                 os.path.join(cdir, "2_m_temperature_00.grib")]
        tp, t2, members, la, lo = decode(paths)
        lat, lon = la, lo
        snow = daily_snowfall(tp, t2, k0, n, carry)
        # THE CARRY: the cumulative value at the last step of this chunk,
        # which is the predecessor the NEXT chunk's first day needs.
        last = tp.get(24 * (k0 + n))
        carry = dict(last) if last else {}
        all_snow.append(snow)
        all_days += [(run_date + datetime.timedelta(days=k)).isoformat()
                     for k in range(k0, k0 + n)]
        # THE RAW GRIB IS KEPT until the whole run is decoded, so a
        # mistake in the arithmetic can be put right without asking the
        # store for the run again; it is deleted when the answer is
        # written.
        log("days %d-%d: %d member(s), max %.1f mm w.e."
            % (k0 + 1, k0 + n, len(members), float(np.nanmax(snow))))

    snow = np.concatenate(all_snow, axis=0)
    # A DAY IS NAMED BY THE DAY IT COVERS: the model's day 1 is the
    # accumulation from the initialisation to the initialisation plus
    # twenty-four hours, which is the calendar day the initialisation
    # names.  (The ERA5 baseline names its days the same way, so the two
    # can be put side by side.)
    # the water equivalent in METRES, the site's convention
    np.savez_compressed(
        SNOW,
        days=np.array(all_days),
        lat=np.asarray(lat, float),
        lon=np.asarray(lon, float),
        values=(snow / 1000.0)[None, :, :, :].astype(np.float32),
        meta=np.array(json.dumps(dict(
            tag=TAG, name="ECMWF EC46", init=run_date.isoformat(),
            members=len(members), source="ECMWF's own store (the ECDS "
                                        "s2s-forecasts process), the 46-day "
                                        "system",
            note="the ensemble mean's daily snowfall: the day's "
                 "precipitation times the fraction of the day cold enough "
                 "to snow, from the model's own 2 m temperature"))))
    log("wrote %s" % SNOW)
    # THE RAW GRIB IS DELETED NOW: the run is decoded and the answer is
    # written, and the store keeps the run for anybody else who asks.
    import shutil
    shutil.rmtree(CACHE, ignore_errors=True)
    with open(os.path.join(OUT, "snowfall_daily.json"), "w") as fh:
        json.dump({"run": run_date.isoformat(), "days": len(all_days),
                   "first": all_days[0] if all_days else None,
                   "last": all_days[-1] if all_days else None,
                   "members": len(members)}, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
