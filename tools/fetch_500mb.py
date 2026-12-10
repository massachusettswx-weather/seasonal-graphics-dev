#!/usr/bin/env python3
"""THE 500 mb CLUSTERS: the puller for the C3S centres.

WHAT THIS IS

The 500 mb height of every member of every C3S seasonal system, so the
members can be split into scenarios.  Two fields per centre:

    z500_monthly.grib    the members' own monthly mean 500 mb height
    z500_hindcast.grib   that model's own hindcast climate for the same
                         lead months

THE CLIMATOLOGY IS THE MODEL'S OWN

The hindcast climate of the SAME dataset and the SAME system, so the
anomaly is against the model's own climate - the rule this project
follows everywhere: the climatology comes from the same product it
normalises.

THE QUEUE HAS ONE SUBMITTER

The archive gives the account only a couple of slots, so this script asks
for ONE request at a time, and it takes the job id down with the file:
a result that has been paid for can be downloaded again after a sandbox
rebuild without a queue slot.

    python3 tools/fetch_500mb.py --only ukmo-gloseas6
    python3 tools/fetch_500mb.py --leads 3
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

DATA = os.path.join(ROOT, "data")
MDIR = os.path.join(DATA, "models")
GC = "grib"
DATASET = "seasonal-monthly-pressure-levels"

# tag, display name, centre, system, lead months - the same table the
# monthly fetch uses, so the two never disagree about which centre is
# which.
from fetch_models import SYSTEMS, retrieve  # noqa: E402

BY_TAG = {t: (n, c, s, l) for t, n, c, s, l in SYSTEMS}


def say(msg):
    print("   %s" % msg, flush=True)


def state_path(tag):
    return os.path.join(MDIR, tag, "z500_state.json")


def read_state(tag):
    p = state_path(tag)
    if not os.path.exists(p):
        return {}
    try:
        return json.load(open(p))
    except Exception:
        return {}


def current_init(tag):
    """The init the centre is on, as the rest of the pipeline has it."""
    p = os.path.join(DATA, "models_fetched.json")
    if not os.path.exists(p):
        return None
    try:
        rec = json.load(open(p)).get(tag) or {}
    except Exception:
        return None
    init = rec.get("init")
    if not init or len(str(init)) < 6:
        return None
    init = str(init)
    # the init is written as YYYY-MM by the monthly fetch, but some of the
    # records carry the whole date - both are read here, because a request
    # with the month "-1" is refused by the archive
    if len(init) > 6 and init[4] == "-":
        return "%s-%s" % (init[:4], init[5:7])
    return "%s-%s" % (init[:4], init[4:6])


def fetch_centre(tag, leads):
    if tag not in BY_TAG:
        say("%s is not a C3S centre we fetch" % tag)
        return False
    name, centre, system, sys_leads = BY_TAG[tag]
    init = current_init(tag)
    if not init:
        say("%s: no init on the disk yet" % tag)
        return False
    y, m = init.split("-")
    d = os.path.join(MDIR, tag)
    os.makedirs(d, exist_ok=True)
    want = min(leads, sys_leads)
    st = read_state(tag)
    fg = os.path.join(d, "z500_monthly.grib")
    cg = os.path.join(d, "z500_hindcast.grib")
    if (st.get("init") == init and st.get("leads") == want
            and os.path.exists(fg) and os.path.exists(cg)
            and os.path.getsize(fg) > 10000
            and os.path.getsize(cg) > 10000):
        say("%s: the 500 mb fields for %s are already there" % (tag, init))
        return True
    req = {"originating_centre": centre, "system": system,
           "variable": "geopotential", "pressure_level": "500",
           "product_type": "monthly_mean", "year": y, "month": m,
           "leadtime_month": [str(k) for k in range(1, want + 1)],
           "data_format": GC}
    say("%s (%s): the members' 500 mb height, %s, lead months 1-%d"
        % (tag, name, init, want))
    if not retrieve(DATASET, req, fg, tries=3):
        say("   FAILED")
        return False
    req["product_type"] = "hindcast_climate_mean"
    say("%s: the model's own hindcast climate" % tag)
    if not retrieve(DATASET, req, cg, tries=3):
        say("   FAILED")
        return False
    json.dump({"init": init, "leads": want, "centre": centre,
               "system": system, "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                          time.gmtime())},
              open(state_path(tag), "w"), indent=1)
    say("   OK")
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", default="", help="the tags to fetch, comma separated")
    ap.add_argument("--leads", type=int, default=3,
                    help="how many lead months of 500 mb to pull")
    args = ap.parse_args()
    tags = [t.strip() for t in args.only.split(",") if t.strip()]
    if not tags:
        tags = [t for t in BY_TAG if t != "ecmwf-seas5"]
    ok = 0
    for tag in tags:
        if fetch_centre(tag, args.leads):
            ok += 1
        time.sleep(3)
    say("%d of %d centres have their 500 mb fields" % (ok, len(tags)))


if __name__ == "__main__":
    main()
