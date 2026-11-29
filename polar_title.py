"""The polar cap charts' title block: what a chart says about itself.

THE OWNER'S WORD (28 November 2026): "we should honestly just simplify
the titles of all polar cap height products so it only reads analysis
time, model, what the product is, etc."

SO THE TITLE READS:

    2026-11-27 00Z · ECMWF EC46 · Polar Cap (60-90°N) Normalized
    Geopotential Height Anomaly

and the descriptor under it keeps ONLY what the chart does not already say:

    2026-11-28 to 2027-01-11 · 101 members · CORe 1991-2020 climatology

WHAT WENT OUT, AND WHY:

  * the reanalysis is not counted any more ("14 days of CORe
    reanalysis"): the panel above the chart already says "CORe
    reanalysis to 25 Nov", which is the better fact - the last day, not
    a count;
  * the forecast is not described again ("the ECMWF EC46 sub-seasonal
    forecast from ..."): the model is in the title and the panel says
    "ECMWF EC46 sub-seasonal forecast from 28 Nov";
  * the run is not repeated at the end of the descriptor: it is the
    first thing in the title now, where a reader looks first;
  * the level count and the frequency are gone: the y axis labels the
    levels and the daily run says itself.

WHAT STAYS: the forecast window, the member count, the pooled cycles
(the ECMWF's EPS is two cycles at a time), the climate the anomaly is
measured against, and - for a model that is re-based - the note that
says the forecast is against the model's own climate.

THE ARCHIVED RUNS CARRY THE SAME TITLE.  They cannot be redrawn (the
series of an old run is not in the repository for every product), so
their title band is replaced instead: the same band, blanked, with the
new title drawn in it by the same renderer.  The data - every pixel of
the panel - is untouched, so an archived chart is still exactly what the
reader saw that day, with the title it carries today.

This module is the ONE place the wording lives, so that a chart drawn
today and an archived chart re-titled today say the same thing.
"""

import re

# the analysis time, the model, and the product - in that order
CAP_PRODUCT = "Polar Cap (60-90°N) Normalized Geopotential Height Anomaly"
SECTOR_PRODUCT = "Polar Cap (60-90°N) by Sector"


def norm_run(run):
    """'2026-11-27 00Z' or '20261127 00Z' -> '2026-11-27 00Z'.

    THE TWO PRODUCTS SPELL THE RUN DIFFERENTLY: the ECMWF's own runs are
    '2026-11-27 00Z' and the NOAA's are '20261127 00Z'.  The title reads
    the same way for every product, so the run is put into one shape.
    """
    s = str(run or "").strip()
    if not s:
        return ""
    m = re.match(r"^(\d{4})-?(\d{2})-?(\d{2})[ T]?(\d{1,2})?Z?$", s)
    if not m:
        return s
    y, mo, d, h = m.groups()
    return "%s-%s-%s %sZ" % (y, mo, d, (h or "00").rjust(2, "0"))


def _head(run, label):
    return " · ".join(b for b in (norm_run(run), str(label or "").strip()) if b)


def cap_title(run, label):
    """-> '2026-11-27 00Z · ECMWF EC46 · Polar Cap (60-90°N) ...'."""
    h = _head(run, label)
    return (h + " · " + CAP_PRODUCT) if h else CAP_PRODUCT


def sectors_title(run, label):
    """-> '2026-11-27 00Z · ECMWF EC46 · Polar Cap (60-90°N) by Sector'."""
    h = _head(run, label)
    return (h + " · " + SECTOR_PRODUCT) if h else SECTOR_PRODUCT


def parts(first, last, members, cycles=None, clim="", rebase=""):
    """The descriptor's parts, as (text, optional) pairs.

    The optional ones are dropped from the right if the line is too long
    for the figure - the climate gives way before the window and the
    member count do, because those two are what the reader needs.
    """
    out = []
    if first and last:
        out.append(("%s to %s" % (first, last), False))
    if members:
        out.append(("%s members" % members, False))
    if cycles and len(cycles) > 1:
        out.append(("%s cycles pooled" % " and ".join(cycles), False))
    if clim:
        out.append((clim, True))
    if rebase:
        out.append((str(rebase).strip(" ·"), False))
    return out


def fit_title(title, limit=1995.0, fs=15.5, fig_w=13.5, x0=0.052):
    """The title has to fit the figure - and if it does not, it is SAID.

    THE TITLE HAS NO FALLBACK: the run, the model and the product are all
    in it, and none of them can be given up.  So a title that is too long
    is reported, the way the descriptor's is, rather than running off the
    edge of the figure unnoticed.  (The NOAA's title was two lines wide
    with the qualifier on the model's name; the model's own name -
    "NOAA GEFSv12" - is what the card and the rest of the site call it,
    and the title fits with that.)
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(fig_w, 7.0), dpi=100)
    t = fig.text(x0, 0.968, title, fontsize=fs, ha="left", va="top")
    fig.canvas.draw()
    bb = t.get_window_extent(fig.canvas.get_renderer())
    plt.close(fig)
    end = x0 * fig_w * 150 + bb.width * 1.5
    if end > limit:
        print("   THE TITLE IS TOO LONG FOR THE FIGURE (%d px): %s"
              % (end, title))
    return title
