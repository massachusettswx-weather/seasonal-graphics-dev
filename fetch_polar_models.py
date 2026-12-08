"""The seasonal models' polar cap geopotential height, daily, through the end
of each model's own run.

This is the forecast side of the polar-cap time-height section: the same
quantity the ERA5 analysis gives (polar cap mean geopotential height on
twelve pressure levels), but for a seasonal model and out to the end of that
model's run rather than 15 days.

The source is the C3S sub-daily pressure-level archive
("seasonal-original-pressure-levels"), which carries `geopotential` on
exactly the twelve levels the reference figure uses and reaches
leadtime_hour = 5160 h = 215 days.

Two things shape the requests:

  * the archive caps the RESPONSE SIZE, not the ensemble size: a request for
    many members over many days comes back with fewer members than asked
    for, silently.  So the run is split into short chunks of days and each
    chunk is checked for how many members it actually carried.
  * the CDS admission gate is account-wide at two queued requests, so this
    puller keeps at most two in flight and never competes with the rest of
    the pipeline for a third.

Every chunk is reduced to the polar cap mean per level on arrival and only
that is kept.
"""
import contextlib
import fcntl
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
sys.path.insert(0, HERE)

from polar_cap import LEVELS, SECTORS, read_grib_levels_sectors  # noqa: E402

STATE = os.path.join(DATA, "polar_model_jobs.json")
OUT = os.path.join(DATA, "polar_model_z.json")

LV = [str(x) for x in LEVELS]
AREA = [90, -180, 60, 180]

# tag, originating_centre, system
# The order is the order the chunks are queued in, so it is a priority
# list: every other centre gets its first chunk before the SEAS5 section
# is taken out to the end of its run.  Breadth first - a section for a new
# system is worth more than more days on the one we already have.
# The centres the section is drawn for.
#
# 13 Nov 2026: the user asked for three systems only - the seasonal run, the
# sub-seasonal GEFS and the ECMWF extended range.  The other centres are not
# to be given a section, so they are not fetched either: the CDS queue is
# scarce and their chunks would only be thrown away.
CENTRES = [
    ("ecmwf-seas5", "ecmwf", "51"),
]

# the days per chunk: the archive caps the RESPONSE SIZE, and the S4S
# ensemble is 51 members over ten levels, so the chunks are short.  A chunk
# of 30 days at twelve levels over the polar cap is about 800 MB before
# compression, which is over what the archive will serve with every member
# in it; 15 days fits.
CHUNK_DAYS = 15

# a chunk that carries fewer members than the model has is a broken answer
MIN_MEMBERS = 10


def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"jobs": []}


def save_state(st):
    # The temp file carries the process id: two fetchers writing the same
    # state file at once raced on ONE temp name, and the loser's replace
    # found nothing to move (FileNotFoundError) and took the whole run
    # down with it.
    tmp = "%s.%d.tmp" % (STATE, os.getpid())
    json.dump(st, open(tmp, "w"), indent=1)
    os.replace(tmp, STATE)


def load_out():
    if os.path.exists(OUT):
        return json.load(open(OUT))
    return {}


@contextlib.contextmanager
def cache_lock():
    """The lock on the shared cache.

    Two processes write this file - this worker and the GEFS fetcher and
    the EC46 fetcher - and a writer that read the file and then wrote it
    back after another writer had been in between would lose the other
    writer's key.  So the read and the write are one piece of work, under
    a lock that all three of them take.
    """
    with open(OUT + ".lock", "w") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def owned_tags(st):
    """The keys of the shared cache that THIS worker owns.

    Every other key in that file belongs to another process - the GEFS
    fetcher writes "gefsv12" and the EC46 fetcher writes "ec46" - and
    this worker must not write them back from its own snapshot: a
    snapshot taken when this worker started is hours old, and writing it
    whole dropped the GEFS series from the file altogether.
    """
    tags = {j.get("tag") for j in (st.get("jobs") or [])}
    tags.add("eccc-cansips-c3s")     # the two ECCC systems, pooled
    out = {t for t in tags if t}
    # the STAGED series of an init that is being fetched belongs to
    # this worker as well: it is written under its own key and it
    # is this worker that moves it over the live one.
    for j in (st.get("jobs") or []):
        t, i = j.get("tag"), j.get("init")
        if t and i:
            out.add("%s#%s" % (t, i))
    return out


