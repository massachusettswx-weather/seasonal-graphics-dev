#!/usr/bin/env bash
# The EC46's own DISSEMINATION - the owner's 20:00-22:00 UTC window.
#
# ONE job, ONE window, ONE product:
#
#   1. put the trees back (a sandbox rebuild takes the working tree with
#      it; the credentials come back from the environment);
#   2. pull the newest EC46 run the store has - every day, because the
#      archive holds one every day - in the FOREGROUND, so that "the run
#      has arrived" is an answer and not a hope;
#   3. draw the EC46's polar-cap charts from it;
#   4. publish them: the development copy and the operational site;
#   5. put the run that was just replaced into the archive; and
#   6. and then STOP.
#
# WHY IT IS ITS OWN JOB AND NOT PART OF THE NIGHTLY GEFVSv12 ONE.  The
# owner asked for it on 27 November 2026: the EC46's run is wanted
# between 20:00 and 22:00 UTC, and the GEFSv12's cycle between 03:00
# and 04:00 UTC.  Two windows, two jobs, and nothing runs outside them.
# They never overlap, so there is never a second submitter.
#
# THE EPS IS NOT HERE ANY MORE.  It was, until 27 November 2026, and the
# owner gave it windows of its own: the 00Z cycle between 07:00 and 08:30
# UTC and the 12Z cycle between 19:00 and 20:30 UTC.  It has its own
# script (tools/eps_disseminate.sh) and its own two jobs.
#
#     ./tools/ec46_disseminate.sh
#
# The EC46's fetch resumes from data/polar_ec46_jobs.json and the series
# itself lives in data/polar_ec46_z.json - both are in git, so a rebuild
# does not pull the run again.
set -u

HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"

export HOME="${HOME:-/workspace/.home}"
export PYTHONPATH="${PYTHONPATH:-/workspace/.home/.local/lib/python3.11/site-packages}"

LOG="logs_ec46_disseminate.log"
say() { echo "[$(date -u +%H:%M:%S)] $*" | tee -a "$LOG"; }

DEV=/workspace/devrepo
LIVE=/workspace/repo
DEV_REPO="https://github.com/massachusettswx-weather/seasonal-graphics-dev.git"
LIVE_REPO="https://github.com/massachusettswx-weather/seasonal-graphics.git"

# THE EC46's days: EVERY DAY.  The owner's own days were Monday, Thursday
# and Saturday (22 November 2026), chosen because the extended range was
# thought to run on Mondays and Thursdays.  It does not: measured 22 November
# 2026, every run from 10 to 21 November served the 46-day window, the
# Saturdays and the Sundays included - the archive holds a run every day.
#
# And the archive holds it LATE: about 27 hours after its date (the
# 2026-11-26 run was in the store at 03:15 UTC on the 27th).  So a pull on
# three days a week left the site two, three, sometimes four days behind -
# the owner's word on 26 November 2026: "why don't I see the newly updated
# EC46 from today".  A pull every night at 21:00 UTC takes the run the
# moment it lands.
#
# The pull is cheap when there is nothing new: the fetch does not ask the
# archive for a run that is already on disk, and the publisher refuses a
# target that already carries the section.
# THE OWNER'S DAYS FOR THE EC46 (30 November 2026): MONDAY, TUESDAY,
# WEDNESDAY, THURSDAY and SATURDAY - not Friday and not Sunday.
# date +%u: 1 = Monday ... 6 = Saturday, 7 = Sunday.
#
# This supersedes the widening of 29 November 2026, when the gate was set
# to all seven days because the archive turned out to hold a run every day.
# The archive holding a run every day is not the same thing as the SITE
# showing one every day: the owner's word is "our EC46 is supposed to be
# only showing Monday-Thursday and Saturday updates".
EC46_DAYS="${EC46_DAYS:-1 2 3 4 6}"
EC46_TZ="${EC46_TZ:-America/New_York}"

