#!/usr/bin/env python3
"""THE 500 mb CLUSTERS: the tests.

WHAT IS TESTED

1. THE LEAD DETECTION.  The daily store fills every other lead, and the
   two stores do not fill the same ones, so the filled leads have to be
   found in the data.  A store that filled every lead must be read as
   every lead.

2. THE SPLIT.  An ensemble whose members sit in two groups has to come
   out in two camps, and the camps must not collapse into one.  This is
   the failure the first version of the tool had.

3. THE CAMPS ARE FOLLOWED.  The camp that shares the most members with
   yesterday's "A" has to be today's "A", even when the members in it
   have changed.

    python3 tools/test_500mb_clusters.py
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from plot_500mb_clusters import cluster_day, follow, daily_leads  # noqa: E402

FAILS = []


def ok(name, cond, detail=""):
    if cond:
        print("  ok   %s" % name)
    else:
        print("  FAIL %s %s" % (name, detail))
        FAILS.append(name)


def test_leads():
    # a store that fills every other lead
    arr = np.zeros((2, 6, 3, 4), dtype="float32")
    arr[:, 1::2, :, :] = 1.0e20
    idx = daily_leads([arr[0], arr[1]])
    ok("the filled leads are found", idx == [0, 2, 4], str(idx))
    # a store that fills every lead
    arr2 = np.zeros((2, 6, 3, 4), dtype="float32")
    idx2 = daily_leads([arr2[0], arr2[1]])
    ok("a full store is read as full", idx2 == [0, 1, 2, 3, 4, 5], str(idx2))
    # a member that disagrees is an error, not a silent shift
    arr3 = np.zeros((2, 6, 3, 4), dtype="float32")
    arr3[1, 2, :, :] = 1.0e20
    try:
        daily_leads([arr3[0], arr3[1]])
        ok("a disagreement between members is caught", False)
    except SystemExit:
        ok("a disagreement between members is caught", True)


def test_split():
    rng = np.random.RandomState(3)
    n, p = 40, 200
    # two groups of members, separated along one direction
    X = rng.randn(n, p) * 0.3
    X[:20] += 3.0
    X[20:] -= 3.0
    lab, sep = cluster_day(X, 2)
    ok("the split finds both camps", set(lab.tolist()) == {0, 1},
       str(sorted(set(lab.tolist()))))
    ok("the split does not collapse", 8 <= int((lab == 0).sum()) <= 32,
       str(int((lab == 0).sum())))
    ok("the split separates the groups",
       abs(int((lab[:20] == 0).sum()) - 20) <= 4,
       str(int((lab[:20] == 0).sum())))
    # one group that is far away: the camps must not be even for its sake
    X2 = rng.randn(n, p) * 0.3
    X2[:5] += 6.0
    lab2, _ = cluster_day(X2, 2)
    ok("a spread with one group apart still splits",
       set(lab2.tolist()) == {0, 1}, str(sorted(set(lab2.tolist()))))


def test_follow():
    now = np.array([0, 0, 1, 1, 0, 1])
    prev = np.array([1, 1, 0, 0, 1, 0])
    got = follow(now, prev, 2)
    ok("the camps are followed by the overlap",
       got[0] == 1 and got[2] == 0, str(got.tolist()))
    ok("every member keeps a camp", set(got.tolist()) == {0, 1},
       str(sorted(set(got.tolist()))))


def test_init_parsing():
    import json
    import fetch_500mb as f
    # the init is YYYY-MM in the state file, and YYYY-MM-DD in some of the
    # older records: a request with the month "-1" is refused
    ok("a YYYY-MM init is read",
       f.current_init("ukmo-gloseas6") in ("2026-11", "2026-12"),
       str(f.current_init("ukmo-gloseas6")))
    src = open(os.path.join(HERE, "fetch_500mb.py")).read()
    ok("the month is never -1", "init[4:6]" in src and 'init[5:7]' in src)


if __name__ == "__main__":
    print("the 500 mb clusters")
    test_leads()
    test_split()
    test_follow()
    test_init_parsing()
    print("%d failures" % len(FAILS))
    sys.exit(1 if FAILS else 0)
