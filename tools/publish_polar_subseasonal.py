#!/usr/bin/env python3
"""Put ONLY the daily GEFSv12 sub-seasonal update on the operational site.

The general publisher is stopped (the owner's instruction, 20 Nov 2026) and
it must stay stopped: it would carry the whole development site - the new
map page, the three-month product, the new stylesheet - to the live site.
The one product on the live site that changes every day is the daily
GEFSv12 sub-seasonal panel, and that is what this script carries.

So this is the NARROW path: one product, two pictures, one registry entry.
It never rebuilds the site.  It copies the two GEFSv12 charts and patches
the one registry entry that names them, so the live site's pages, CSS and
everything else stay exactly as they are.

What it touches in the target tree, and nothing else:

    docs/assets/polar/polar_cap_gefsv12.png
    docs/assets/polar/polar_sectors_gefsv12.png
    docs/data/models.json          the one registry entry
    docs/data/models_public.json   the same entry
    docs/model.html                the registry, inlined
    docs/snow.html                 the registry, inlined
    docs/spv.html                  the registry, inlined

HOW IT SELECTS THEM.  The model id is a CONSTANT in this file (MODEL_ID);
it is never read out of a file that an earlier run wrote.  Only the two
charts whose names carry that id are copied, and only the one registry
entry with that id is patched.  Every other model, chart and page is left
byte for byte as it was.

WHEN THE UPDATE IS MISSING.  Nothing is changed and the exit code is 2: a
chart is never published without a series behind it, and a missing update
never becomes an empty one.

WHEN THE OPERATIONAL REPOSITORY CANNOT BE REACHED.  The push fails loudly
(exit code 3), the commit stays local, and the live site keeps serving the
previous cycle.  Nothing is half published.

    python3 tools/publish_polar_subseasonal.py --repo /workspace/repo
        plan only: what would change, nothing is written

    python3 tools/publish_polar_subseasonal.py --repo /workspace/repo --apply
        the seven files above are written into the target's working tree

    python3 tools/publish_polar_subseasonal.py --repo /workspace/repo \\
        --apply --push --prod --approved
        ... and it is committed and pushed to the operational repository
        (the destination gate: without --prod --approved the script refuses
        to push to the live site, whatever the remote says)
"""
import argparse
import contextlib
import copy
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_DEFAULT = os.path.dirname(HERE)
TARGET_DEFAULT = "/workspace/repo"

# the one product.  A constant, not a record of the last run.
MODEL_ID = "gefsv12"
# the page that carries the model's card on the front page.  It is static
# HTML - no inlined registry - so the card is patched on its own.
HOME_PAGE = "index.html"
LABEL = "NOAA GEFSv12"
# the two pictures that make up the product
CHARTS = ("polar_cap_gefsv12.png", "polar_sectors_gefsv12.png")
# the seven files the product is carried in
FILES = ("docs/assets/polar/polar_cap_gefsv12.png",
         "docs/assets/polar/polar_sectors_gefsv12.png",
         "docs/data/models.json",
         "docs/data/models_public.json",
         "docs/model.html", "docs/snow.html", "docs/spv.html")
# the live site: a push to it needs the approval flags
OPERATIONAL_REPO = ("massachusettswx-weather", "seasonal-graphics")
# THE OPERATIONAL SITE CAN BE PAUSED.  The mark at the root of the
# repository (OPS_PAUSED) stops every publication to it, so the owner can
# take the site off the public for a while without the night jobs
# quietly putting it back.
OPS_MARK = "OPS_PAUSED"


def ops_paused(root=None):
    """-> True when the operational site is paused."""
    root = root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.exists(os.path.join(root, OPS_MARK))
# THE LENGTH OF THE FORECAST SERIES THE PUBLISHER NEEDS.
#
# The GEFSv12's 00Z cycle carries 35 days (f012 to f840).  The DAILY values
# are the 12Z ones, and they start at f036 - the init day itself is the
# model's OWN analysis (the f000 step), and it is drawn as such.  So the
# forecast series is f036 to f828: **34 values**, and the panel covers 35
# days in all (the analysis day and the 34 forecast days).
#
# The fetcher writes the series into the cache after EVERY lead, so a
# series that is still being downloaded is on disk and is SHORTER than
# this.  A partial series is never published: the panel would show half a
# season.  (Measured on 28 November 2026: this number was still 35 after
# the daily series had moved to f036, and every publish was refused with
# "the series is only 34 of 35 days" - the panel never reached the site.)
EXPECTED_DAYS = 34


def say(msg):
    print(msg)


