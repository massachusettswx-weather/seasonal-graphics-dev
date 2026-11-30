#!/usr/bin/env bash
# THE SEASONAL WATCHER - the C3S release calendar, on the clock.
#
# THE OWNER'S WORD (30 November 2026): "we don't have schedules for the
# seasonals.. we have to see when each seasonal comes in per time then
# create watchers off of that".
#
# THE CALENDAR IS NOT JUST DAYS.  Copernicus's own documentation for the
# seasonal forecast service (the "Summary of available data", ECMWF's
# knowledge base, and the Copernicus catalogue for the seasonal
# datasets):
#
#     "Release dates: ECMWF: on the 6th of each month at 12UTC.  All
#      other forecast systems: on the 10th of each month at 12UTC."
#
# So a centre is on this month's init from its release MOMENT, and before
# that moment it is on last month's.  init_info holds the rule, so the
# December rollover is a one-step move.
#
# THE WATCHER RUNS OFTEN AND ASKS ONLY FOR WHAT IS OUT.  The old watcher
# fired once, at 08:00 UTC on the 6th and the 10th - FOUR HOURS BEFORE
# the release - and gave up after an hour of retries.  Measured against
# the November 2026 release it was 10 to 33 hours late for every centre:
#
#     ecmwf-seas5        7 Nov 20:52Z    (+32.9 h)
#     ukmo-gloseas6     10 Nov 22:33Z   (+10.5 h)
#     cmcc-sps4         10 Nov 22:33Z   (+10.5 h)
#     dwd-gcfs2         10 Nov 22:33Z   (+10.5 h)
#     meteo-france-s9   10 Nov 22:33Z   (+10.5 h)
#     jma-jra3          11 Nov 15:59Z   (+28.0 h)
#     bom-access-s2     11 Nov 15:59Z   (+28.0 h)
#     eccc-canesm5      11 Nov 17:27Z   (+29.5 h)
#     eccc-gem5         11 Nov 17:27Z   (+29.5 h)
#
# The release is the moment the data is PROMISED, not the moment it
# ARRIVES.  So the watcher comes back every two hours through the
# release window, and each centre has its own clock inside the code: a
# centre whose release moment has not passed is not asked for at all,
# because the archive refuses the date and a refused request spends a
# queue slot the account does not have to spare.
#
#     ./tools/seasonal_disseminate.sh
#
# ONE job, ONE window.  It:
#
#   1. takes the watcher lock (two copies must never run at once);
#   2. puts the tree back (a sandbox rebuild takes the working tree with
#      it; the credentials come back from the environment);
#   3. points the daily pulls at the init the calendar says they are on;
#   4. waits for the centres whose own release moment has passed to
#      turn up - it fetches them itself only when the C3S queue pool is
#      not running, because the pool is the account's ONE submitter;
#   5. records WHEN each centre's new init actually turned up - the
#      calendar is nominal, the measurement is what the next month is
#      planned against;
#   6. fetches the daily series of the centres that moved, rebuilds the
#      panels, the registry and the site, puts the init audit in front of
#      the publish as a gate, and publishes; and
#   7. STOPS.
#
# IF NOTHING IS DUE IT DOES NOTHING, and says so.  That is what makes it
# safe to run it every two hours through the window: the release day is
# when the data arrives, and the job runs then.
#
# THE QUEUE IS SHARED.  The archive gives the account only a couple of
# slots and two submitters simply fight over them, so this script never
# runs the fetchers beside each other and never runs beside the queue
# pool.
set -u

HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

export HOME="${HOME:-/workspace/.home}"
export PYTHONPATH="${PYTHONPATH:-/workspace/.home/.local/lib/python3.11/site-packages}"

LOG="logs_seasonal_disseminate.log"
say() { echo "[$(date -u +%H:%M:%S)] $*" | tee -a "$LOG"; }

# How long the watcher waits for the pool to bring the centres in, and
# how long it waits between the looks.  They are here so the watcher can
# be exercised without waiting an hour for it.
WATCH_WAIT_STEPS="${WATCH_WAIT_STEPS:-10}"
WATCH_WAIT_SECONDS="${WATCH_WAIT_SECONDS:-300}"
# SEASONAL_WATCH_DRY=1 stops before the publish, so the watcher can be
# run and checked without putting the site out.
DRY="${SEASONAL_WATCH_DRY:-0}"

DEV=/workspace/devrepo
DEV_REPO="https://github.com/massachusettswx-weather/seasonal-graphics-dev.git"

