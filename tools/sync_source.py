#!/usr/bin/env python3
"""Put the SOURCE back in line with the remote, without throwing the tree's own work away.

WHY THIS EXISTS

The tree that publishes the site is a tree other runs also work in, and it
can be many hours old.  When a push is refused the publisher puts the tree
back on the remote with a reset --mixed, and that reset moves the HEAD and
leaves the WORKING TREE alone - so the tree's files can be older than the
commit they sit on.  The publish that follows takes the whole tree with it,
so a file the remote has newer is committed as a REVERT of the remote's own
change.

That is what happened on 9 December 2026: a watcher that had been running
since the previous evening published a build from its own older copy of the
pipeline, and the commit rolled back the rename of the SFS, deleted a tool
that had been added, and put every panel back to the older name.  The site
said "NOAA SFSv1" for a day.

THE RULE

Three cases, and they are told apart by the history - not by a guess:

  1. THE TREE'S OWN WORK.  A file the tree's own commits changed, or that
     the tree has changed without committing it, is the tree's newer copy.
     It is KEPT.  Work that has not been published yet is never thrown away
     because a push was refused.

  2. THE TREE IS BEHIND.  A file the tree's commits did not touch, and
     whose copy in the tree is an older version of the file - a version
     that is in the remote's history - is taken from the remote.  That is
     the stale tree, and this is the case the accident was.

  3. A FILE THE REMOTE HAS AND THE TREE DOES NOT is taken from the remote:
     the tree is simply missing it.

WHAT IS NOT TOUCHED

The site's own output (docs/), the panels that have just been drawn
(output/), the fetch state (data/) and the logs.  Those are this run's work
and the publisher writes them on purpose.

    python3 tools/sync_source.py [REF] [--tree DIR] [--base COMMIT] [--dry-run]

REF is the commit the source is compared with; it defaults to FETCH_HEAD,
which is what a repair has just fetched.  BASE is the tree's HEAD BEFORE
the reset - the commits it holds are its own work, and they are kept.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# the tree this runs in - the publisher may point it at another one (the
# operational copy is a different tree with its own history)
TREE = [ROOT]


def git(*args, **kw):
    p = subprocess.run(["git"] + list(args), cwd=kw.get("cwd", TREE[0]),
                       capture_output=True, text=True)
    return p.returncode, (p.stdout or ""), (p.stderr or "")


def out(*args):
    return git(*args)[1]


def is_source(path):
    if path.startswith(("docs/", "output/", "data/", "logs", "log/")):
        return False
    if path.endswith(".log"):
        return False
    return True


def own_paths(base, ref):
    """The paths the tree's own work touched.

    The commits the tree holds and the remote does not, and the changes
    in the tree that were never committed.  Those are the tree's newer
    copies, and they are kept.
    """
    paths = set()
    rc, so, _ = git("rev-list", "%s..%s" % (ref, base))
    for commit in so.split():
        rc2, so2, _ = git("diff-tree", "--no-commit-id", "--name-only",
                           "-r", commit)
        for p in so2.split("\n"):
            if p:
                paths.add(p)
    # the changes in the tree that were never committed
    rc2, so2, _ = git("diff", "--name-only", base)
    for p in so2.split("\n"):
        if p:
            paths.add(p)
    return paths


def blobs_in_history(ref, path, limit=80):
    """The blobs this path had in the history of REF."""
    rc, so, _ = git("log", "--format=%H", "--max-count=%d" % limit, ref,
                    "--", path)
    commits = so.split()
    if not commits:
        return set()
    p = subprocess.run(["git", "cat-file", "--batch-check"], cwd=TREE[0],
                       input="\n".join("%s:%s" % (c, path) for c in commits),
                       capture_output=True, text=True)
    blobs = set()
    for line in (p.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] != "missing":
            blobs.add(parts[0])
    return blobs


def main():
    args = []
    dry = False
    base = None
    rest = sys.argv[1:]
    i = 0
    while i < len(rest):
        a = rest[i]
        if a == "--dry-run":
            dry = True
        elif a == "--tree":
            i += 1
            TREE[0] = os.path.abspath(rest[i]) if i < len(rest) else TREE[0]
        elif a == "--base":
            i += 1
            base = rest[i] if i < len(rest) else None
        elif not a.startswith("--"):
            args.append(a)
        i += 1
    ref = args[0] if args else "FETCH_HEAD"

    rc, so, se = git("rev-parse", "--verify", ref)
    if rc != 0:
        print("   the source cannot be compared with %s - %s"
              % (ref, (se or "").strip()[:200]))
        return 1
    if base is None:
        rc, so, _ = git("rev-parse", "--verify", "HEAD")
        base = so.strip() if rc == 0 else "HEAD"

    keep_paths = own_paths(base, ref)

    rc, so, _ = git("ls-tree", "--name-only", "-r", ref)
    paths = [p for p in so.split("\n") if p and is_source(p)]

    take = []          # the remote's copy is taken
    keep = []          # the tree's copy is newer, and is kept
    older = 0
    missing = 0
    for path in paths:
        full = os.path.join(TREE[0], path)
        rc, so, _ = git("rev-parse", "%s:%s" % (ref, path))
        remote_blob = so.strip()
        if not remote_blob:
            continue
        if path in keep_paths:
            keep.append(path)
            continue
        if not os.path.isfile(full):
            take.append(path)
            missing += 1
            continue
        rc, so, _ = git("hash-object", full)
        local_blob = so.strip()
        if not local_blob or local_blob == remote_blob:
            continue
        if local_blob in blobs_in_history(ref, path):
            take.append(path)
            older += 1
        else:
            keep.append(path)

    if not take and not keep:
        print("   the source is already in line with %s" % ref)
        return 0

    if take and not dry:
        rc, so, se = git("checkout", ref, "--", *take)
        if rc != 0:
            print("   the source cannot be taken from the remote: %s"
                  % (se or so).strip()[:300])
            return 1
    for path in take:
        print("   %s: %s"
              % ("the remote's copy would be taken" if dry
                 else "the remote's copy is taken", path))
    for path in keep:
        print("   the tree's copy is newer and is kept: %s" % path)

    print("   %d file(s) from the remote (%d of them older in the tree), "
          "%d kept" % (len(take), older, len(keep)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
