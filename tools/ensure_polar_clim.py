#!/usr/bin/env python3
"""The SEAS5's own climate for the init the polar section is drawn from.

THE POLAR SECTION IS MEASURED AGAINST THE SEAS5's OWN hindcast
climate - the difference between the model and its own climate, added
back to the observed one.  That climate belongs to an INIT:

  * the monthly product for the init itself - lead months 1-6;
  * the init before it - the anchor for the first days of the chart;
  * the model's own past runs of the same calendar month - lead
    months 7-8, which the monthly product does not publish.

The set is kept BY INIT (data/polar_model_clim_<init>.json and
data/polar_model_clim7_<init>.json), so a new init needs its own set,
and another init's set must not be used for it: the far end of one
init covers the months of another.

THIS SCRIPT SAYS WHAT IS MISSING AND FETCHES IT.  The monthly pull is
one small request and is made in the foreground, so the climate is on
the disk before the section is drawn.  The far end is ten pulls of the
slow daily product, so it is started in the BACKGROUND: it resumes
from its own state file, and it does not hold the watcher up.

    python3 tools/ensure_polar_clim.py           # fetch what is missing
    python3 tools/ensure_polar_clim.py --check   # only say what is missing
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
DATA = os.path.join(ROOT, "data")
CACHE = os.path.join(DATA, "polar_model_z.json")
LOG = os.path.join(DATA, "polar_clim.log")
PIDFILE = os.path.join(DATA, "polar_clim7.pid")


def say(msg):
    print("   %s" % msg, flush=True)


def chart_init():
    """The init the polar section is drawn from, "202611", or None.

    It is the first day of the series the chart is drawn from - the
    same thing the plotter works it out from.
    """
    try:
        d = json.load(open(CACHE))
    except Exception:
        return None
    rec = d.get("ecmwf-seas5") or {}
    times = rec.get("times") or []
    if not times:
        return None
    first = min(times)
    y, m = int(first[:4]), int(first[5:7])
    return "%04d%02d" % (y, m)


def far_end_running():
    """Is the far end already being pulled?

    There is ONE submitter for the archive, so a second pull of the far
    end would fight the first one for the queue.  The pid of the one
    that is running is written down, and it is read here.
    """
    try:
        pid = int(open(PIDFILE).read().strip())
    except Exception:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="say what is missing and change nothing")
    a = ap.parse_args()

    ym = chart_init()
    if not ym:
        say("the SEAS5 polar series is not on the disk - nothing to do")
        return 0
    main_clim = os.path.join(DATA, "polar_model_clim_%s.json" % ym)
    far = os.path.join(DATA, "polar_model_clim7_%s.json" % ym)
    say("the polar section is the %s init" % ym)

    if os.path.exists(main_clim):
        say("the model's own climate for it is on the disk")
    elif a.check:
        say("the model's own climate for it is MISSING: %s"
            % os.path.basename(main_clim))
    else:
        say("the model's own climate for it is missing - fetching it")
        r = subprocess.run([sys.executable, "-u",
                            "fetch_polar_model_clim.py",
                            "--init", "%s-%s" % (ym[:4], ym[4:6])],
                           cwd=ROOT)
        if r.returncode != 0:
            say("the pull did not finish (rc=%d) - the section is drawn "
                "without the model's own climate" % r.returncode)
            return 1

    if os.path.exists(far):
        say("its far end (lead months 7-8) is on the disk")
    elif far_end_running():
        say("its far end (lead months 7-8) is being pulled already")
    elif a.check:
        say("its far end (lead months 7-8) is MISSING: %s"
            % os.path.basename(far))
    else:
        # THE FAR END IS SLOW - ten pulls of the daily product - so it
        # is started in the background and resumed from its own state
        # file.  It does not hold the watcher up.
        say("its far end is missing - starting it in the background")
        log = open(LOG, "a")
        p = subprocess.Popen([sys.executable, "-u",
                          "fetch_polar_model_clim7.py",
                          "--init", "%s-%s" % (ym[:4], ym[4:6])],
                         cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                         start_new_session=True)
        with open(PIDFILE, "w") as f:
            f.write(str(p.pid))
    return 0


if __name__ == "__main__":
    sys.exit(main())