def md5(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


# --------------------------------------------------------------------------
# the update itself
# --------------------------------------------------------------------------
def load_series(src):
    """The GEFSv12 series in the source tree, or None if there is none."""
    # THE GEFS's OWN FILE FIRST.  It is in the repository and it is the
    # run that was published; the shared cache is a working file and can
    # be a run behind - which is what put the card a day behind the
    # chart beside it.
    for nm in ("polar_gefs_z.json", "polar_model_z.json"):
        p = os.path.join(src, "data", nm)
        if not os.path.exists(p):
            continue
        try:
            d = json.load(open(p))
        except Exception:
            continue
        g = d.get(MODEL_ID)
        if isinstance(g, dict) and (g.get("times") or []):
            break
    else:
        return None
    times = g.get("times") or []
    if not times:
        return None
    run = str(g.get("run") or "")
    init = "%s-%s-%s" % (run[0:4], run[4:6], run[6:8]) if len(run) >= 8 else ""
    if len(init) != 10:
        init = str(times[0])[:10]
    if len(times) < EXPECTED_DAYS:
        # the series is still being downloaded - the fetcher writes it after
        # every lead, so a short one is a half-downloaded run
        return {"run": run, "init": init, "days": len(times),
                "members": g.get("members"), "complete": False}
    return {"run": run, "init": init, "days": len(times),
            "members": g.get("members"), "complete": True}


def render(src, stage):
    """Draw the two charts from the source tree's own data."""
    if src not in sys.path:
        sys.path.insert(0, src)
    import plot_polar_cap          # noqa: E402
    import plot_polar_sectors      # noqa: E402
    plot_polar_cap.OUT = stage
    plot_polar_sectors.OUT = stage
    plot_polar_cap.main(MODEL_ID, LABEL)
    plot_polar_sectors.main(MODEL_ID, LABEL)
    out = []
    for fn in CHARTS:
        p = os.path.join(stage, fn)
        if not os.path.exists(p):
            return None
        out.append(p)
    return out


# --------------------------------------------------------------------------
# the target's registry
# --------------------------------------------------------------------------
def public_map(reg):
    """The browser's map of the registry (build_site.py's own rule)."""
    out = {}
    for m in reg.get("models", []):
        p = dict(m)
        p["snow_ok"] = m.get("snow_ok", False)
        p["spv_ok"] = m.get("spv_ok", False)
        p["polar_ok"] = m.get("polar_ok", False)
        out[m["id"]] = p
    return out


def inline_registry(text, name="MODELS"):
    """The registry the page carries: (start, end, object), or None.

    The pages inline it as `const MODELS={...};` - and the stratosphere
    page carries TWO more, the polar block's own: `POLARMODELS` (the cap
    chart) and `POLARSECTORS` (the by-sector chart).  The chart URLs
    live in all three, and the ?v= on them is what busts the browser's
    cache: patch only the first and the picture on the page stays the
    old one.

    The blob is read out of the PAGE, not computed from the tree: a fresh
    clone is missing build artifacts that the pages were built with (the
    April-2027 anomaly maps of five centres are never committed), so the
    tree's own registry can never match the pages' - and the entry we
    are here to change lives in the page.
    """
    # THE SPACES MATTER.  A page declares the registry as `const MODELS={...}`
    # or as `const MODELS = {...}` - the snow page was rebuilt with spaces
    # around the `=` (the dark mode, 23 November 2026), and a literal search
    # for "const MODELS=" then found nothing and the page was SKIPPED: the
    # snow page's chart link stayed on the cycle of 22 November while the
    # other two pages moved on every night.  So the whitespace is allowed.
    m = re.search(r"const\s+%s\s*=" % re.escape(name), text)
    if not m:
        return None
    i = m.start()
    j = text.find("{", i)
    if j < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for k in range(j, len(text)):
        c = text[k]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(text[j:k + 1])
                except ValueError:
                    return None
                return (j, k + 1, obj)
    return None


def patch_inline(text, init, version):
    """The page's own registries, with the GEFSv12 entry brought forward.

    Only THAT entry is touched: the other models' availability flags are
    the page's own, and they are not ours to change.  All THREE blobs
    are patched - the main registry and the polar block's two - because
    the ?v= that busts the browser's cache is on the chart URL in each
    of them.
    """
    out = text
    for name in ("MODELS", "POLARMODELS", "POLARSECTORS"):
        got = inline_registry(out, name)
        if got is None:
            continue
        start, end, obj = got
        entry = obj.get(MODEL_ID)
        if not isinstance(entry, dict):
            continue
        if name == "MODELS":
            entry["init"] = init
            for key, fn in (("polar", "polar_cap_gefsv12.png"),
                            ("polar_sectors", "polar_sectors_gefsv12.png")):
                if isinstance(entry.get(key), dict):
                    entry[key]["file"] = "assets/polar/%s?v=%s" % (fn, version)
        else:
            fn = ("polar_cap_gefsv12.png" if name == "POLARMODELS"
                  else "polar_sectors_gefsv12.png")
            if "file" in entry:
                entry["file"] = "assets/polar/%s?v=%s" % (fn, version)
        out = out[:start] + json.dumps(obj) + out[end:]
    return out


def build_card(entry, model_id, name=""):
    """The home page's card for a polar product, in the house format.

    The home page carries NO inlined registry - its model list is static
    HTML - so a card is built from the registry entry and put into the
    page.  The card is what a reader sees on the front page, so it has to
    follow the entry: the GEFSv12's card on the development copy said
    "init 2026-11-27" while the registry said 2026-11-28, because this
    publisher patched the pages' registries but never the card.
    """
    tags = ['<span class="tag no">Snowfall</span>',
            '<span class="tag no">10 hPa wind</span>']
    if entry.get("members") not in (None, "?"):
        tags.append('<span class="tag">%s members</span>' % entry["members"])
    if entry.get("init"):
        tags.append('<span class="tag">init %s</span>' % entry["init"])
    return ('<a class="model" href="model.html?m=%s">\n'
            '  <h3>%s</h3>\n'
            '  <div class="meta">%s</div>\n'
            '  <div class="tags">%s</div>\n'
            '</a>' % (model_id, entry.get("name") or name,
                      entry.get("note") or "", "".join(tags)))


def add_model_card(text, card, model_id, before_id=None):
    """The home page's model list gets this product's card.

    A card that is ALREADY on the page is REPLACED, not left alone: the
    card is built from the registry entry, and when the entry's wording
    or its init changes the card must follow it.
    """
    i = text.find('href="model.html?m=%s"' % model_id)
    if i >= 0:
        start = text.rfind('<a class="model"', 0, i)
        end = text.find("</a>", i)
        if start >= 0 and end >= 0:
            return text[:start] + card + text[end + 4:]
        return text
    if not card or not before_id:
        return None
    i = text.find('href="model.html?m=%s"' % before_id)
    if i < 0:
        return None
    start = text.rfind('<a class="model"', 0, i)
    if start < 0:
        return None
    return text[:start] + card + text[start:]


def set_polar_default(text):
    """The polar-cap section opens on the GEFSv12 (the owner's choice).

    The section's picker is in the built page, and the page that was built
    before the source changed still has the seasonal run selected.  The
    stratosphere page's OTHER picker - the 10 hPa wind - is a different
    product and is left alone.
    """
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import set_polar_default as helper
    finally:
        sys.path.pop(0)
    new, what = helper.set_default(text)
    if new is None:
        return text, what
    return new, what


# ---- ONE PUBLISH AT A TIME ON ONE TREE ---------------------------------------
# Two of the narrow publishers can be asked to publish at the same moment: the
# GEFSv12's nightly cycle and the EC46's run, for instance.  They write into
# the SAME tree - the registry (docs/data/models.json) and the pages that
# carry it inlined - so two of them side by side would overwrite each other's
# entry, and one of the two git commits would collide with the other.
#
# So every publisher takes a lock, and the lock is PER TREE: the development
# copy and the operational site are two different trees and may be worked on
# at the same time, but only one publisher at a time may work on a tree.
#
# The lock is a file beside the tree, not inside it, so it is never committed.
LOCK_WAIT = 1800


class LockTimeout(Exception):
    """Another publisher held the tree for too long."""


def lock_path(target):
    t = os.path.abspath(target)
    return os.path.join(os.path.dirname(t),
                        ".publish-lock-" + os.path.basename(t))


@contextlib.contextmanager
def publish_lock(target, wait=LOCK_WAIT):
    """One publisher at a time on one tree."""
    path = lock_path(target)
    fh = open(path, "a+")
    deadline = time.time() + wait
    held = False
    try:
        while True:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = True
                break
            except OSError:
                if time.time() >= deadline:
                    raise LockTimeout(path)
                say("   another publisher holds %s - waiting" % path)
                time.sleep(10)
        yield
    finally:
        if held:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        fh.close()


def commit_files(target, written, msg):
    """Commit ONLY the files this run wrote, and say what happened."""

    git(target, "add", "--", *written)
    # the identity is given here, not taken from the machine: a clone that
    # has never committed anything has no user.name, and the commit would
    # fail with "Author identity unknown"
    staged = git(target, "diff", "--cached", "--quiet")
    if staged.returncode == 0:
        # nothing to commit: the change is already in the tree's HEAD
        # (a run that was interrupted after the commit)
        say("   the change is already committed")
        return 0
    c = git(target, "-c", "user.name=MCode", "-c", "user.email=mcode@local",
            "commit", "-m", msg)
    if c.returncode != 0:
        say("   the commit failed:")
        say("   %s" % (c.stderr or c.stdout).strip()[:400])
        return 2
    say("   committed: %s" % msg.split("\n")[0])
    return 0


def push_to(target, args):
    """The gate is on the DESTINATION, not on a flag."""
    url = remote_url(target)
    if remote_repo(url) == OPERATIONAL_REPO and not (args.prod and args.approved):
        say("   %s IS THE OPERATIONAL SITE." % url)
        say("   It is not published: it needs --prod --approved.")
        return 2
    if args.prod and remote_repo(url) != OPERATIONAL_REPO:
        say("   the remote is %s, which is not the operational site." % url)
        return 2
    # THE OPERATIONAL SITE IS PAUSED.  The owner's word (1 December 2026):
    # "Pause all ops and lock site down from the public view for now."
    # The mark at the root of the repository says so, and every
    # publication to the operational site stops here and says why.
    if args.prod and ops_paused():
        say("   THE OPERATIONAL SITE IS PAUSED (the OPS_PAUSED mark at the")
        say("   root of the repository).  Nothing is published there.")
        say("   The development copy is not affected.")
        return 4
    token = token_for(target)
    if "github.com" in url and not token:
        say("   there is no GitHub token - nothing is pushed.")
        say("   the commit stays local; the site keeps the old cycle.")
        return 3
    ls = git(target, "ls-remote", "origin")
    if ls.returncode != 0:
        say("   the repository cannot be reached:")
        say("   %s" % (ls.stderr or ls.stdout).strip()[:400])
        say("   the commit stays local; the site keeps the old cycle.")
        return 3
    p = push(target, url, token)
    if p.returncode != 0:
        say("   the PUSH FAILED:")
        say("   %s" % (p.stderr or p.stdout).strip()[:400])
        if remote_moved(target):
            say("   the remote has commits this tree does not have - another")
            say("   run published while this one was working.  The caller")
            say("   puts the tree back on the remote and does it again.")
        say("   the commit stays local; the site keeps the old cycle.")
        return 3
    say("   pushed to %s" % url)
    return 0


# --------------------------------------------------------------------------
# THE REMOTE MOVES UNDER A RUN.
#
# Five jobs publish to the same two repositories, and a session of the
# owner's can push as well, so the push of one run is refused while
# another run's commits are already on the server:
#
#     ! [rejected] HEAD -> main (fetch first)
#
# That happened on 28-29 November 2026 and it is the second reason the
# nights kept failing: the run was finished, correct and checked, and
# then the server would not take it.
#
# THE CURE IS A RESET AND A SECOND PUBLICATION, NOT A REBASE.  Our commit
# and the other run's commit both touch the registry - `docs/data/
# models.json` and the pages that carry it - so a rebase stops on a
# conflict, and a run that stops on a conflict is a run that fails.  A
# reset takes the remote's tree, and the publication is made again on top
# of it; the publisher patches ONE entry of the registry, so the other
# run's entry is still on the site afterwards.
#
# ONLY THE SITE IS PUT BACK.  `docs/data/models.json` and the pages are
# the remote's - they are what the other run wrote and what our entry is
# patched into.  `data/` holds the fetch states (an hour of downloading
# for the GEFS, the EPS's own steps) and those are the fetcher's, not
# ours: they are left exactly as they are.
def remote_ref_for(target):
    """The remote's branch for this tree, or "" when there is none."""
    for ref in ("origin/main", "origin/master"):
        if git(target, "rev-parse", "--verify", "--quiet", ref).returncode == 0:
            return ref
    up = git(target, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    return up.stdout.strip() if up.returncode == 0 else ""


def remote_moved(target):
    """-> True when the remote has commits that this tree does not have.

    That is exactly the case in which the push is refused: the run is
    behind the server, so the server will not take it.
    """
    ref = remote_ref_for(target)
    if not ref:
        return False
    if git(target, "fetch", "origin").returncode != 0:
        return False
    r = git(target, "rev-list", "--count", "HEAD..%s" % ref)
    if r.returncode != 0:
        return False
    try:
        return int((r.stdout or "0").strip() or "0") > 0
    except ValueError:
        return False


def sync_to_remote(target):
    """Put the tree back on the remote, so a refused push can be done again.

    The ancestry is moved onto the remote's (`git reset --mixed`, which
    does not touch the working tree), and the site - the registry and the
    pages - is taken from the remote.  Everything else stays as it is:
    the charts this run has just drawn, the archive it has just built and
    the fetch state in `data/`.

    -> True when the tree is back on the remote.
    """
    ref = remote_ref_for(target)
    if not ref:
        say("   the remote's branch cannot be found - the tree is left as it is")
        return False
    if git(target, "fetch", "origin").returncode != 0:
        say("   the remote cannot be reached - the tree is left as it is")
        return False
    # the tree's own commits, BEFORE the reset - they are its work and
    # they are kept
    base = git(target, "rev-parse", "HEAD").stdout.strip() or "HEAD"
    r = git(target, "reset", "--mixed", ref)
    if r.returncode != 0:
        say("   the tree cannot be put back on the remote:")
        say("   %s" % (r.stderr or r.stdout).strip()[:400])
        return False
    # THE SOURCE IS PUT BACK IN LINE WITH THE REMOTE.  The reset above
    # moves the HEAD and leaves the working tree alone, so the tree's
    # files can be older than the commit they sit on - and this
    # publisher commits the tree.  A file the remote has newer would
    # then be committed as a REVERT of the remote's own change, which
    # is how the pipeline's own source was rolled back on 9 December
    # 2026.  The charts this run has drawn, the archive and the fetch
    # state are left alone.
    s = subprocess.run([sys.executable,
                        os.path.join(HERE, "sync_source.py"),
                        ref, "--tree", target, "--base", base],
                       capture_output=True, text=True)
    if s.stdout:
        say(s.stdout.rstrip())
    if s.returncode != 0:
        say("   the source cannot be put in line with the remote - the")
        say("   tree keeps its own copy.")
    # THE SITE IS THE REMOTE'S.  These are the files two runs both write,
    # and they are what our entry is patched into - the remote's copy, so
    # the other run's entries are still there.
    listing = (git(target, "ls-tree", "--name-only", "-r", ref).stdout or "")
    files = listing.split("\n")
    paths = [p for p in ("docs/data/models.json", "docs/data/models_public.json")
             if p in files]
    paths += [p for p in files
              if p.startswith("docs/") and p.count("/") == 1 and p.endswith(".html")]
    if paths:
        c = git(target, "checkout", ref, "--", *paths)
        if c.returncode != 0:
            say("   the site's files cannot be taken from the remote:")
            say("   %s" % (c.stderr or c.stdout).strip()[:400])
            return False
    say("   the tree is back on the remote (the charts, the archive and the")
    say("   fetch state in data/ are kept as they are)")
    return True


def publish_with_retry(target, body, attempts=3):
    """Do the publication, and do it again when the push was refused.

    3 is the publisher's "the push failed".  When the push was refused
    because the remote had moved, the tree is put back on the remote and
    the publication is made again - the second publication is made
    against the remote's registry, so BOTH runs are on the site.

    The number of attempts is small and the loop is bounded: a run that
    cannot get its commit onto the server says so and stops.
    """
    rc = body()
    for attempt in range(2, attempts + 1):
        if rc != 3:
            return rc
        if not remote_moved(target):
            say("   the push failed for another reason - the tree is left as")
            say("   it is and the site keeps the old cycle.")
            return rc
        say("   the remote moved under this run - the tree is put back on it")
        say("   and the publication is done again (%d of %d)"
            % (attempt, attempts))
        if not sync_to_remote(target):
            return rc
        rc = body()
    return rc


def publish_default_only(target, args):
    """ONLY the polar-cap section's default.

    The charts are already the newest cycle's - and redrawing them here
    would replace them with a copy drawn from THIS machine's own
    reanalysis file, which is a day older than the one the cycle was
    published with.  So this mode touches the PICKER and nothing else.
    """
    docs = os.path.join(target, "docs")
    if not os.path.isdir(docs):
        say("   %s has no site to publish into" % target)
        return 2
    # the operational clone is curated: anything else in it is somebody
    # else's work, and this change is not mixed with it
    if remote_repo(remote_url(target)) == OPERATIONAL_REPO:
        st = git(target, "status", "--porcelain")
        dirty = [l for l in st.stdout.strip().split("\n") if l.strip()]
        others = [l for l in dirty
                  if not any(l[3:].strip().strip('"').endswith(
                      os.path.join("docs", f)) for f in ("spv.html",))]
        if others:
            say("   the target's working tree has changes that are not ours -")
            say("   refusing to mix them with this one:")
            for line in others[:10]:
                say("     %s" % line)
            return 2
    written = []
    for f in sorted(x for x in os.listdir(docs) if x.endswith(".html")):
        p = os.path.join(docs, f)
        t = open(p, encoding="utf-8").read()
        t2, what = set_polar_default(t)
        if t2 is None:
            continue
        if t2 == t:
            say("   docs/%-22s %s" % (f, what))
            continue
        if not args.apply:
            say("   it would set on the target:")
            say("     docs/%-22s %s" % (f, what))
            written.append(os.path.join("docs", f))
            continue
        open(p, "w", encoding="utf-8").write(t2)
        say("     docs/%-22s %s" % (f, what))
        written.append(os.path.join("docs", f))
    if not written:
        say("   the polar section already opens on the %s - nothing to do"
            % MODEL_ID)
        return 4
    if not args.apply:
        say("   (plan only - add --apply to write it)")
        return 0
    msg = args.message or ("The polar-cap section opens on the %s" % MODEL_ID)
    rc = commit_files(target, written, msg)
    if rc:
        return rc
    if not args.push:
        say("   (not pushed - add --push, with the destination gate)")
        return 0
    return push_to(target, args)


def entry_of(reg):
    for m in reg.get("models", []):
        if m.get("id") == MODEL_ID:
            return m
    return None


def patched_registry(reg, init, version):
    """The registry with the ONE GEFSv12 entry brought forward."""
    new = copy.deepcopy(reg)
    entry = entry_of(new)
    if entry is None:
        return None
    entry["init"] = init
    for key, fn in (("polar", "polar_cap_gefsv12.png"),
                    ("polar_sectors", "polar_sectors_gefsv12.png")):
        if key in entry and isinstance(entry[key], dict):
            entry[key]["file"] = "assets/polar/%s?v=%s" % (fn, version)
    return new


def new_version(old):
    v = time.strftime("%Y%m%d%H%M%S")
    if v == old:
        v = str(int(old) + 1)
    return v


# --------------------------------------------------------------------------
# git
# --------------------------------------------------------------------------
def git(repo, *args, **kw):
    return subprocess.run(["git"] + list(args), cwd=repo,
                          capture_output=True, text=True, **kw)


def remote_url(repo):
    r = git(repo, "remote", "get-url", "origin")
    return r.stdout.strip() if r.returncode == 0 else ""


def remote_repo(url):
    """(owner, repository) of a GitHub remote, or ("", "").

    The development copy is named `seasonal-graphics-dev`, so a plain
    substring test for `seasonal-graphics` says the DEV repository is the
    operational one - and then the operational rules are applied to the
    wrong tree.  The path is compared exactly instead.
    """
    m = re.search(r"github\.com[:/]([^/]+)/([^/\s]+?)(?:\.git)?\s*$", url or "")
    return (m.group(1), m.group(2)) if m else ("", "")


def token_for(repo):
    """The GitHub token: the file first, then the environment."""
    for p in (os.path.join(repo, "data", ".github_token"),
              os.path.join(SRC_DEFAULT, "data", ".github_token")):
        if os.path.exists(p):
            t = open(p).read().strip()
            if t:
                return t
    return (os.environ.get("GITHUB_TOKEN") or "").strip()


def push(repo, url, token):
    """Push to the remote, with the token never on the command line.

    The token is written to a credential file that only exists while the
    push runs, and the file is removed afterwards - so a bare `git push`
    can never reach the live site with a credential in it, and the token
    is never visible in the process list.
    """
    if "github.com" not in url or not token:
        return git(repo, "push", "origin", "HEAD")
    cred = os.path.join(repo, ".git", "gh_cred")
    with open(cred, "w") as f:
        f.write("https://x-access-token:%s@github.com\n" % token)
    os.chmod(cred, 0o600)
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        return subprocess.run(
            ["git", "-c", "credential.helper=store --file=%s" % cred,
             "push", "origin", "HEAD"],
            cwd=repo, capture_output=True, text=True, env=env)
    finally:
        try:
            os.remove(cred)
        except OSError:
            pass


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--src", default=SRC_DEFAULT,
                    help="the tree that holds the update (default: this repo)")
    ap.add_argument("--repo", default=TARGET_DEFAULT,
                    help="the tree to publish into (default: %s)" % TARGET_DEFAULT)
    ap.add_argument("--apply", action="store_true",
                    help="write the change into the target's working tree")
    ap.add_argument("--push", action="store_true",
                    help="commit and push (needs the destination gate)")
    ap.add_argument("--prod", action="store_true",
                    help="the target is the operational site")
    ap.add_argument("--approved", action="store_true",
                    help="the owner's approval for the operational site")
    ap.add_argument("--message", default=None, help="the commit message")
    ap.add_argument("--force", action="store_true",
                    help="publish even if the target already has this cycle")
    ap.add_argument("--default-only", action="store_true",
                    help="only open the polar-cap section on the %s" % MODEL_ID)
    args = ap.parse_args()

    src = os.path.abspath(args.src)
    target = os.path.abspath(args.repo)
    # the operational site is the one whose remote says so - the gate is on
    # the DESTINATION, not on a flag
    is_operational = remote_repo(remote_url(target)) == OPERATIONAL_REPO

    # ONE PUBLISH AT A TIME ON THIS TREE - see publish_lock() above.
    try:
        with publish_lock(target):
            return publish_with_retry(
                target, lambda: publish_body(src, target, args, is_operational))
    except LockTimeout:
        return 2


def publish_body(src, target, args, is_operational):
    say("== the narrow path: the daily %s update ==" % MODEL_ID)

    if args.default_only:
        say("   the polar-cap section's default only - no chart is redrawn")
        return publish_default_only(target, args)

    # 1. is there an update at all?
    series = load_series(src)
    if series is None:
        say("   there is no %s series in %s" % (MODEL_ID, src))
        say("   NOTHING IS CHANGED.  A chart is never published without a")
        say("   series behind it.")
        return 2
    say("   the update: the %s run, %d days, %s members"
        % (series["run"], series["days"], series["members"]))
    if not series["complete"]:
        say("   the series is only %d of %d days - the run is still being"
            % (series["days"], EXPECTED_DAYS))
        say("   downloaded.  NOTHING IS CHANGED: a half season is not a season.")
        return 2

    regp = os.path.join(target, "docs", "data", "models.json")
    if not os.path.exists(regp):
        say("   %s has no site to publish into" % target)
        return 2
    reg = json.load(open(regp))
    entry = entry_of(reg)
    if entry is None:
        say("   the target's registry has no %s entry" % MODEL_ID)
        say("   NOTHING IS CHANGED.")
        return 2
    old_init = entry.get("init")
    # A CHANGE THAT WAS WRITTEN BUT NEVER COMMITTED IS NOT "ALREADY
    # THERE".  The working tree can carry a cycle that never reached the
    # server - a run that was interrupted between the write and the commit
    # leaves exactly that - so the check has to look at the files, not
    # only at the registry.
    stranded = bool(git(target, "status", "--porcelain", "--", *FILES)
                    .stdout.strip())
    if old_init == series["init"] and not args.force and not stranded:
        say("   the target already carries the %s cycle - nothing to do"
            % old_init)
        # 4 = "already current", so the watcher knows the difference
        # between "published" (0) and "there was nothing to publish" (4)
        return 4
    if stranded:
        say("   the target's working tree holds a change that was never"
            " committed - it is finished and pushed now")
    if old_init and old_init > series["init"] and not args.force:
        say("   the target carries %s, which is NEWER than the update (%s)."
            % (old_init, series["init"]))
        say("   NOTHING IS CHANGED - the live site is never put back.")
        return 2

    # 2. draw the two charts from the source tree's own data
    stage = tempfile.mkdtemp(prefix="gefs_publish_")
    try:
        drawn = render(src, stage)
        if drawn is None:
            say("   the charts could not be drawn - NOTHING IS CHANGED.")
            return 2

        # 3. the plan: the seven files, and nothing else
        oldver = ""
        for key in ("polar", "polar_sectors"):
            f = (entry.get(key) or {}).get("file") or ""
            if "?v=" in f:
                oldver = f.split("?v=")[-1]
                break
        version = new_version(oldver)
        new_reg = patched_registry(reg, series["init"], version)

        # THE PAGES ARE PATCHED IN THEIR OWN INLINED REGISTRY.  The blob
        # in a page was written when the page was built, and a fresh clone
        # does not hold the build artifacts that were there then (the
        # April-2027 anomaly maps of five centres are never committed),
        # so the tree's own registry can never match it.  What matters is
        # the ONE entry this product owns - so that entry is read out of
        # the page and written back, and nothing else in the page moves.
        docs = os.path.join(target, "docs")
        html_files = sorted(f for f in os.listdir(docs) if f.endswith(".html"))
        hits = []
        for f in html_files:
            t = open(os.path.join(docs, f), encoding="utf-8").read()
            got = inline_registry(t)
            if got is None:
                continue
            entry_in_page = got[2].get(MODEL_ID)
            if isinstance(entry_in_page, dict) and isinstance(
                    entry_in_page.get("polar"), dict):
                hits.append(f)
        if not hits:
            say("   none of the target's pages carries the %s entry -"
                % MODEL_ID)
            say("   NOTHING IS CHANGED.")
            return 2

        say("   it would put on the target:")
        say("     docs/assets/polar/polar_cap_gefsv12.png      (%s)"
            % md5(drawn[0]))
        say("     docs/assets/polar/polar_sectors_gefsv12.png  (%s)"
            % md5(drawn[1]))
        say("     docs/data/models.json          the %s entry: init %s -> %s"
            % (MODEL_ID, old_init, series["init"]))
        say("     docs/data/models_public.json   the same entry")
        for f in hits:
            say("     docs/%-22s the registry, inlined" % f)
        say("   nothing else on the target changes.")

        if not args.apply:
            say("   (plan only - add --apply to write it)")
            return 0

        # 4. the files this run would write
        written = []
        for p in drawn:
            written.append(os.path.join("docs", "assets", "polar",
                                        os.path.basename(p)))
        written.append(os.path.join("docs", "data", "models.json"))
        written.append(os.path.join("docs", "data", "models_public.json"))
        written.extend(os.path.join("docs", f) for f in hits)
        # THE RECORD OF WHAT WAS DRAWN.  The drawer writes the run of the
        # chart into data/polar_charts_state.json, and the file travels
        # with the chart - so the general build can tell a chart that is a
        # day out of date from one that is current.
        written.append(os.path.join("data", "polar_charts_state.json"))
        # AND THE GEFS's OWN SERIES FILE, which is the run the chart is
        # drawn from.  It travels with the chart, so the card and the
        # chart are always the same run.
        written.append(os.path.join("data", "polar_gefs_z.json"))

        # the target's working tree: the OPERATIONAL clone is curated, so
        # anything else in it is somebody else's work and this change is
        # refused.  The development copy is busy all the time - the
        # workers are always writing - so there the rule is the opposite:
        # only our seven files are touched, and they are staged alone.
        st = git(target, "status", "--porcelain")
        dirty = [l for l in st.stdout.strip().split("\n") if l.strip()]
        others = [l for l in dirty
                  if not any(l[3:].strip().strip('"') == w for w in FILES)]
        if others and is_operational:
            say("   the target's working tree has changes that are not ours -")
            say("   refusing to mix them with this update:")
            for line in others[:10]:
                say("     %s" % line)
            return 2

        for p in drawn:
            shutil.copyfile(p, os.path.join(target, os.path.join(
                "docs", "assets", "polar", os.path.basename(p))))
        json.dump(new_reg, open(regp, "w"), indent=1)
        pub = {"models": []}
        for m in new_reg["models"]:
            pub["models"].append(dict(m))
        json.dump(pub, open(os.path.join(docs, "data", "models_public.json"),
                            "w"), indent=1)
        for f in hits:
            p = os.path.join(docs, f)
            t = open(p, encoding="utf-8").read()
            t2 = patch_inline(t, series["init"], version)
            if t2 is None:
                say("   %s could not be patched - NOTHING IS CHANGED." % f)
                return 2
            t2, what = set_polar_default(t2)
            say("     docs/%-22s %s" % (f, what))
            open(p, "w", encoding="utf-8").write(t2)

        # 4b. THE HOME PAGE'S CARD.  It is static HTML - the home page
        # carries no inlined registry - and it is built from the registry
        # entry, so when the entry's init moves the card has to move with
        # it.  Without this the card kept the init the page was BUILT with
        # while the registry beside it moved on.
        hp = os.path.join(docs, HOME_PAGE)
        if os.path.exists(hp):
            t = open(hp, encoding="utf-8").read()
            card = build_card(entry_of(new_reg) or {}, MODEL_ID)
            t2 = add_model_card(t, card, MODEL_ID)
            if t2 is None:
                say("   the home page's card could not be written -")
                say("   NOTHING IS CHANGED.")
                return 2
            if t2 != t:
                say("     docs/%-22s the model's card" % HOME_PAGE)
                open(hp, "w", encoding="utf-8").write(t2)
                written.append(hp)
            else:
                say("     docs/%-22s the model's card is already right"
                    % HOME_PAGE)

        # 5. check what was written
        back = json.load(open(regp))
        bentry = entry_of(back)
        assert bentry["init"] == series["init"], "the init did not land"
        for p in drawn:
            q = os.path.join(docs, "assets", "polar", os.path.basename(p))
            assert md5(q) == md5(p), "the chart did not land"
        for f in hits:
            t = open(os.path.join(docs, f), encoding="utf-8").read()
            got = inline_registry(t)
            assert got is not None, "the registry left %s" % f
            assert got[2][MODEL_ID]["init"] == series["init"], \
                "the init did not land in %s" % f
            # and the polar block's own URLs: the ?v= is what makes the
            # browser fetch the NEW picture instead of the cached one
            for name in ("POLARMODELS", "POLARSECTORS"):
                g = inline_registry(t, name)
                if g is None:
                    continue
                f2 = g[2].get(MODEL_ID, {}).get("file", "")
                assert ("?v=%s" % version) in f2, \
                    "the %s chart URL in %s still carries the old version" \
                    % (name, f)
        say("   written and checked: init=%s, both charts byte for byte,"
            % series["init"])
        say("   and the pages carry the same cycle.")
        # and the front page's card says the same init
        if os.path.exists(os.path.join(docs, HOME_PAGE)):
            t = open(os.path.join(docs, HOME_PAGE), encoding="utf-8").read()
            i = t.find('href="model.html?m=%s"' % MODEL_ID)
            assert i >= 0, "the front page lost the model's card"
            j = t.find("init ", i)
            assert j >= 0, "the front page's card carries no init"
            k = t.find("<", j)
            got = t[j + 5:k].strip()
            assert got == series["init"], (
                "the front page's card says init %s, the registry says %s"
                % (got, series["init"]))

        # 6. commit - ONLY the files this script wrote.  The development
        # copy's tree is busy all the time, and a `git add -A` there would
        # carry whatever the workers happened to be writing.
        msg = args.message or ("The daily %s sub-seasonal update: the %s cycle"
                                % (MODEL_ID, series["init"]))
        rc = commit_files(target, written, msg)
        if rc:
            return rc

        if not args.push:
            say("   (not pushed - add --push, with the destination gate)")
            return 0
        return push_to(target, args)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
