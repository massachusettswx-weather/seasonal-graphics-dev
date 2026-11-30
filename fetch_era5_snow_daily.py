"""ERA5's DAILY snowfall climatology (1991-2020), on the whole world.

WHAT THIS IS FOR.  The EC46 is a 46-day run with no hindcast of its own,
so the anomaly of a 5-day or a 7-day window has to be measured against a
CLIMATE NORMAL - and a window that is five or seven days long cannot be
measured against a monthly normal without pretending the month is flat.
So the baseline here is a daily one: the same ERA5, the same arithmetic
the rest of the site uses, but kept at the resolution of a day.

THE HOUSE RULE, AND WHERE IT IS BROKEN.  Every other panel on this site
is normalised by ITS OWN model's hindcast climate, because a model that
is three times drier than the others should say so.  The EC46 has no
hindcast to normalise against, so ERA5 stands in for it - and that is a
DECLARED APPROXIMATION, not the same thing.  It is written into the
manifest and the legend, so the reader knows what the anomaly is
measured against.

THE ARITHMETIC.  The same one `fetch_era5_snow_arco.py` uses, kept at
the resolution of a day:

    snow(day) = precip_24h(day) x fraction of the day cold enough to snow

`total_precipitation_24hr` at 00Z is the calendar day's own
accumulation (00Z to 00Z), and the day's mean 2 m temperature is the
mean of its four 6-hourly values (00Z, 06Z, 12Z and 18Z).  The
fraction is one for a day whose mean temperature is at or below -1 degC,
half at 0 degC and none at or above +1 degC - the SAME rule the EC46's
own snowfall is built with, so the model's field and the climate it is
measured against are made the same way.

THE GRID.  The ARCO store's own grid: 240 x 121 at 1.5 degrees - the
same grid the EC46 comes on, which is why the two can be compared cell
by cell.  The longitude here runs 0 to 360 and the latitude from the
south pole north, which is the store's order; the exporter turns it into
the model's order.

Run:  python3 fetch_era5_snow_daily.py [--from 11-01] [--to 03-31]
"""
import argparse
import datetime
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
CACHE = os.path.join(DATA, "arco_chunks")
CKPT = os.path.join(DATA, "era5_daily_ckpt")
BUCKET = "https://storage.googleapis.com/gcp-public-data-arco-era5/"
STORE = "ar/1959-2022-6h-240x121_equiangular_with_poles_conservative.zarr"
EPOCH = datetime.date(1959, 1, 1)
T0 = 273.15
NCHUNK_STEPS = 8
VARS = ("total_precipitation_24hr", "2m_temperature")
NCHUNKS = 8
# the fraction of a day that is cold enough to snow, from the day's mean
# temperature: one at or below -1 degC, half at 0 degC, none at or above
# +1 degC.  The EC46's own snowfall is built with the SAME rule.
SNOW_BAND = 2.0


def _decode(buf):
    import numcodecs
    try:
        out = numcodecs.Blosc().decode(buf)
    except Exception:
        out = buf
    if isinstance(out, (bytes, bytearray)):
        out = np.frombuffer(out, dtype="<f4")
    return np.asarray(out, dtype=np.float32)


def fetch_chunk(var, k):
    """-> the chunk as (8, 240, 121), or None when the store has not got it."""
    url = "%s%s/%s/%d.0.0" % (BUCKET, STORE, var, k)
    for attempt in range(3):
        try:
            buf = urllib.request.urlopen(url, timeout=90).read()
            arr = _decode(buf)
            return arr.reshape(NCHUNK_STEPS, -1, 121)
        except Exception:
            if attempt == 2:
                return None
    return None


def step_index(day):
    """The 6-hourly ARCO index of 00Z on `day`."""
    return (day - EPOCH).days * 4


