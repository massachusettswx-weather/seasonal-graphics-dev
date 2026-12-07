#!/usr/bin/env python3
"""The inits as they were BEFORE the fetch - the only record of the move.

THE WATCHER HAS TO KNOW WHICH CENTRES MOVED.  A centre whose monthly
fields are on the new init while its daily series is still on the old
one is two months in one chart, so the daily series of every centre that
moved has to be pulled again.

THE OBVIOUS TEST FAILS.  "The recorded init against the newest one" is
empty the moment the fetch succeeds, because the fetch is what records
it - so the watcher used to pull the daily series of NO centre at all,
and the centre that moved kept its old daily series while its monthly
fields were new.  The record of what the inits were BEFORE the fetch is
the snapshot, and this script takes it.

    python3 tools/seasonal_snapshot.py --take
    python3 tools/seasonal_snapshot.py --settle-done

--take writes the current inits down - the watcher does it before the
fetch, so the comparison afterwards says what moved.

--settle-done moves on the centres whose daily series is now IN STEP
with their monthly data.  A centre whose pull failed keeps its old
snapshot value, so the next run tries it again instead of thinking it
was done.  A centre with no daily series at all is not settled either:
the daily series of the 10 hPa centres is a working-tree file and is
not in git, so it is missing after every rebuild, and "missing" is not
"finished".
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import init_info                                          # noqa: E402
import seasonal_init_plan as plan                         # noqa: E402

FILE = os.path.join(ROOT, "data", "init_snapshot.json")


def load():
    try:
        with open(FILE) as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(d):
    with open(FILE, "w") as fh:
        json.dump(d, fh, indent=1, sort_keys=True)
        fh.write("\n")


def unsettled(snap, st):
    """The centres whose snapshot is not the init they are on now."""
    out = []
    for tag in sorted(set(snap) | set(st)):
        was = snap.get(tag)
        now = st.get(tag, {}).get("init")
        if was and now and was != now:
            out.append(tag)
    return out


def in_step():
    """The centres whose daily series is on the same init as their
    monthly data - the ones that are finished."""
    out = []
    for tag in init_info.CENTRES:
        mon = plan.on_disk_init(tag)
        day = plan.daily_init(tag)
        if mon and day and mon == day:
            out.append(tag)
    return out


def main():
    st = init_info.state()
    snap = load()

    if "--settle-done" in sys.argv:
        done = set(in_step())
        for tag in list(snap):
            if tag not in done:
                continue
            cur = st.get(tag, {}).get("init")
            if cur:
                snap[tag] = cur
        save(snap)
        left = unsettled(snap, st)
        print("   in step: %s" % (", ".join(sorted(done)) or "none"))
        print("   still waiting: %s" % (", ".join(left) or "none"))
        return 0

    # --take: the inits as they are now, before the fetch
    snap = dict((t, v.get("init")) for t, v in st.items() if v.get("init"))
    save(snap)
    print("   the inits before the fetch: %s"
          % ", ".join("%s=%s" % (t, i) for t, i in sorted(snap.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
