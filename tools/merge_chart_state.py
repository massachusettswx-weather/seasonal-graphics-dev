#!/usr/bin/env python3
"""Merge two chart states, per product, and keep each one's own entry.

WHY.  The chart state says which run each published section was drawn
from.  The general build draws the SEAS5's section and records it; the
narrow publishers - the EC46's, the EPS's and the GEFSv12's - draw
their own sections and record their own runs, and they publish to the
operational site as well.  So when a repair takes the remote's files,
the chart state has to be merged the way the registry is: the narrow
products' entries from the remote (their own publishers wrote them), the
rest from the tree (this run drew them).

WITHOUT IT, a repair commits the tree's older chart state, and the site
publishes a card whose init and a section whose run are a day apart -
which is the fault the init audit and the polar-section checks are
there to catch.

    python3 tools/merge_chart_state.py <mine.json> <theirs.json> <out.json>
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import init_info                                          # noqa: E402


def merge(mine, theirs):
    """-> the merged state, and what was taken from where."""
    out = {}
    taken = {"mine": [], "theirs": []}
    for tag, rec in (theirs or {}).items():
        if tag in init_info.NARROW_POLAR:
            out[tag] = rec
            taken["theirs"].append(tag)
        elif tag in (mine or {}):
            out[tag] = mine[tag]
            taken["mine"].append(tag)
        else:
            out[tag] = rec
            taken["theirs"].append(tag)
    for tag, rec in (mine or {}).items():
        if tag not in out:
            out[tag] = rec
            taken["mine"].append(tag)
    return out, taken


def main():
    if len(sys.argv) != 4:
        print(__doc__.strip())
        return 2
    mine_p, theirs_p, out_p = sys.argv[1:4]
    mine = json.load(open(mine_p)) if os.path.exists(mine_p) else {}
    theirs = json.load(open(theirs_p)) if os.path.exists(theirs_p) else {}
    state, taken = merge(mine, theirs)
    with open(out_p, "w") as f:
        json.dump(state, f, indent=1)
    print("   the chart state: %s from this run, %s from the remote"
          % (", ".join(taken["mine"]) or "nothing",
             ", ".join(taken["theirs"]) or "nothing"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