def calendar_days(m_from, m_to):
    """The calendar days of the span: (month, day) for each.

    The span crosses the turn of the year (November to March), so the
    months are walked from the first one and the year is rolled over
    when the month goes past December.
    """
    out = []
    mo = m_from[0]
    while True:
        for d in range(1, 32):
            try:
                datetime.date(2001, mo, d)
            except ValueError:
                break
            out.append((mo, d))
        if (mo, 31) == m_to:
            break
        mo = mo + 1 if mo < 12 else 1
        if (mo, 1) == m_to:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="mfrom", default="11-01",
                    help="the first calendar day, MM-DD")
    ap.add_argument("--to", dest="mto", default="03-15",
                    help="the last calendar day, MM-DD")
    ap.add_argument("--start", type=int, default=1991)
    ap.add_argument("--end", type=int, default=2020)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--out", default="era5_snow_daily_clim.npz")
    args = ap.parse_args()

    mf = tuple(int(x) for x in args.mfrom.split("-"))
    mt = tuple(int(x) for x in args.mto.split("-"))
    days = calendar_days(mf, mt)
    ndays = len(days)
    print("the span: %d calendar day(s), %02d-%02d to %02d-%02d"
          % (ndays, mf[0], mf[1], mt[0], mt[1]), flush=True)

    out_npz = os.path.join(DATA, args.out)
    if os.path.exists(out_npz):
        print("already have", out_npz)
        return 0
    os.makedirs(CKPT, exist_ok=True)

    # where each day sits in the answer
    index = {d: i for i, d in enumerate(days)}

    total = None
    nyears = 0
    ckpt = os.path.join(CKPT, "daily_sum.npz")
    if os.path.exists(ckpt):
        z = np.load(ckpt)
        total = z["sum"]
        nyears = int(z["nyears"])
        print("   %d year(s) already summed" % nyears, flush=True)

    for y in range(args.start, args.end + 1):
        acc = np.zeros((ndays, 121, 240), np.float64)
        # the chunk that carries each day, for THIS year: the store's
        # chunks are two days long and are aligned to the epoch, and a
        # leap year shifts them
        want = {}
        for mo, d in days:
            day = datetime.date(y, mo, d)
            si = step_index(day)
            want.setdefault(si // NCHUNK_STEPS, []).append((si, mo, d))
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {}
            for k in want:
                for v in VARS:
                    futs[ex.submit(fetch_chunk, v, k)] = (v, k)
            got = {}
            for f in as_completed(futs):
                v, k = futs[f]
                arr = f.result()
                if arr is not None:
                    got[(v, k)] = arr
        missing = 0
        for k, items in want.items():
            p = got.get(("total_precipitation_24hr", k))
            t = got.get(("2m_temperature", k))
            if p is None or t is None:
                missing += 1
                continue
            for si, mo, d in items:
                off = si - k * NCHUNK_STEPS
                precip = p[off]                       # (240, 121) metres
                temps = t[off:off + 4]                # (4, 240, 121)
                # THE DAY'S OWN MEAN TEMPERATURE, and the fraction of the
                # day cold enough to snow: one at or below -1 degC, half
                # at 0 degC, none at or above +1 degC.  This is the SAME
                # rule the EC46's own snowfall is built with, so the
                # model's field and the climate it is measured against
                # are made the same way - and the anomaly between them is
                # the model's, not the rule's.
                tmean = temps.mean(axis=0)
                frac = np.clip(0.5 - (tmean - T0) / SNOW_BAND, 0.0, 1.0)
                snow = (precip * frac) * 1000.0       # mm w.e.
                acc[index[(mo, d)]] = snow.T
        if missing:
            print("   %d: %d chunk(s) missing" % (y, missing), flush=True)
        total = acc if total is None else total + acc
        nyears += 1
        np.savez_compressed(ckpt, sum=total, nyears=np.array([nyears]))
        print("   %d done (%d year(s), %d chunk(s) a year)"
              % (y, nyears, len(want)), flush=True)

    clim = (total / max(1, nyears)).astype(np.float32)
    # the store's order: the latitude from the south pole north, the
    # longitude from 0 eastwards
    lat = np.linspace(-90.0, 90.0, 121)
    lon = np.linspace(0.0, 360.0 - 1.5, 240)
    np.savez_compressed(out_npz, clim=clim,
                        days=np.array(["%02d-%02d" % (mo, d) for mo, d in days]),
                        lat=lat, lon=lon,
                        years=np.array([args.start, args.end]),
                        nyears=np.array([nyears]))
    print("saved", out_npz, clim.shape, "mm w.e. per day", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