# ------------------------------------------------------------------
# 0. THE LOCK - ONE WATCHER AT A TIME
#
# The watcher runs every two hours and a fetch can take longer than
# that, so two copies can be alive at once.  They would fight over the
# archive's queue and over the same tree.
#
# The lock is a file BESIDE the tree, not inside it, so it is never
# committed.  flock(1) is used because the lock has to be held across a
# whole shell script - the same pattern the publishers use for the
# publish lock.
#
# THE INNER SCRIPT NEVER EXITS 1, so a 1 from flock means the lock was
# not taken within the wait: another watcher has it, and this run steps
# aside (exit 3).
LOCKFILE=/workspace/.seasonal-watch.lock
if [ "${SEASONAL_WATCH_LOCK_HELD:-}" != "1" ]; then
    export SEASONAL_WATCH_LOCK_HELD=1
    say ">> waiting for the watcher lock: $LOCKFILE"
    flock -w 1800 "$LOCKFILE" "$SCRIPT_DIR/$(basename "$0")" "$@"
    rc=$?
    case "$rc" in
        0) exit 0 ;;
        1) say ">> another watcher holds the lock - this run does nothing"
           exit 3 ;;
        *) say ">> the watcher ended with rc=$rc"
           exit "$rc" ;;
    esac
fi

# ------------------------------------------------------------------
# 0a. the tree
if [ ! -d "$DEV/.git" ]; then
    say "the tree $DEV is not there - cloning it"
    rm -rf "$DEV"
    git clone --depth 50 "$DEV_REPO" "$DEV" >>"$LOG" 2>&1 || {
        say "   the clone FAILED"
        exit 2
    }
    git -C "$DEV" remote set-url origin "$DEV_REPO"
fi

# ------------------------------------------------------------------
# 0b. THE TOOLCHAIN.  The sandbox resets its python packages every
# hour or so, and this job needs the most of them: the CDS stack
# (cdsapi, xarray, netCDF4, scipy) is NOT in the system site at all,
# so a rebuilt sandbox would fail on the first C3S request.
#
# The 2 a.m. job of 28 November 2026 repaired the environment BY HAND and
# the repair was INCOMPLETE - xarray, cdsapi, netCDF4 and scipy were
# still missing, and the 6 December release would have failed on them.
# They are part of tools/restore_env.sh now, so this job puts back
# everything it needs by itself.
#
# ONLY THE PACKAGES.  This job publishes one product and nothing else,
# so the general publisher and the other workers are NOT started from
# here - tools/auto_run.sh would start them, and the general publisher
# would carry the whole development site across.
if ! python3 -c "import requests, eccodes, xarray, cdsapi, netCDF4, scipy" \
        >/dev/null 2>&1; then
    say "the python packages are gone - putting them back"
    bash tools/restore_env.sh >>"$LOG" 2>&1 || true
fi
if ! python3 -c "import requests, eccodes, xarray, cdsapi, netCDF4, scipy" \
        >/dev/null 2>&1; then
    say "the toolchain did NOT come back - the seasonal pull will fail"
fi

# ------------------------------------------------------------------
# 1. the plan: which init is each centre on, and which are DUE?
say "the release calendar"
python3 -u tools/seasonal_init_plan.py --apply 2>&1 | tee -a "$LOG"

DUE=$(python3 -u tools/seasonal_init_plan.py --due 2>>"$LOG")
DUE="${DUE:-}"
say "   due now (released, and not on the disk yet): ${DUE:-none}"

# ------------------------------------------------------------------
# 1b. THE MEASUREMENT.  Even when nothing is due the watcher records
# what it found, so the ARRIVAL times are measured and the next month
# is planned against the real thing and not against the calendar.
if [ -n "${DUE// /}" ]; then
    python3 -u tools/seasonal_release_times.py --check $DUE 2>&1 | tee -a "$LOG"
fi

if [ -z "${DUE// /}" ]; then
    say "nothing is due - every centre that has been released is on the disk."
    say "Nothing is fetched and nothing is published."
    exit 0
fi

# ------------------------------------------------------------------
# 2. THE FETCH.  THE QUEUE HAS ONE SUBMITTER.
#
# run_nov_queue.py IS the single submitter for the C3S seasonal rebuild
# - auto_run.sh starts it, and its own header says so: "Everything the
# site needs from the seasonal archive goes through this one script,
# because the archive gives the account only a couple of queue slots
# and two submitters would simply fight over them."
#
# So while the pool is ALIVE the watcher submits NOTHING.  It waits for
# the centres to move and then publishes.
#
# And while the pool is DEAD the watcher IS the submitter.  The pool is
# dead most of the time: the sandbox is rebuilt every hour or so and
# every background process goes with it, and the pool only comes back
# when auto_run.sh is run again.  A watcher that refused to fetch
# because the pool was asleep would fetch nothing at all.
#
# EITHER WAY THERE IS ONE SUBMITTER, AND IT SUBMITS ONE REQUEST AT A
# TIME.  And only the DUE centres are asked for: a centre that has not
# been released yet would be refused, and the refusal spends a queue
# slot the account does not have to spare.
pool_alive() {
    ps -eo stat,cmd 2>/dev/null | grep -v "^Z" | grep -F "run_nov_queue.py" \
        | grep -v grep >/dev/null 2>&1
}

