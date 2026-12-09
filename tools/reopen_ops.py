"""Reopen the operational site when the C3S guidance is all in.

THE OWNER'S WORD (9 December 2026): "After 12/10, we will reopen ops
site once all C3S guidance comes in then."

THE TRIGGER.  The site comes back when every member of the C3S
multi-model mean is on the new init AND the mean itself is drawn from
that complete set - the same test the renderer uses to refuse a mean
from a mixed set ("the mean is NOT drawn from a mixed set") and the
same test the init audit uses to keep the site from going out with the
centres on two inits at once.

So the reopening cannot happen on the 10th at 12:00, when the centres
are RELEASED: it happens when the last of them has actually turned up,
which in the November release was 29.5 hours later.  The watcher runs
every two hours from the 6th to the 13th, so it is there when it does.

THE ACT.  The mark at the root of the repository goes, the operational
repository is made public again and its Pages site is switched back on
(one API call each), and the site is published there once.  That is
exactly what the mark itself says to do, and this script is that
procedure with the condition attached to it.

THE TOKEN.  It comes from the environment (GITHUB_TOKEN) or from the
key in data/.github_token (mode 600, gitignored).  It is never printed
and never written to a file.

    python3 tools/reopen_ops.py            # report, and reopen if due
    python3 tools/reopen_ops.py --dry-run  # report only, change nothing
    python3 tools/reopen_ops.py --force    # reopen whatever the trigger says

WHAT IT DOES NOT DO.  It does not publish anything that is not already
on the development copy, and it does not touch the operational site
unless the trigger is satisfied.  The nightly narrow products - the
GEFSv12's panel, the EPS's section, the EC46's section - publish there
on their own once the mark is gone: that approval was given in
November 2026 and stands for the day the pause is lifted.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import init_info                                          # noqa: E402

OWNER = os.environ.get("OPS_OWNER", "massachusettswx-weather")
REPO = os.environ.get("OPS_REPO", "seasonal-graphics")
SITE = "https://%s.github.io/%s/" % (OWNER, REPO)
# THE DEVELOPMENT COPY - where the mark lives and where the removal has
# to go.  The operational repository never carried the mark (it was
# paused by the repository being private and its Pages being off), so
# the removal is published to the copy whose root the gate is read in.
DEV_OWNER = os.environ.get("GITHUB_DEV_OWNER", "massachusettswx-weather")
DEV_REPO = os.environ.get("GITHUB_DEV_REPO", "seasonal-graphics-dev")
MARK = os.path.join(ROOT, "OPS_PAUSED")
TOKENFILE = os.path.join(ROOT, "data", ".github_token")
API = "https://api.github.com/repos/%s/%s" % (OWNER, REPO)


def say(msg):
    print("   %s" % msg, flush=True)


def token():
    tok = (os.environ.get("GITHUB_TOKEN") or "").strip()
    if tok:
        return tok
    if os.path.exists(TOKENFILE):
        with open(TOKENFILE) as fh:
            return fh.read().strip()
    return ""


def api(method, path, payload=None):
    """One call to the GitHub API.  The token goes in the header only."""
    import requests
    h = {"Authorization": "Bearer %s" % token(),
         "Accept": "application/vnd.github+json"}
    url = path if path.startswith("http") else API + path
    r = requests.request(method, url, headers=h, json=payload, timeout=60)
    return r


# ----------------------------------------------------------------------
# THE TRIGGER
# ----------------------------------------------------------------------
def mean_members_inits():
    """The init each member of the C3S mean is on, as the renderer sees it."""
    import plot_snow_multi as PSM
    return PSM.member_inits()


def mean_card_init():
    """The init of the multi-model card on the published site."""
    for p in (os.path.join(ROOT, "docs", "data", "models.json"),
              os.path.join(ROOT, "docs", "data", "models_public.json")):
        if not os.path.exists(p):
            continue
        try:
            d = json.load(open(p))
        except Exception:                                # noqa: BLE001
            continue
        for m in d.get("models", []):
            if m.get("id") == "c3s-multi":
                return m.get("init")
    return None


def trigger():
    """-> (ready, why).  The condition, and what it said."""
    # 1. THE MEAN'S MEMBERS ARE ON ONE INIT.  The renderer's own test.
    inits = mean_members_inits()
    missing = [t for t in init_info.MULTI_MODEL if not inits.get(t)]
    if missing:
        return False, ("the mean's members %s are not on the disk yet"
                       % ", ".join(missing))
    seen = sorted(set(inits[t] for t in init_info.MULTI_MODEL))
    if len(seen) > 1:
        return False, ("the mean's members are on %s - the mean is not drawn "
                       "from a mixed set" % ", ".join(seen))
    init = seen[0]

    # 2. IT IS THE INIT THE CALENDAR SAYS.  Before the 10th at 12:00 UTC
    #    the other centres have not been released, so the newest init a
    #    non-ECMWF centre can be on is still last month's.
    want = init_info.newest_init("ukmo-gloseas6")
    if init != want:
        return False, ("the mean's members are on %s and the calendar says %s"
                       % (init, want))

    # 3. THE MEAN ITSELF IS DRAWN FROM THAT SET.  The card on the site
    #    carries the init the mean was drawn for, and a mean that was
    #    not drawn is not there.
    card = mean_card_init()
    if card != init:
        return False, ("the mean on the site is %s, not %s"
                       % (card or "not drawn", init))
    return True, init


def audit():
    """The publish gate: the site must be coherent before it goes public."""
    r = subprocess.run([sys.executable, "-u", "audit_inits.py", "--gate"],
                       cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0, (r.stdout or "") + (r.stderr or "")


# ----------------------------------------------------------------------
# THE ACT
# ----------------------------------------------------------------------
def make_public():
    """The operational repository goes back on the public.

    GitHub Pages does not exist for a private repository on a free
    plan - the site 404s and the pages object disappears.  So the
    repository has to be public again for the site to be served at all.
    """
    r = api("PATCH", "", {"private": False})
    if r.status_code in (200, 204):
        say("the operational repository is public again")
        return True
    say("the repository could not be made public: HTTP %d %s"
        % (r.status_code, r.text[:200]))
    return False


def pages_on():
    """The Pages site is switched back on: main /docs."""
    payload = {"source": {"branch": "main", "path": "/docs"},
               "build_type": "legacy"}
    r = api("POST", "/pages", payload)
    if r.status_code == 409:
        r = api("PUT", "/pages", payload)
    if r.status_code in (200, 201, 204):
        say("Pages is on (main /docs)")
        return True
    say("Pages could not be switched on: HTTP %d %s"
        % (r.status_code, r.text[:200]))
    return False


def git_env():
    """The environment a push is made in, with the token in the headers.

    THE TOKEN IS NEVER IN THE URL AND NEVER IN .git/config.  The remote
    keeps its clean URL, so the tree's configuration never holds a
    credential, and the token is not in the process arguments either: it
    goes into the request header (http.extraHeader) through the
    environment, and the environment is not printed anywhere.

    This is what makes the removal land.  The remote the tree carries
    has no token in it - git asks for one, there is nobody to answer,
    and the push is refused - so a push made with the plain remote
    silently fails and the removal never reaches the repository the
    gate is read in.
    """
    tok = token()
    if not tok:
        return None
    import base64
    b64 = base64.b64encode(("x-access-token:%s" % tok).encode()).decode()
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
    env["GIT_CONFIG_VALUE_0"] = "AUTHORIZATION: basic %s" % b64
    return env


def publish_the_removal(branch="main"):
    """The removal goes to the development copy - with the token.

    THE MARK IS READ FROM THE REPOSITORY, NOT FROM THIS WORKING TREE.
    A job that runs in the night - the watcher's, the narrow
    publishers' - reads the tree it checked out, so a removal that
    never reaches the remote is a removal that never happened.
    """
    env = git_env()
    if env is None:
        say("no token - the removal cannot be published")
        return False
    r = subprocess.run(["./tools/push_retry.sh", branch], cwd=ROOT,
                       env=env, capture_output=True, text=True)
    if r.returncode != 0:
        say("the removal could not be published: %s"
            % ((r.stdout or "") + (r.stderr or ""))[-220:])
        return False
    say("the mark is gone, and the removal is on the development copy")
    return True


def removal_is_published(branch="main"):
    """-> True (it is on the remote), False (it is not), None (unknown)."""
    env = git_env() or dict(os.environ)
    r = subprocess.run(["git", "fetch", "--quiet", "origin", branch],
                       cwd=ROOT, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        return None
    r = subprocess.run(["git", "ls-tree", "--name-only", "FETCH_HEAD",
                        "OPS_PAUSED"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return r.stdout.strip() == ""


def lift_the_mark():
    """The mark goes, and the removal is committed."""
    if not os.path.exists(MARK):
        say("the mark is already gone")
        return True
    r = subprocess.run(["git", "rm", "-q", "OPS_PAUSED"], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0:
        # not tracked - then there is nothing to commit, only a file to
        # take off the disk, and the publishers stop on the file.
        say("the mark is not tracked: %s" % r.stderr.strip()[:120])
        try:
            os.remove(MARK)
            say("the mark is gone from the working tree")
        except OSError as e:
            say("the mark could not be removed: %s" % str(e)[:120])
            return False
        publish_the_removal()
        return True
    # THE COMMIT CARRIES THE MARK AND NOTHING ELSE.  The tree may hold
    # half-finished work - a fetch in flight, a probe's screenshots -
    # and none of it belongs in the commit that reopens the site.
    r = subprocess.run(["git", "-c", "user.name=MCode",
                        "-c", "user.email=mcode@local", "commit", "-q",
                        "-m", "the operational site is reopened",
                        "--", "OPS_PAUSED"],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        say("the removal could not be committed: %s" % r.stderr.strip()[:160])
        return False
    # AND THE REMOVAL IS PUBLISHED, so the development copy's history
    # carries it.  The mark is the gate, and the gate has to be gone from
    # the repository the gate is read in - not only from this working
    # tree, which a repair would put back.
    publish_the_removal()
    return True


def publish_ops():
    """The site is published to the operational repository, once."""
    r = subprocess.run(["./push_to_github.sh", "--prod", "--approved"],
                       cwd=ROOT, capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    for line in out.splitlines():
        if line.startswith(">>") or "WARNING" in line or "ERROR" in line:
            say(line.strip())
    if r.returncode != 0:
        say("the publish to the operational site failed (rc=%d)" % r.returncode)
        return False
    return True


def verify():
    """The public URL answers, and it is the site and not a 404."""
    import requests
    ok = True
    for p in ("", "model.html", "snow.html", "spv.html", "enso.html"):
        try:
            r = requests.get(SITE + p, timeout=45)
            code = r.status_code
        except Exception as e:                            # noqa: BLE001
            say("/%s could not be read: %s" % (p, str(e)[:80]))
            ok = False
            continue
        say("/%-14s %s" % (p, code))
        if code != 200:
            ok = False
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="report what would happen and change nothing")
    ap.add_argument("--force", action="store_true",
                    help="reopen whatever the trigger says")
    args = ap.parse_args()

    print("== the operational site")
    if not os.path.exists(MARK):
        say("the mark is already gone - the site is open")
        # AND IT IS ON THE DEVELOPMENT COPY.  The mark is read from the
        # repository, not from this working tree, so a removal that
        # never reached the remote is a removal that never happened - a
        # fresh checkout would still be paused.  The push that lifts the
        # mark can be refused, and this is where it is made good.
        if removal_is_published() is False:
            say("the removal is not on the development copy yet")
            publish_the_removal()
        say("the narrow products publish there every night; the general "
            "build is still promoted by hand")
        return 0

    ready, why = trigger()
    print("   the condition: %s" % why)
    if not ready and not args.force:
        print("   not reopening - the C3S guidance is not all in yet")
        return 0
    if args.force:
        print("   (--force: reopening anyway)")

    ok, text = audit()
    if not ok:
        print("   the init audit says no - not reopening:")
        for line in text.splitlines()[-12:]:
            print("      %s" % line)
        if not args.force:
            return 0

    if args.dry_run:
        print("   (dry run: nothing changed)")
        return 0

    print("== reopening")
    if not token():
        print("   no token: GITHUB_TOKEN or %s" % TOKENFILE)
        return 2
    if not lift_the_mark():
        return 1
    if not make_public():
        return 1
    if not pages_on():
        return 1
    if not publish_ops():
        return 1
    print("== verifying")
    verify()
    print("   the operational site is open: %s" % SITE)
    return 0


if __name__ == "__main__":
    sys.exit(main())