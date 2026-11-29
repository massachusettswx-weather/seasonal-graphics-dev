#!/usr/bin/env python3
"""The polar cap's archive: the earlier runs' charts, taken from the history.

THE OWNER'S WORD (25 November 2026): only the polar cap carries archived
runs.  The seasonal snowfall maps do NOT - the earlier run and the current
one differ by a few tenths of an inch and the comparison drew that as a
whole map of colour, which reads as "these runs are nothing alike".  That
tool (tools/build_map_archive.py) stays in the repository, but nothing of
its output is published.

THE ARCHIVE IS NOT A NEW DATA ROUTE.  Every chart here was already drawn
and published once; this reads those drawings back out of the git history
and keeps them, so the reader can go back to an earlier run of the same
model.  The daily cycles of the GEFSv12 and the EC46 differ by a day of
lead, so two of them really are close to each other - which is why the
archive belongs here and not on the seasonal maps.

    python3 tools/build_polar_archive.py [--repo DIR]

It writes:
    docs/assets/polar/archive/<model>/<init>/polar_cap_<model>.png
    docs/assets/polar/archive/<model>/<init>/polar_sectors_<model>.png
    docs/assets/polar/archive/index.json
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

import retitle_polar
import polar_archive_key as KEY

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = os.path.join(ROOT, "docs", "assets", "polar", "archive")
# the models whose earlier runs are kept.  The EPS joined on 27 November
# 2026, and the seasonal with it: the owner asked for "a couple more of
# the archived models" on the polar cap page, and these are the two that
# were missing from it.
MODELS = ("gefsv12", "ec46", "eps", "ecmwf-seas5")
# HOW MUCH IS KEPT.  The owner's word (27 November 2026): "we can have up
# to a week of archived data".  A week is seven runs for a product that
# runs every day, and seven for the seasonal one too - the seasonal runs
# once a month, so seven of them is more than enough, and the rule is
# simply "the last seven".
KEEP = 7
# A WEEK OF A PRODUCT THAT RUNS TWICE A DAY IS FOURTEEN RUNS.  The EPS
# publishes the 00Z suite in the morning window and the 12Z suite in the
# evening one, so seven of its runs is only three and a half days.
KEEP_CYCLE_KEYED = 14
# How many of the last archived runs carry the CURRENT title.  The
# older ones keep the title of their day.
RETITLE_RUNS = 2


def git(repo, *args):
    out = subprocess.run(["git", "-C", repo] + list(args),
                         capture_output=True, text=True)
    if out.returncode != 0:
        return None
    return out.stdout


def model_entry(repo, commit, model):
    """The model's registry entry at that commit, or None."""
    txt = git(repo, "show", "%s:docs/data/models.json" % commit)
    if not txt:
        return None
    try:
        reg = json.loads(txt)
    except Exception:
        return None
    models = reg.get("models", reg if isinstance(reg, list) else [])
    for m in models:
        if m.get("id") == model:
            return m
    return None


def model_init(repo, commit, model):
    """The KEY the model's run is filed under at that commit.

    NOT THE DATE ALONE: the EPS publishes twice a day, and the 00Z and
    the 12Z suite of one day are two runs (see polar_archive_key).
    """
    entry = model_entry(repo, commit, model)
    if not entry:
        return None
    return KEY.entry_key(entry)


def label(init):
    """'2026-11-23' -> '23 November 2026';  '2026-11' -> 'November 2026'."""
    return KEY.date_label(init)


def build(repo):
    reg = json.load(open(os.path.join(repo, "docs", "data", "models.json")))
    models = reg.get("models", reg if isinstance(reg, list) else [])
    current = {m["id"]: KEY.entry_key(m) for m in models}

    index = {}
    for model in MODELS:
        cap = "docs/assets/polar/polar_cap_%s.png" % model
        sec = "docs/assets/polar/polar_sectors_%s.png" % model
        log = git(repo, "log", "--format=%H", "--", cap)
        if not log:
            continue
        # the newest commit that carries each cycle's chart.  THE KEY IS THE
        # RUN, NOT THE DATE: the EPS publishes twice a day, and the 00Z and
        # the 12Z suite of one day are two runs.
        seen = {}
        for commit in log.split():
            entry = model_entry(repo, commit, model)
            if not entry:
                continue
            init = KEY.entry_key(entry)
            if not init or init in seen:
                continue
            if init == current.get(model):
                continue        # the current one is live already
            seen[init] = (commit, entry)
        if not seen:
            continue
        entries = []
        for init, (commit, entry) in sorted(seen.items(), reverse=True):
            outdir = os.path.join(ARCHIVE, model, init)
            os.makedirs(outdir, exist_ok=True)
            item = {"init": init, "label": KEY.entry_label(entry)}
            for key, path in (("cap", cap), ("sectors", sec)):
                # the chart is binary, so the blob is read as bytes
                raw = subprocess.run(["git", "-C", repo, "show",
                                      "%s:%s" % (commit, path)],
                                     capture_output=True).stdout
                if not raw:
                    continue
                name = os.path.basename(path)
                with open(os.path.join(outdir, name), "wb") as fh:
                    fh.write(raw)
                item[key] = "assets/polar/archive/%s/%s/%s" % (model, init, name)
            if "cap" not in item:
                continue
            entries.append(item)
            print("   %-14s %-12s %s" % (model, init, item["cap"]))
        # ONLY A WEEK IS KEPT.  The entries are the newest first, so the
        # ones past the seventh are dropped - and their files are removed
        # with them, so the archive on the site never carries more than a
        # week of a model's runs.  A model that publishes TWICE A DAY gets
        # a week of RUNS, which is fourteen of them.
        keep_n = KEEP_CYCLE_KEYED if model in KEY.CYCLE_KEYED else KEEP
        dropped = entries[keep_n:]
        entries = entries[:keep_n]
        for item in dropped:
            d = os.path.join(ARCHIVE, model, item["init"])
            if os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)
                print("   %-14s %-12s dropped - only a week is kept"
                      % (model, item["init"]))
        if entries:
            index[model] = entries
    # anything in the archive's own folders that is not in the index goes:
    # the archive is rebuilt from the history every time, and a file left
    # behind from an older week would still be on the site
    keep = set()
    for model, runs in index.items():
        for r in runs:
            keep.add(os.path.join(ARCHIVE, model, r["init"]))
    if os.path.isdir(ARCHIVE):
        for model in os.listdir(ARCHIVE):
            d = os.path.join(ARCHIVE, model)
            if not os.path.isdir(d):
                continue
            for init in os.listdir(d):
                p = os.path.join(d, init)
                if p not in keep:
                    shutil.rmtree(p, ignore_errors=True)
                    print("   removed from the archive: %s" % p)
    os.makedirs(ARCHIVE, exist_ok=True)
    with open(os.path.join(ARCHIVE, "index.json"), "w") as fh:
        json.dump(index, fh, indent=1)
    n = sum(len(v) for v in index.values())
    print("the polar archive holds %d earlier runs for %d models" % (n, len(index)))
    # THE ARCHIVED CHARTS CARRY TODAY'S TITLE.  They are the published
    # drawings, and a drawing carries the title of its day - so when the
    # title changes, the last couple of runs are re-titled with it.  (The
    # owner's word, 28 November 2026: the titles of all the polar cap
    # products, and the past two archived runs.)
    retitle_polar.retitle_archive(ROOT, runs=RETITLE_RUNS)
    return index


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", default=ROOT)
    args = ap.parse_args()
    build(os.path.abspath(args.repo))
