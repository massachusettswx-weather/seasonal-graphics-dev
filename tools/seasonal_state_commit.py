#!/usr/bin/env python3
"""Commit the seasonal state on its own, so a blocked publish cannot lose it.

THE ARRIVAL TIMES ARE A MEASUREMENT.  The calendar says when a centre's
new init should turn up; the measurement says when it actually did, and
the difference is what the next month's watcher window is planned
against.  The measurement lives in data/seasonal_release_times.json and
it is committed, so it travels with the repository.

THE PROBLEM WAS THE ORDER.  The publish gate sits in front of the
commit, and during a release rollover the gate says no - the C3S
centres are on two inits at once, and the site is not published until
the last centre has moved.  So the measurement was never committed, and
every sandbox rebuild threw it away: the December init's arrival was
measured again and again and each time it came out as "now", which is
how a real arrival of +4 h after the release was about to be recorded
as an arrival a day late.

THE MEASUREMENT IS NOT PART OF THE SITE.  It is a note about the data,
so it is committed on its own, by this script, with the narrow
machinery the other narrow publishers use: ONLY the files it names, and
never a `git add -A` - because a `git add -A` in a tree where the build
has drawn a mixed-init panel would put that panel on the site.

    python3 tools/seasonal_state_commit.py

THE OPERATIONAL SITE IS NOT REACHED FROM HERE.  The destination gate is
the same one every publication goes through: the operational repository
needs --prod --approved, and it is paused.
"""
import argparse
import os
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from publish_polar_subseasonal import (            # noqa: E402
    commit_files, git, push_to, remote_url, say,
)

# THE FILES THIS SCRIPT IS ALLOWED TO COMMIT.  Nothing else - not the
# built site, not the fetch state, not a picture.
FILES = ("data/seasonal_release_times.json", "data/init_snapshot.json")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-push", action="store_true",
                    help="commit only; leave the push to the caller")
    ap.add_argument("--message", default=None,
                    help="the commit message")
    args = ap.parse_args()

    written = [os.path.join(ROOT, f) for f in FILES]
    written = [p for p in written if os.path.exists(p)]
    if not written:
        say("   there is no seasonal state to commit")
        return 0

    # a file that is already committed and unchanged is not an error: the
    # point is that the state is IN the repository, not that this run
    # changed it.
    msg = args.message or ("the seasonal: when the new inits turned up")
    rc = commit_files(ROOT, [os.path.relpath(p, ROOT) for p in written], msg)
    if rc != 0:
        return rc

    if args.no_push:
        say("   (not pushed - the caller pushes)")
        return 0

    # the destination gate: the operational site is never reached from
    # here, and the development copy is the only destination.
    url = remote_url(ROOT)
    say("   the remote is %s" % url)
    return push_to(ROOT, SimpleNamespace(prod=False, approved=False))


if __name__ == "__main__":
    sys.exit(main())