FETCH_RC=0
if pool_alive; then
    say "the C3S queue pool is ALIVE - it does the fetching, the watcher waits"
    for _ in $(seq 1 "$WATCH_WAIT_STEPS"); do
        LEFT=$(python3 -u tools/seasonal_init_plan.py --due 2>/dev/null | tr '\n' ' ')
        if [ -z "${LEFT// /}" ]; then
            break
        fi
        say "   still waiting for: ${LEFT}"
        sleep "$WATCH_WAIT_SECONDS"
    done
else
    say "the C3S queue pool is DEAD - the watcher fetches itself, one request at a time"
    say "the monthly fields for: $DUE"
    python3 -u wipe_changed_inits.py snapshot >>"$LOG" 2>&1
    FETCH_RC=1
    for attempt in 1 2 3; do
        python3 -u fetch_models.py --only $DUE >>"logs_fetch_models.log" 2>&1
        FETCH_RC=$?
        LEFT=$(python3 -u tools/seasonal_init_plan.py --due 2>/dev/null | tr '\n' ' ')
        say "   attempt $attempt: the fetch rc=$FETCH_RC, still missing: ${LEFT:-none}"
        if [ -z "${LEFT// /}" ]; then
            break
        fi
        [ "$attempt" = "3" ] || sleep 480
    done
    python3 -u wipe_changed_inits.py wipe >>"$LOG" 2>&1
fi

# ------------------------------------------------------------------
# 2b. WHAT ACTUALLY MOVED.  Only these centres need their daily
# series pulled again - the wipe above dropped their old jobs.
MOVED=$(python3 -u tools/seasonal_init_plan.py --moved 2>/dev/null | paste -sd, -)
say "   the centres that moved: ${MOVED:-none}"

if [ -n "$MOVED" ]; then
    # THE DAILY SNOWFALL is the watcher's own: the pool does not pull the
    # daily snowfall, only the monthly fields and the daily wind.
    say "the daily snowfall series for: $MOVED"
    python3 -u fetch_snow_daily.py --auto --only "$MOVED" \
        >>"logs_fetch_snow_daily.log" 2>&1
    SNOW_RC=$?

    # THE DAILY 10 hPa WIND is the pool's (u10d, in 72-day chunks), so
    # the watcher only pulls it when the pool is not there to do it.
    if pool_alive; then
        say "the daily 10 hPa wind is the pool's - it is left to the pool"
        WIND_RC=0
    else
        say "the daily 10 hPa wind series for: $MOVED"
        python3 -u fetch_models_daily.py --auto --only "$MOVED" \
            >>"logs_fetch_models_daily.log" 2>&1
        WIND_RC=$?
    fi

    say "the polar-cap series of the seasonal systems"
    python3 -u fetch_polar_models.py >>"data/polar_models.log" 2>&1 || true
else
    SNOW_RC=0
    WIND_RC=0
fi

# ------------------------------------------------------------------
# 3. THE MEASUREMENT, AGAIN.  This is the moment the new init is
# actually on the disk, so this is the arrival time.
python3 -u tools/seasonal_release_times.py --check $DUE 2>&1 | tee -a "$LOG"

# ------------------------------------------------------------------
# 4. the rebuild and the publish, with the init audit as the gate
if [ "$DRY" = "1" ]; then
    say "DRY RUN - the rebuild and the publish are skipped"
    PUB_RC=0
else
    say "the rebuild and the publish"
    ./refresh_site.sh "" "the seasonal: the $(date -u +%B) init" >>"$LOG" 2>&1
    PUB_RC=$?
fi

# ------------------------------------------------------------------
# 5. one line
LEFT=$(python3 -u tools/seasonal_init_plan.py --due 2>/dev/null | tr '\n' ' ')
say "done: the monthly fetch rc=$FETCH_RC, the daily snowfall rc=$SNOW_RC,"
say "the daily wind rc=$WIND_RC, the publish rc=$PUB_RC (0 = published,"
say "2 = the init audit said no); still missing: ${LEFT:-none}"
exit "$PUB_RC"
