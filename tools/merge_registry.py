"""Merge two site registries, per model, and keep the newer init.

WHY.  When the remote has moved under a publish, the retry takes the
remote's registry whole, so that the OTHER run's entry survives.  The
whole registry, though: the model THIS run changed goes back to what it
was, and the site publishes a card whose data is newer than its own
init.  It happened on 1 December 2026: the ECCC card was drawn from
ECCC's own 2026-12 product, and the retry put it back to the archive's
2026-11 release - the card's panels and its init on the same site
saying different months.

THE RULE: for each model, the entry whose init is the NEWER one wins.
The tree's entry is the tree's own data; the remote's is the remote's.
So a model the other job advanced keeps the other job's entry, and the
model this run advanced keeps this run's entry.

    python3 tools/merge_registry.py <mine.json> <theirs.json> <out.json>

The init is compared as a DATE: "2026-12" and "2026-11-30" are both
understood, and a date beats a month of the same month (the EC46's runs
carry a day).
"""
import json
import os
import sys


def init_key(init):
    """The init as something that can be compared: (year, month, day).

    A month is "2026-12" -> (2026, 12, 0) and a day is "2026-11-30" ->
    (2026, 11, 30).  So a day beats the month before it and loses to
    the month after it.
    """
    parts = str(init or "").split("-")
    try:
        y = int(parts[0])
        m = int(parts[1])
        d = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    except (IndexError, ValueError):
        return (0, 0, 0)
    if not 1 <= m <= 12:
        return (0, 0, 0)
    return (y, m, d)


def merge(mine, theirs):
    """-> the merged model list, and what was taken from where."""
    mm = {m.get("id"): m for m in mine.get("models", [])}
    tm = {m.get("id"): m for m in theirs.get("models", [])}
    out = []
    taken = {"mine": [], "theirs": []}
    for tag, entry in mm.items():
        other = tm.get(tag)
        if other is None:
            out.append(entry)
            taken["mine"].append(tag)
            continue
        if init_key(entry.get("init")) > init_key(other.get("init")):
            out.append(entry)
            taken["mine"].append(tag)
        else:
            out.append(other)
            taken["theirs"].append(tag)
    # the models only the remote has
    for tag, entry in tm.items():
        if tag not in mm:
            out.append(entry)
            taken["theirs"].append(tag)
    # the order the remote had, so the site's cards do not shuffle
    order = {m.get("id"): i for i, m in enumerate(theirs.get("models", []))}
    out.sort(key=lambda m: order.get(m.get("id"), 1000))
    return out, taken


def main():
    if len(sys.argv) != 4:
        print(__doc__.strip())
        return 2
    mine_p, theirs_p, out_p = sys.argv[1:4]
    mine = json.load(open(mine_p))
    theirs = json.load(open(theirs_p))
    models, taken = merge(mine, theirs)
    theirs["models"] = models
    json.dump(theirs, open(out_p, "w"), indent=1)
    print("   the registry: %s from this run, %s from the remote"
          % (", ".join(taken["mine"]) or "nothing",
             ", ".join(taken["theirs"]) or "nothing"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