# ------------------------------------------------------------------
# 0. the trees
for pair in "$DEV:$DEV_REPO" "$LIVE:$LIVE_REPO"; do
    dir="${pair%%:*}"; url="${pair#*:}"
    if [ ! -d "$dir/.git" ]; then
        say "the tree $dir is not there - cloning it"
        rm -rf "$dir"
        git clone --depth 50 "$url" "$dir" >>"$LOG" 2>&1 || {
            say "   the clone of $dir FAILED"
            exit 2
        }
        git -C "$dir" remote set-url origin "$url"
    fi
done

# ------------------------------------------------------------------
# 0b. THE CREDENTIALS.
#
# They are deliberately kept OUT of git (.cdsapirc and data/.github_token
# are gitignored), so a sandbox rebuild takes them with it - and then the
# fetch cannot ask the store anything ("there is no .cdsapirc here, so
# there is no key to ask the store with") and the push cannot reach the
# repository.  The packages below are put back for the same reason; the
# credentials were not, and a rebuilt sandbox therefore produced a night
# that fetched nothing and published nothing (30 November 2026).
#
# The encrypted secret store survives the rebuild, so they are written
# back out of the environment.  This writes files and asks the store
# whether the key is still accepted - it publishes nothing.
if [ ! -f ".cdsapirc" ] || [ ! -f "data/.github_token" ]; then
    say "the credentials are gone - putting them back"
    bash tools/restore_secrets.sh >>"$LOG" 2>&1 || true
    if [ ! -f ".cdsapirc" ]; then
        say "   the credentials did NOT come back - the pull cannot run"
    fi
fi

# ------------------------------------------------------------------
# 1. is today one of the EC46's days?  (all of them, unless the caller
#    says otherwise)
today_u=$(TZ=$EC46_TZ date +%u)
case " $EC46_DAYS " in
    *" $today_u "*)
        say "today is the owner's day $today_u ($EC46_TZ) - the pull runs"
        ;;
    *)
        say "today is day $today_u - not one of the EC46 days ($EC46_DAYS)."
        say "Nothing is fetched and nothing is published."
        exit 0
        ;;
esac

# ------------------------------------------------------------------
# 1b. THE TOOLCHAIN.  The sandbox resets its python packages every
# hour or so, and `requests` and `eccodes` go with them - which kills
# the fetch without saying why.  The user site survives the reset, so
# the packages are put back there.
#
# ONLY THE PACKAGES.  This job publishes ONE product and nothing else,
# so the general publisher and the other workers are NOT started from
# here - tools/auto_run.sh would start them, and the general publisher
# would carry the whole development site across.
if ! python3 -c "import requests, eccodes" >/dev/null 2>&1; then
    say "the python packages are gone - putting them back"
    bash tools/restore_env.sh >>"$LOG" 2>&1 || true
fi
if ! python3 -c "import requests, eccodes" >/dev/null 2>&1; then
    say "the toolchain did NOT come back - the pull will fail"
fi

# ------------------------------------------------------------------
# 2. THE EC46's run, in the foreground
say "the EC46's run"
python3 -u fetch_polar_ec46.py >>"logs_fetch_polar_ec46.py.log" 2>&1
FETCH_RC=$?

# ------------------------------------------------------------------
# 3b. the series: is the run complete?  The narrow path refuses a series
# that is short of its 45 days, so an unfinished pull publishes nothing.
# WHAT THE STORE HAS is said as well: the archive holds a run about two
# days late, so most nights the newest run the store has is one the site
# already carries, and that is a normal night, not a failure.
python3 - <<'PY' >>"$LOG" 2>&1
import json
try:
    d = json.load(open("data/polar_ec46_z.json")).get("ec46") or {}
    print("   the series: the run %s, %d days, %s members"
          % (d.get("run"), len(d.get("times") or []), d.get("members")))
except Exception as e:
    print("   the series could not be read: %s" % e)
try:
    s = json.load(open("data/polar_ec46_status.json"))
    print("   the newest run in the store: %s (checked %s)"
          % (s.get("newest_in_store"), s.get("checked")))