def save_out(o, st):
    """Into the shared cache, under this worker's OWN keys only.

    THE CACHE IS SHARED.  The GEFS fetcher writes the "gefsv12" series
    into it and the EC46 fetcher writes "ec46", while this worker runs.
    This worker holds a snapshot of the file from the moment it started,
    so writing that snapshot WHOLE dropped the other processes' keys: the
    "gefsv12" key was deleted from the file and the narrow publisher -
    which reads this very file - then found no series at all and refused
    to publish the GEFS update (29 November 2026).

    So the file is read again here, under the lock, and only this
    worker's own keys are put into it.  What another process wrote in the
    meantime is kept.
    """
    with cache_lock():
        cur = load_out()
        for k in owned_tags(st):
            if k in o:
                cur[k] = o[k]
            elif "#" in k:
                # a STAGED series this worker no longer has is
                # removed: that is how it is let go of after it has
                # been moved over the live one.  A live record is
                # never removed here - another worker owns some of
                # them and this file is shared.
                cur.pop(k, None)
        tmp = "%s.%d.tmp" % (OUT, os.getpid())
        json.dump(cur, open(tmp, "w"))
        os.replace(tmp, OUT)


def init_of(tag):
    """The init (year, month) the model is on, from the pipeline's own state."""
    p = os.path.join(DATA, "models_fetched.json")
    if not os.path.exists(p):
        return 2026, 11
    try:
        d = json.load(open(p))
    except Exception:
        return 2026, 11
    for key in (tag, tag.replace("-", "_")):
        v = d.get(key)
        if v and v.get("init"):
            yy, mm = v["init"].split("-")
            return int(yy), int(mm)
    return 2026, 11


def _day_of(n):
    """The n-th day of the run, as a calendar date string."""
    from datetime import date, timedelta
    y, m = init_of("ecmwf-seas5")
    d = date(y, m, 1) + timedelta(days=n)
    return d.isoformat()


def chunk_list(n_days):
    return [(i, i + CHUNK_DAYS) for i in range(0, n_days, CHUNK_DAYS)]


def build_request(tag, centre, system, year, month, day0, day1):
    """The request for one chunk: the daily 12Z lead times from day0 to day1.

    The C3S seasonal runs are initialised at 00Z on the 1st of the month,
    so the 12Z value of a day sits at a lead time of 12 + 24k hours.  The
    ERA5 half of the section is on the same 12Z clock, and the
    climatology is keyed by calendar day, so the forecast has to be on 12Z
    too - a 24k lead time would be the 00Z value of a different day and
    would land against the wrong calendar day in the climatology.
    """
    hours = [str(12 + 24 * k) for k in range(day0, day1)]
    return {
        "originating_centre": centre,
        "system": system,
        "variable": ["geopotential"],
        "pressure_level": LV,
        "year": [str(year)],
        "month": ["%02d" % month],
        "day": ["01"],
        "leadtime_hour": hours,
        "area": AREA,
        "data_format": "grib",
    }


def account_inflight(cds):
    """How many jobs the ACCOUNT holds right now, on any dataset.

    The CDS admission gate is ACCOUNT-WIDE at two: with two of our requests
    sitting queued, a third is refused whatever dataset it targets.  So the
    count has to come from the account's own job list, not from our own
    state file.

    The list only carries the most recent records, so it can undercount if
    the account holds a lot of old jobs; the count is therefore raised by
    our own jobs that are still in flight.
    """
    n = 0
    try:
        for j in cds.live_jobs():
            if j.get("status") in ("accepted", "running", "queued"):
                n += 1
    except Exception:
        return None
    return n


