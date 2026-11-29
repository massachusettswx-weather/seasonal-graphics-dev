#!/usr/bin/env python3
"""Re-title the archived polar charts.

THE ARCHIVED CHARTS ARE THE PUBLISHED DRAWINGS, and a published drawing
carries the title of its day.  When the title changes - and it changed on
28 November 2026, at the owner's word - the archived runs have to change
with it.

THEY CANNOT BE REDRAWN.  The series of an old run is not in the
repository for every product (the NOAA's is not in it at all), and a
redraw would put a DIFFERENT reanalysis beside the old forecast - which
would make the archive a set of charts nobody ever saw.  The archive's
promise is that an archived run is exactly what the reader saw that day.

SO THE TITLE BAND IS REPLACED: the same band, blanked, with the new
title drawn in it by the same renderer that drew the original.  Every
pixel of the panel is untouched, so the chart is still what it was, with
the title it carries today.

The facts the new title needs - the run, the forecast window, the member
count - are read out of the repository at the commit that published that
run, so they are the run's own facts and not a guess.
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import polar_title                     # noqa: E402
import polar_archive_key as KEY        # noqa: E402
from polar_cap import fit_subtitle     # noqa: E402

# The NOAA's daily series starts at this lead: the steps before it are the
# model's own analysis and the seam, and they are not on the chart.  It is
# the fetcher's own constant, read from there so that the two cannot drift
# apart.
try:
    from fetch_polar_gefs import FIRST_LEAD      # noqa: E402
except Exception:                               # pragma: no cover
    FIRST_LEAD = 36

# THE LABELS THE CHARTS CARRY, per product: the ones the plotters and the
# narrow publishers use.
LABELS = {
    "ecmwf-seas5": "ECMWF SEAS5",
    "gefsv12": "NOAA GEFSv12",
    "ec46": "ECMWF EC46",
    "eps": "ECMWF EPS",
}

# WHERE EACH PRODUCT'S SERIES LIVES, and how the run's own facts are read
# out of it.  The forecast days are the days of the series: the model's
# OWN analysis is not part of it (it comes from the analysis cache), so
# the series IS the forecast window.
#
# The NOAA's is the odd one: its series is not in the repository, but its
# FETCH STATE is - and that holds the lead times of the run, with the
# model's own analysis on the lead "0" and the forecast on the rest.
STATE = {
    "gefsv12": ("data/polar_gefs_jobs.json", "leads"),
    "ec46": ("data/polar_ec46_z.json", "series"),
    "eps": ("data/polar_eps_z.json", "series"),
}

C_TEXT = "#1f2937"
C_MUTED = "#6b7280"

# the chart is drawn at 100 dpi and saved at 150, so the text is rendered
# small and scaled up by 1.5 - the same is done here, so the new title
# looks exactly like the one it replaces
DPI = 150.0

# where the title and the descriptor sit, and where the labels that name
# the reanalysis and the forecast begin - the band between them is the
# only thing this touches.
CAP_TITLE_Y = 0.968
CAP_SUB_Y = 0.921
CAP_ZONE_Y = 0.858
SECTOR_TITLE_Y = 0.968
SECTOR_SUB_Y = 0.918
SECTOR_ZONE_Y = 0.862


def git(repo, *args):
    out = subprocess.run(["git", "-C", repo] + list(args),
                         capture_output=True, text=True)
    if out.returncode != 0:
        return None
    return out.stdout


def facts_at(repo, commit, model):
    """-> (run, first_day, last_day, members) for that run, or None.

    READ AT THE COMMIT THAT PUBLISHED THE RUN, so the facts are the run's
    own and not the ones of whatever is on the machine now.
    """
    spec = STATE.get(model)
    if not spec:
        return None
    rel, kind = spec
    txt = git(repo, "show", "%s:%s" % (commit, rel))
    if not txt:
        return None
    try:
        d = json.loads(txt)
    except ValueError:
        return None
    if kind == "leads":
        leads = d.get("leads") or {}
        times = []
        members = None
        for k, v in leads.items():
            v = v or {}
            if members is None:
                members = v.get("members")
            # THE DAILY SERIES STARTS AT THE FIRST LEAD (36): the steps
            # before it are the model's own analysis and the seam, not the
            # forecast, and they are not on the chart.  (FIRST_LEAD is the
            # fetcher's own constant - the chart's series is exactly the
            # leads from there on.)
            try:
                if int(k) < FIRST_LEAD:
                    continue
            except (TypeError, ValueError):
                continue
            t = v.get("time")
            if t:
                times.append(t)
        if not times:
            return None
        times.sort()
        run = "%s %sZ" % (d.get("date") or "", d.get("hour") or "")
        return (run.strip(), times[0][:10], times[-1][:10], members)
    rec = d.get(model) or {}
    times = rec.get("times") or []
    if not times:
        return None
    return (rec.get("run") or "", times[0][:10], times[-1][:10],
            rec.get("members"))


def retitle_png(path, title, subtitle, sector=False):
    """Replace the title band of a published chart with the new title.

    THE PANEL IS NOT TOUCHED.  Only the band above the labels that name
    the reanalysis and the forecast is blanked and redrawn.
    """
    from PIL import Image, ImageDraw
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    img = Image.open(path).convert("RGB")
    W, H = img.size
    zone_y = SECTOR_ZONE_Y if sector else CAP_ZONE_Y
    # the band ends just above the labels that name the reanalysis and the
    # forecast: they sit on their baseline, so their tops are a line's
    # height above it
    band = int(H * (1.0 - zone_y)) - 20
    if band < 40:
        band = 40
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, band], fill="white")

    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=100)
    fig.patch.set_alpha(0.0)
    fig.text(0.052, SECTOR_TITLE_Y if sector else CAP_TITLE_Y, title,
             fontsize=15.5, fontweight="bold", ha="left", va="top",
             color=C_TEXT)
    if subtitle:
        fig.text(0.052, SECTOR_SUB_Y if sector else CAP_SUB_Y, subtitle,
                 fontsize=9.5, ha="left", va="top", color=C_MUTED)
    tmp = path + ".title.png"
    fig.savefig(tmp, transparent=True, dpi=DPI)
    plt.close(fig)
    layer = Image.open(tmp).convert("RGBA")
    os.remove(tmp)
    out = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    out.save(path)


def title_block(model, facts, sector):
    """-> (title, subtitle) for that run."""
    run, first, last, members = facts
    label = LABELS.get(model, model)
    if sector:
        title = polar_title.sectors_title(run, label)
        parts = polar_title.parts(first, last, members, None,
                                  "CORe 1991-2020 sector climatology")
        subtitle = fit_subtitle(parts, limit=2600.0, fig_w=17.6)
    else:
        title = polar_title.cap_title(run, label)
        parts = polar_title.parts(first, last, members, None,
                                  "CORe 1991-2020 climatology")
        subtitle = fit_subtitle(parts)
    return title, subtitle


def retitle_archive(repo=ROOT, runs=2):
    """Re-title the last `runs` archived runs of every model.

    The commit that published each run is found the same way the archive
    builder finds it: the newest commit that carries that cycle's chart.
    """
    reg = json.load(open(os.path.join(repo, "docs", "data", "models.json")))
    models = reg.get("models", reg if isinstance(reg, list) else [])
    # THE KEY IS THE RUN, NOT THE DATE: the EPS publishes twice a day, and
    # the 00Z and the 12Z suite of one day are two runs (polar_archive_key)
    current = {m["id"]: KEY.entry_key(m) for m in models}
    done = 0
    for model in sorted(STATE):
        cap = "docs/assets/polar/polar_cap_%s.png" % model
        sec = "docs/assets/polar/polar_sectors_%s.png" % model
        log = git(repo, "log", "--format=%H", "--", cap)
        if not log:
            continue
        seen = {}
        for commit in log.split():
            init = _init_at(repo, commit, model)
            if not init or init in seen:
                continue
            if init == current.get(model):
                continue
            seen[init] = commit
        for init, commit in sorted(seen.items(), reverse=True)[:runs]:
            facts = facts_at(repo, commit, model)
            if not facts:
                print("   %-10s %-12s no facts in the history - left alone"
                      % (model, init))
                continue
            for path, sector in ((os.path.join(repo, "docs", "assets", "polar",
                                               "archive", model, init,
                                               "polar_cap_%s.png" % model),
                                  False),
                                 (os.path.join(repo, "docs", "assets", "polar",
                                               "archive", model, init,
                                               "polar_sectors_%s.png" % model),
                                  True)):
                if not os.path.exists(path):
                    continue
                title, subtitle = title_block(model, facts, sector)
                retitle_png(path, title, subtitle, sector)
                print("   %-10s %-12s %s" % (model, init, title))
                done += 1
    print("   %d archived chart(s) re-titled" % done)


def _init_at(repo, commit, model):
    """The KEY the model's run is filed under at that commit.

    NOT THE DATE ALONE: the EPS publishes twice a day, and the 00Z and the
    12Z suite of one day are two runs (polar_archive_key).
    """
    txt = git(repo, "show", "%s:docs/data/models.json" % commit)
    if not txt:
        return None
    try:
        reg = json.loads(txt)
    except ValueError:
        return None
    models = reg.get("models", reg if isinstance(reg, list) else [])
    for m in models:
        if m.get("id") == model:
            return KEY.entry_key(m) or None
    return None


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=ROOT)
    ap.add_argument("--runs", type=int, default=2,
                    help="how many of the last runs to re-title (2)")
    a = ap.parse_args()
    retitle_archive(a.repo, a.runs)