except Exception:
    pass
PY

# ------------------------------------------------------------------
# 4. the charts and the publication - the narrow path, to both copies
say "the charts"
python3 -u plot_polar_cap.py ec46 "ECMWF EC46" >>"$LOG" 2>&1 || true
python3 -u plot_polar_sectors.py ec46 "ECMWF EC46" >>"$LOG" 2>&1 || true
for f in polar_cap_ec46.png polar_sectors_ec46.png; do
    if [ -f "output/polar_cap/$f" ]; then
        cp -f "output/polar_cap/$f" "docs/assets/polar/$f"
    fi
done

say "the publication"
python3 -u tools/publish_polar_ec46.py --repo "$DEV" --apply --push >>"$LOG" 2>&1
DEV_RC=$?
python3 -u tools/publish_polar_ec46.py --repo "$LIVE" --apply --push --prod --approved >>"$LOG" 2>&1
LIVE_RC=$?

# ------------------------------------------------------------------
# 4b. THE ARCHIVE.  The owner's word (27 November 2026): when each run of
# our models is posted, the one before it goes into the archive, and a
# week is kept.  The archive is built from the git history, so it runs
# AFTER the publication - the run that was just replaced is in the history
# by then.
say "the archive"
python3 -u tools/build_polar_archive.py --repo "$DEV" >>"$LOG" 2>&1 || true
python3 -u tools/publish_polar_archive.py --repo "$DEV" --apply --push >>"$LOG" 2>&1 || true
python3 -u tools/publish_polar_archive.py --repo "$LIVE" --apply --push --prod --approved >>"$LOG" 2>&1 || true

# ------------------------------------------------------------------
# 5. THE EC46's SNOWFALL, FOR THE SAME RUN, AND THE MAP.
#
# The interactive map carries the run's snowfall and its 5-day and 7-day
# anomalies, and it has to be on the SAME run as the polar section above:
# two halves of the same product on two different days is the thing this
# house checks for.  The fetch reads the run from the polar SERIES - the
# series the charts are drawn from - so the two cannot drift apart.
#
# IT COMES AFTER THE PUBLICATION, ON PURPOSE.  The owner's window is
# 20:00-22:00 UTC, and the polar section is what the window is for.  The
# snowfall of a run is a quarter of an hour of the store's queue, and the
# map is a development-copy feature: so the section goes out first, inside
# the window, and the map follows an hour or so behind it.
#
# It is not fatal if any of it fails: the map keeps the run it has, and
# the polar section - the owner's own window - goes out all the same.
say "the EC46's snowfall"
python3 -u fetch_ec46_snow.py >>"logs_fetch_ec46_snow.log" 2>&1
SNOW_RC=$?
MAP_RC=0
if [ "$SNOW_RC" = "0" ]; then
    say "   the snowfall is on disk - exporting the map"
    python3 -u export_ec46_map.py >>"$LOG" 2>&1 || true
    # the map goes to the DEVELOPMENT COPY only: the maps are a
    # development-copy feature, and the operational build takes them out
    # again.  --force because the section itself is already published by
    # the time the map is ready, and the map's own files still have to go
    # up.
    python3 -u tools/publish_polar_ec46.py --repo "$DEV" --apply --push \
        --force >>"$LOG" 2>&1
    MAP_RC=$?
    say "   the map's publication rc=$MAP_RC"
else
    say "   the snowfall fetch did not finish (rc=$SNOW_RC) - the map keeps"
    say "   the run it has"
fi

# ------------------------------------------------------------------
# 6. one line
say "done: the fetch rc=$FETCH_RC; the development copy rc=$DEV_RC, the"
say "operational site rc=$LIVE_RC (0 = published, 2 = nothing to publish,"
say "3 = the push failed, 4 = the site already carries the newest run the"
say "store has - the archive holds a run about two days late, so that is a"
say "normal night); the map rc=$MAP_RC (0 = published)"