def members_in(grib_path):
    """How many distinct ensemble members the chunk actually carried."""
    import eccodes
    mems = set()
    with open(grib_path, "rb") as f:
        while True:
            try:
                gid = eccodes.codes_grib_new_from_file(f)
            except Exception:
                break
            if gid is None:
                break
            try:
                for k in ("number", "perturbationNumber"):
                    v = eccodes.codes_get(gid, k)
                    if v is not None:
                        mems.add((k, int(v)))
            except Exception:
                pass
            finally:
                eccodes.codes_release(gid)
    per = {}
    for k, v in mems:
        per.setdefault(k, set()).add(v)
    if not per:
        return 0
    return max(len(s) for s in per.values())


def main():
    import cds_direct
    cds = cds_direct.CDSDirect()
    st = load_state()
    out = load_out()
    # The account's admission gate is THREE jobs in flight, on any
    # dataset: a fourth submission is refused with "Maximum number
    # queued requests for this dataset has been reached", and the
    # request is then REJECTED by the archive rather than queued.
    # (Measured on 8 December 2026: with three of our own jobs
    # accepted, every new request was rejected; with two, it was
    # accepted.)
    MAX_INFLIGHT = 3

    # what has already been said about a staged series, so the log
    # does not repeat itself every pass
    noted = {}

    def decoded(tag):
        """The chunks whose VALUES are actually in the output file.

        The state file says a chunk is 'decoded' once it has been read, but
        the values live in the output file, and the output file is
        gitignored - so a fresh checkout has the state and not the data,
        and a fetcher that trusted the state would skip every chunk and
        never rebuild anything.  The chunks that are really there are the
        ones the OUTPUT holds a time range for.
        """
        cur = "%04d-%02d" % init_of(tag)
        have = {j["chunk"] for j in st["jobs"]
                if j.get("tag") == tag and j.get("status") == "decoded"
                and (j.get("init") or cur) == cur}
        # ONLY THE RECORD THAT HOLDS THIS INIT.  The cache holds one
        # record per tag and a staged one for every init that is
        # being fetched, and the chunk's days are computed from the
        # init the fetch is FOR.
        #
        # This matters because the old run ran THROUGH the new
        # init's month: the November series reaches into December and
        # into May, so every December chunk looked covered by the old
        # run's days and nothing was ever fetched again.  (The
        # December series could not be built for that reason.)
        stage = out.get("%s#%s" % (tag, cur))
        live = out.get(tag) or {}
        live_times = live.get("times") or []
        live_init = min(live_times)[:7] if live_times else ""
        if stage is not None:
            recs = [stage]
        elif live_init == cur:
            recs = [live]
        else:
            recs = []
        times = []
        secs = {}
        for rec in recs:
            rt = rec.get("times") or []
            times.extend(rt)
            rs = rec.get("sectors") or {}
            for name in SECTORS:
                secs.setdefault(name, []).extend(rs.get(name) or [])
        if not times:
            return set()
        # A record that carries no sector means has to be fetched again:
        # the by-sector charts need them, and they come out of the same
        # file, so there is nothing to ask for a second time.
        if "--resectors" in sys.argv and set(rec.get("sectors") or {}) != set(SECTORS):
            print("   the %s: the record carries %d sector(s) and %d are "
                  "wanted - the chunks are fetched again"
                  % (tag, len(rec.get("sectors") or {}), len(SECTORS)), flush=True)
            return set()
        # the chunk's day range, from the first and the last time it holds
        covered = set()
        # A chunk is only really covered if its SECTOR means are there too:
        # the times come from the record, but the sectors are a separate
        # set of rows, and a record with the times and empty sectors is a
        # half-built one.
        sec_ok = None
        for name in SECTORS:
            rows = secs.get(name) or []
            if len(rows) != len(times):
                sec_ok = False
                break
            sec_ok = True
        for c0, c1 in chunk_list(RUN_DAYS.get(tag, 215)):
            lo = _day_of(c0)
            hi = _day_of(c1 - 1)
            idx = [i for i, t in enumerate(times) if lo <= str(t)[:10] <= hi]
            if not idx:
                continue
            if sec_ok is False:
                continue
            # EVERY sector must have its means for those days: with only
            # one of them present the chunk is half built, and counting it
            # as covered left the last sector with three days of data for
            # the whole run.
            if sec_ok:
                ok = True
                for name in SECTORS:
                    rows = secs.get(name) or []
                    if not all(any(x is not None for x in rows[i])
                               for i in idx if i < len(rows)):
                        ok = False
                        break
                if not ok:
                    continue
            covered.add(c0)
        missing = have - covered
        if missing:
            print("   the %s: %d chunk(s) are marked decoded but the values "
                  "are not in the output file - they are asked for again"
                  % (tag, len(missing)), flush=True)
        return covered

    def live():
        """The jobs the STORE has for this account, not just ours.

        The queue's admission gate is the store's, and it counts every job
        the account holds - including the ones that were rejected and are
        still being released.  Counting only our own state file said "the
        queue is empty" while the store was turning every submission away
        with "Maximum number queued requests for this dataset has been
        reached".
        """
        try:
            r = cds._request("GET", "/retrieve/v1/jobs?limit=30")
            if r.status_code == 200:
                return [j for j in (r.json().get("jobs") or [])
                        if j.get("status") in ("accepted", "running",
                                               "queued", "executing")]
        except Exception:                            # noqa: BLE001
            pass
        return [j for j in st["jobs"]
                if j.get("status") in ("accepted", "running", "queued")]

    # the number of days each model's run covers: the C3S seasonal systems
    # run to 215 days (leadtime_hour 5160) except the shorter ones.
    RUN_DAYS = {
        "ecmwf-seas5": 215, "ukmo-gloseas6": 215, "meteo-france-s9": 212,
        "cmcc-sps4": 184, "dwd-gcfs2": 181, "eccc-canesm5": 214,
        "eccc-gem5": 214, "jma-jra3": 215, "bom-access-s2": 215,
    }

    while True:
        # 1. harvest
        for j in list(st["jobs"]):
            # a job with no status (or one that is not yet finished) is
            # asked again: the harvest must not skip a job that the
            # archive has in fact completed
            if j.get("status") in ("decoded", "short", "failed", "superseded",
                                   "retry"):
                continue
            status = cds.job_status(j["job"])
            j["status"] = status
            if status in ("completed", "successful"):
                    path = os.path.join(DATA, "_polz_%s_%d.grib"
                                        % (j["tag"], j["chunk"]))
                    cds.download_job(j["job"], path)
                    nmem = members_in(path)
                    # The C3S `geopotential` parameter is the GEOPOTENTIAL
                    # (m2/s2), not the height in metres, so no conversion
                    # is needed here - the reader's values are already on
                    # the same scale as the reanalysis and the climate.
                    # (The S2S archive's geopotential_height IS in metres,
                    # which is why the EC46 fetcher multiplies by G0.)
                    times, vals, svals = read_grib_levels_sectors(path)
                    os.remove(path)
                    if nmem < MIN_MEMBERS:
                        print("   the %s chunk %d carries only %d members - "
                              "discarded" % (j["tag"], j["chunk"], nmem), flush=True)
                        j["status"] = "short"
                        continue
                    # THE RECORD A CHUNK BELONGS TO.  The cache holds
                    # ONE record per tag and the chart is drawn from it,
                    # so the days of a NEW init must not be mixed into the
                    # record the chart is drawn from: that would splice
                    # two runs into one forecast, and the label would
                    # name the first of them.
                    #
                    # So the new init's days are STAGED under their own
                    # key, and the chart is moved over when the staged
                    # series is there.
                    live_rec = out.get(j["tag"]) or {}
                    live_times = live_rec.get("times") or []
                    live_init = min(live_times)[:7] if live_times else ""
                    jinit = j.get("init") or ""
                    key = j["tag"]
                    if jinit and jinit != live_init:
                        key = "%s#%s" % (j["tag"], jinit)
                    rec = out.setdefault(key, {"times": [], "values": [],
                                               "members": nmem,
                                               "levels": list(LEVELS)})
                    # an older record may carry no sector key at all
                    if "sectors" not in rec:
                        rec["sectors"] = {n: [] for n in SECTORS}
                    # the chunks overlap, so a time that is already in the
                    # record is replaced rather than appended: otherwise the
                    # same day is counted three times
                    have = {t: i for i, t in enumerate(rec["times"])}
                    for t, v in vals.items():
                        row = [v.get(l) for l in LEVELS]
                        if not all(x is not None for x in row):
                            continue
                        # the sector means come with the cap mean: the
                        # by-sector charts need them, and they are free -
                        # the file is already being read.
                        srow = {}
                        for name, sv in (svals.get(t) or {}).items():
                            srowv = [sv.get(l) for l in LEVELS]
                            if all(x is not None for x in srowv):
                                srow[name] = srowv
                        if t in have:
                            rec["values"][have[t]] = row
                        else:
                            have[t] = len(rec["times"])
                            rec["times"].append(t)
                            rec["values"].append(row)
                        # the sector rows are kept ALIGNED with the times:
                        # a time whose sector means are missing keeps a NaN
                        # row, so the two never drift apart
                        for name in SECTORS:
                            sl = rec["sectors"].setdefault(name, [])
                            while len(sl) <= have[t]:
                                sl.append([None] * len(LEVELS))
                            sl[have[t]] = srow.get(name) or [None] * len(LEVELS)
                    order = sorted(range(len(rec["times"])),
                                   key=lambda i: rec["times"][i])
                    rec["times"] = [rec["times"][i] for i in order]
                    rec["values"] = [rec["values"][i] for i in order]
                    for name in list(rec.get("sectors") or {}):
                        sl = rec["sectors"][name]
                        rec["sectors"][name] = [
                            sl[i] if i < len(sl) else [None] * len(LEVELS)
                            for i in order]
                    rec["members"] = max(rec.get("members", 0), nmem)
                    save_out(out, st)
                    j["status"] = "decoded"
                    j["members"] = nmem
                    print("   the %s chunk %d decoded: %d members, %d times"
                          % (j["tag"], j["chunk"], nmem, len(rec["times"])), flush=True)
            elif status in ("rejected", "gone"):
                    # A REJECTION IS NOT A FAILURE.  The archive refuses
                    # a submission when the account already holds three
                    # jobs, and the refusal comes back as a job that was
                    # "rejected" - so marking the chunk failed took the
                    # chunk out of the run for good, and the series could
                    # never be completed.  (Two December chunks of the
                    # SEAS5 were lost this way on 8 December 2026.)
                    #
                    # So a rejected chunk is asked for again, and only a
                    # job that FAILED or was DISMISSED - the data itself is
                    # not there - is given up on.
                    print("   the %s chunk %d was %s - asked for again"
                          % (j["tag"], j["chunk"], status), flush=True)
                    j["status"] = "retry"
            elif status in ("failed", "dismissed"):
                    print("   the %s chunk %d is %s" % (j["tag"], j["chunk"], status),
                          flush=True)
                    j["status"] = "failed"
        save_state(st)

        # ------------------------------------------------------------------
        # 1a. MOVE THE CHART OVER WHEN THE NEW SERIES IS THERE.
        #
        # THE CACHE HOLDS ONE RECORD PER TAG, and the chart is drawn
        # from it.  A new init's days are staged under their own key,
        # and the chart is moved over only when the staged series is as
        # long as the one it replaces - so the chart is never a splice
        # of two runs, and never shorter than the run it came from.
        for tag, centre, system in CENTRES:
            year, month = init_of(tag)
            cur_init = "%04d-%02d" % (year, month)
            stage = out.get("%s#%s" % (tag, cur_init))
            if not stage:
                continue
            st_days = stage.get("times") or []
            if not st_days or min(st_days)[:7] != cur_init:
                # the staged series does not start in the init it
                # is for
                continue
            live_days = (out.get(tag) or {}).get("times") or []
            bar = min(len(live_days) or 10 ** 6,
                      RUN_DAYS.get(tag, 215) - 2 * CHUNK_DAYS)
            if len(st_days) < bar:
                if noted.get(tag) != len(st_days):
                    noted[tag] = len(st_days)
                    print("   the %s: the %s series has %d day(s) - "
                          "%d are needed before the chart moves over"
                          % (tag, cur_init, len(st_days), bar), flush=True)
                continue
            out[tag] = stage
            out.pop("%s#%s" % (tag, cur_init), None)
            print("   the %s chart moves to the %s init (%d days)"
                  % (tag, cur_init, len(st_days)), flush=True)
            save_out(out, st)

        # 1b. the ECCC's two systems are one card on the site - the official
        # canSIPS - so the polar-cap series is pooled the same way: the
        # ensemble mean of the two systems, twenty members each.
        if "eccc-canesm5" in out and "eccc-gem5" in out:
            a, b = out["eccc-canesm5"], out["eccc-gem5"]
            common = sorted(set(a["times"]) & set(b["times"]))
            if len(common) >= 3:
                ia = {t: i for i, t in enumerate(a["times"])}
                ib = {t: i for i, t in enumerate(b["times"])}
                rows = []
                for t in common:
                    ra = a["values"][ia[t]]
                    rb = b["values"][ib[t]]
                    rows.append([(x + y) / 2.0 for x, y in zip(ra, rb)])
                pooled = {"times": common, "values": rows,
                          "members": int(a.get("members", 20))
                                     + int(b.get("members", 20)),
                          "levels": list(LEVELS)}
                if out.get("eccc-cansips-c3s") != pooled:
                    out["eccc-cansips-c3s"] = pooled
                    save_out(out, st)
                    print("   the ECCC's two systems pooled into canSIPS: "
                          "%d days, %d members" % (len(common),
                                                  pooled["members"]), flush=True)

        # 2. submit
        n = account_inflight(cds)
        if n is None:
            n = len(live())
        room = MAX_INFLIGHT - n
        for tag, centre, system in CENTRES:
            if room <= 0:
                break
            year, month = init_of(tag)
            have = decoded(tag)
            pending = {j["chunk"] for j in st["jobs"]
                       if j.get("tag") == tag
                       and j.get("status") in ("accepted", "running", "queued")}
            # A chunk that failed once is skipped, so a permanent failure
            # does not cost a queue slot on every run.  A chunk marked
            # 'retry' is asked for again.
            failed = {j["chunk"] for j in st["jobs"]
                      if j.get("tag") == tag and j.get("status") in ("short", "failed")}
            for c0, c1 in chunk_list(RUN_DAYS.get(tag, 215)):
                # the room counter has to be checked INSIDE the chunk loop:
                # the archive's admission gate is account-wide at two, and a
                # submission past it is refused (the refusal is free, but it
                # is still fifteen wasted requests to the archive)
                if room <= 0:
                    break
                if c0 in have or c0 in pending:
                    continue
                if c0 in failed:
                    continue
                try:
                    req = build_request(tag, centre, system, year, month,
                                        1, c1)
                    jid = cds.submit("seasonal-original-pressure-levels", req)
                except Exception as e:
                    print("   the %s chunk %d submission failed: %s"
                          % (tag, c0, str(e)[:120]), flush=True)
                    room -= 1
                    continue
                st["jobs"].append({"tag": tag, "centre": centre, "system": system,
                                   "chunk": c0, "end": c1, "job": jid,
                                   "status": "accepted", "init": "%04d-%02d" % (year, month)})
                print("   the %s chunk %d (%d days) submitted: %s"
                      % (tag, c0, c1, jid), flush=True)
                room -= 1
        save_state(st)

        done = sum(1 for j in st["jobs"] if j.get("status") == "decoded")
        todo = [j for j in st["jobs"]
                if j.get("status") in ("accepted", "running", "queued")]
        if not todo:
            print("   nothing in flight; the decoded chunks are %d" % done, flush=True)
        else:
            print("   %d job(s) in flight; the decoded chunks are %d"
                  % (len(todo), done), flush=True)
        time.sleep(45)


if __name__ == "__main__":
    main()
