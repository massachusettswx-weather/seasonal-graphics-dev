#!/usr/bin/env python3
"""How an archived polar run is FILED: the key it is filed under, and the
label the picker shows for it.

THE EPS PUBLISHES TWICE A DAY - the 00Z suite in the morning window and
the 12Z suite in the evening one - so for that model the DATE alone is not
a run: the two suites of one day are two different runs, and the reader
should be able to go back to either of them.  The owner's word (29
November 2026): "We do not see recent 00z EPS as part of this" - the 00Z
runs were filed under the same key as the 12Z run of the same day, the
newer one always won, and so every 00Z run was gone from the archive
within a few hours of being published.

So a run's key is its date, plus its cycle for the models that publish
more than one cycle a day: "2026-11-28_12Z".  The folder in the archive is
that key, and the picker shows the label: "28 November 2026 12Z".

The other models run once a day, so their key is the date alone and
nothing about their archive changes.
"""

# The models that publish more than one cycle a day.  For these the cycle
# is part of the key.
CYCLE_KEYED = ("eps",)

MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")


def cycles(entry):
    """The cycles of a registry entry, as a list of strings."""
    c = (entry or {}).get("cycle") or []
    if isinstance(c, str):
        c = [c]
    return [str(x) for x in c if x]


def entry_key(entry):
    """The key an archived run is filed under."""
    entry = entry or {}
    init = str(entry.get("init") or "")
    if not init:
        return ""
    if entry.get("id") in CYCLE_KEYED:
        cy = cycles(entry)
        if cy:
            return init + "_" + "+".join(cy)
    return init


def date_label(init):
    """'2026-11-23' -> '23 November 2026';  '2026-11' -> 'November 2026'."""
    if not init or len(init) < 7:
        return init or ""
    try:
        m = int(init[5:7])
    except ValueError:
        return init
    if len(init) >= 10:
        try:
            return "%d %s %s" % (int(init[8:10]), MONTHS[m - 1], init[:4])
        except ValueError:
            return init
    return "%s %s" % (MONTHS[m - 1], init[:4])


def entry_label(entry):
    """The text the picker shows: '28 November 2026 12Z'."""
    entry = entry or {}
    base = date_label(str(entry.get("init") or ""))
    if entry.get("id") in CYCLE_KEYED:
        cy = cycles(entry)
        if cy:
            return (base + " " + "+".join(cy)).strip()
    return base
