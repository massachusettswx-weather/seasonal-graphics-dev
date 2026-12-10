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
# 0d. THE RESULTS THAT ARE ALREADY ON THE ARCHIVE ARE TAKEN BACK.
#
# The sandbox is rebuilt every hour or so and it takes the working
# tree's data with it - and a request that was made just before a
# rebuild has its RESULT waiting on the archive, which can be
# downloaded again without a queue slot.  The queue is slow and shared
# with every other user, so a result that is already paid for is not
# asked for twice.
#
# It asks for NOTHING (--no-request): the re-submission belongs to the
# fetch below, which knows which init a centre is really on.
say "the results that are already on the archive"
python3 -u tools/recover_jobs.py --no-request >>"$LOG" 2>&1 || true

# ------------------------------------------------------------------
# 0c. THE SNAPSHOT - THE INITS AS THEY ARE BEFORE THE FETCH.
#
# The watcher has to know WHICH CENTRES MOVED, because a centre whose
# monthly fields are on the new init while its daily series is still on
# the old one is two months in one chart, and its daily series has to
# be pulled again.
#
# The obvious test does not work: "the recorded init against the newest
# one" is empty the moment the fetch succeeds, because the fetch is what
# records it.  So the watcher used to pull the daily series of NO
# centre, and every centre that moved kept its old daily series - and
# the audit cannot see that, because to the audit the monthly fields and
# the daily series are the same product.
#
# The record of what the inits were BEFORE the fetch is the snapshot.
say "the snapshot"
python3 -u tools/seasonal_snapshot.py --take 2>&1 | tee -a "$LOG"

# ------------------------------------------------------------------
# 1. the plan: which init is each centre on, and which are DUE?
# ------------------------------------------------------------------
# 0e. IS THE QUEUE POOL ALIVE?
#
# The pool (run_nov_queue.py) is the account's ONE submitter for the
# seasonal rebuild, and the archive gives the account only a couple of
# slots.  Two submitters simply fight over them - the second one's jobs
# come back "rejected" and the slot is wasted - so everything this
# watcher asks for is asked for ONLY when the pool is not there to do it.
#
# The question is asked here, before the first branch that needs it.
pool_alive() {
    ps -eo stat,cmd 2>/dev/null | grep -v "^Z" | grep -F "run_nov_queue.py" \
        | grep -v grep >/dev/null 2>&1
}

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
    # ------------------------------------------------------------------
    # 1c. THE DAILY BUILD.
    #
    # Nothing seasonal is due, but the site still has to be current: the
    # panels, the interactive map, the ENSO plumes, the 10 hPa panels
    # and the ECMWF's own polar-cap section are drawn by the general
    # build, and the observed SST the plumes are drawn against moves
    # every day.
    #
    # THAT BUILD HAD NO CLOCK.  It was a keepalive - a loop that watched
    # the data - and the sandbox is rebuilt every hour and takes every
    # process with it, so there was no publisher and the site went six
    # days stale without anything failing.  It runs here now, once a
    # day, and the mark file stops it running on the other passes.
    BUILD_MARK="data/.daily_build_$(date -u +%Y-%m-%d)"
    if [ -f "$BUILD_MARK" ]; then
        say "the daily build has already run today."
    else
        say "the daily build"
        touch "$BUILD_MARK"
        ONCE=1 ./auto_publish.sh >>"$LOG" 2>&1
        BUILD_RC=$?
        say "   the daily build rc=$BUILD_RC"
    fi
    # ------------------------------------------------------------------
    # 1d. THE 500 mb CLUSTERS' FIELDS.
    #
    # The scenarios of the 500 mb clusters are drawn from the members'
    # own 500 mb height and the model's own hindcast climate, and both
    # come from the archive - so they are asked for here, when the pool
    # is not there to ask for them.  The puller asks for one centre at a
    # time and skips the ones it already has, so this costs nothing on
    # the passes where it is already done.
    if ! pool_alive; then
        say "the 500 mb clusters' fields"
        python3 -u tools/fetch_500mb.py --leads 3 >>"logs_fetch_500mb.log" 2>&1 || true
    fi
    say "Nothing is fetched."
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
# 2a. THE 500 mb CLUSTERS' FIELDS.
#
# The scenarios of the 500 mb clusters need the members' own 500 mb
# height and the model's own hindcast climate, and both are on the
# archive.  They are asked for AFTER the rollover's own requests: the
# rollover is the site's critical path and it has the first claim on the
# queue's slots, and the puller asks for one centre at a time.
#
# While the pool is ALIVE this watcher submits nothing at all.
if ! pool_alive; then
    say "the 500 mb clusters' fields"
    python3 -u tools/fetch_500mb.py --leads 3 >>"logs_fetch_500mb.log" 2>&1 || true
fi

# ------------------------------------------------------------------
# 2b. WHAT ACTUALLY MOVED, AND WHAT IS OUT OF STEP.
#
# The centres whose init moved need their daily series pulled again: the
# daily series and the monthly fields are ONE forecast, and a card that
# carries the new monthly fields and the old daily series is two months
# in one chart.
#
# And the centres whose daily series is on an OLDER init than their
# monthly data - the half-old product.  The audit cannot see that (to
# the audit both are the same product), so the watcher looks for it here.
MOVED=$(python3 -u tools/seasonal_init_plan.py --moved 2>/dev/null | paste -sd, -)
STALE=$(python3 -u tools/seasonal_init_plan.py --daily-due 2>/dev/null | paste -sd, -)
PULL=$(printf '%s\n%s\n' "$MOVED" "$STALE" | tr ',' '\n' | sed '/^$/d' \
       | sort -u | paste -sd, -)
say "   the centres that moved: ${MOVED:-none}"
say "   the daily series that is out of step: ${STALE:-none}"

if [ -n "$PULL" ]; then
    # THE DAILY SNOWFALL is the watcher's own: the pool does not pull the
    # daily snowfall, only the monthly fields and the daily wind.
    say "the daily snowfall series for: $PULL"
    python3 -u fetch_snow_daily.py --auto --only "$PULL" \
        >>"logs_fetch_snow_daily.log" 2>&1
    SNOW_RC=$?

    # THE DAILY 10 hPa WIND is the pool's (u10d, in 72-day chunks), so
    # the watcher only pulls it when the pool is not there to do it.
    if pool_alive; then
        say "the daily 10 hPa wind is the pool's - it is left to the pool"
        WIND_RC=0
    else
        say "the daily 10 hPa wind series for: $PULL"
        python3 -u fetch_models_daily.py --auto --only "$PULL" \
            >>"logs_fetch_models_daily.log" 2>&1
        WIND_RC=$?
    fi

    # ------------------------------------------------------------------
    # THE ECMWF'S OWN DAILY SERIES.
    #
    # The SPV chart's data is the SEAS5 SUBDAILY product -
    # data/seas5_<init>_daily.npz - and it is the one daily series that
    # is COMMITTED, so it is the one whose staleness can be seen.  The
    # panel is drawn with the MODEL's init on the time axis and this
    # series for the data, so a stale one carries the new run's dates
    # over the old run's values, and only a line in the log says so.
    #
    # The pull is a big one - 215 daily leads for 51 members - and the
    # npz it writes is what the chart reads, so the npz is kept and the
    # GRIB behind it is only fetched when the npz is not there.
    if printf '%s' ",$PULL," | grep -q ",ecmwf-seas5,"; then
        SEAS5_INIT=$(python3 -c \
            "import sys;sys.path.insert(0,'.');import init_info;print(init_info.newest_init('ecmwf-seas5'))" \
            2>>"$LOG")
        SEAS5_Y="${SEAS5_INIT%%-*}"
        SEAS5_M="${SEAS5_INIT##*-}"
        say "the SEAS5 daily 12Z series for $SEAS5_INIT"
        python3 -u fetch_seas5_daily.py --year "$SEAS5_Y" --month "$SEAS5_M" \
            --day 01 >>"logs_fetch_seas5_daily.log" 2>&1
        SEAS5_RC=$?
    else
        SEAS5_RC=0
    fi

    say "the polar-cap series of the seasonal systems"
    python3 -u fetch_polar_models.py >>"data/polar_models.log" 2>&1 || true

    # THE MODEL'S OWN CLIMATE FOR THE POLAR SECTION.
    #
    # The section is measured against the SEAS5's own hindcast climate,
    # and that climate belongs to an INIT: the monthly product for the
    # init itself, the init before it (the anchor for the first days of
    # the chart) and the model's own past runs of the same calendar month
    # (lead months 7-8, which the monthly product does not publish).  The
    # set is kept by init, so a new init needs its own set - and another
    # init's set must not be used for it.
    say "the model's own climate for the polar section"
    python3 -u tools/ensure_polar_clim.py >>"$LOG" 2>&1 || true
else
    SNOW_RC=0
    WIND_RC=0
    SEAS5_RC=0
fi

# ------------------------------------------------------------------
# 2c. SETTLE THE CENTRES THAT ARE IN STEP.
#
# The snapshot is the record of what moved.  A centre whose daily series
# is now on the same init as its monthly data is finished, and the
# snapshot moves on to the new init - so the next run does not pull it
# all over again.  A centre whose pull FAILED keeps its old value, so
# the next run tries it again.
python3 -u tools/seasonal_snapshot.py --settle-done 2>&1 | tee -a "$LOG"

# ------------------------------------------------------------------
# 3. THE MEASUREMENT, AGAIN.  This is the moment the new init is
# actually on the disk, so this is the arrival time.
python3 -u tools/seasonal_release_times.py --check $DUE 2>&1 | tee -a "$LOG"

# ------------------------------------------------------------------
# 3a. THE MEASUREMENT IS COMMITTED ON ITS OWN.
#
# The arrival times are a measurement and not part of the site: the
# calendar says when a centre's new init should turn up, the measurement
# says when it actually did, and the difference is what the next month's
# watcher window is planned against.
#
# It used to be committed with the site, and the publish gate sits in
# front of that commit - so during a rollover, when the gate says no
# because the C3S centres are on two inits at once, the measurement was
# never committed and every sandbox rebuild threw it away.  A real
# arrival of +4 h after the release was about to be recorded, over and
# over, as an arrival a day late.
#
# The commit is NARROW: only the measurement and the snapshot, never a
# `git add -A` - because a `git add -A` in a tree where the build has
# just drawn a mixed-init panel would put that panel on the site.
say "the arrival times, committed on their own"
python3 -u tools/seasonal_state_commit.py 2>&1 | tee -a "$LOG"
STATE_RC=${PIPESTATUS[0]:-0}

# ------------------------------------------------------------------
# 4. THE RENDER.  THE PANELS, THE MAP AND THE PLUMES.
#
# THE SITE IS NOT A SET OF NUMBERS WITH A LABEL ON IT.  The panels are
# PNGs, the map is a set of rasters, and the two are two renderings of
# ONE forecast - so a new init has to be rendered into both, or the site
# shows a card whose picture is a month older than its caption.
#
# The watcher used to rebuild only the SITE (refresh_site.sh), which
# leaves the panels, the map and the plumes exactly as they were - so
# the seasonal rollover could never have landed on its own, and it was
# done by hand in November.  These are the same steps the general
# publisher runs, in the same order.
#
# THE PLUMES FOLLOW THE INIT.  The ENSO plume of a centre is drawn from
# its own SST, and a centre whose SST has been replaced needs its plume
# rebuilt - otherwise the card would keep the old init's indices under
# the new init's label.
say "the ENSO plumes of the centres whose SST is on disk"
for tag in ecmwf-seas5 ukmo-gloseas6 meteo-france-s9 cmcc-sps4 \
           dwd-gcfs2 eccc-gem5 eccc-canesm5 jma-jra3 bom-access-s2; do
    if [ -f "data/models/$tag/sst_monthly.grib" ]; then
        python3 -u build_enso_json.py "$tag" >>"$LOG" 2>&1 || true
    fi
done

say "the ECCC's pooled canSIPS ensemble"
python3 -u build_cansips.py >>"$LOG" 2>&1 || true

# THE ECMWF'S FIELD IS CARRIED OVER INTO THE MAP.  The map's exporter
# reads the reduced product, and the reduction is done from the GRIB the
# fetch has just written when the reduced product for this init is not
# there yet.
say "the ECMWF's field, carried over to the map"
python3 -u tools/carry_over_seas5.py --force >>"$LOG" 2>&1 || true

say "the seasonal panels"
python3 -u plot_snow_models.py --unit snow >>"$LOG" 2>&1 || true

# ------------------------------------------------------------------
# 4a. THE 500 mb SCENARIOS.
#
# The members of every C3S centre, split into two scenarios by the
# pattern of their 500 mb height, drawn on the house map: the ensemble
# mean and the two camps.  The fields come from the pull above, so this
# draws them as soon as they are on the disk.
say "the 500 mb scenarios of the C3S centres"
python3 -u tools/plot_c3s_clusters.py >>"$LOG" 2>&1 || true

say "the interactive map"
python3 -u export_snow_map.py >>"$LOG" 2>&1 || true

say "the multi-model mean"
python3 -u plot_snow_multi.py >>"$LOG" 2>&1 || true
python3 -u plot_snow_multi_anom.py >>"$LOG" 2>&1 || true

say "the ENSO plumes"
python3 -u plot_enso.py >>"$LOG" 2>&1 || true

# ------------------------------------------------------------------
# 5. the rebuild and the publish, with the init audit as the gate
if [ "$DRY" = "1" ]; then
    say "DRY RUN - the rebuild and the publish are skipped"
    PUB_RC=0
else
    say "the rebuild and the publish"
    # THE SOURCE IS PUT IN LINE WITH THE REMOTE BEFORE THE SITE IS
    # RENDERED.  This watcher can run for hours, and the tree it works
    # in can be that old - so the site would be rendered from a copy of
    # the pipeline that the remote has already moved on from, and the
    # build would put the old names and the old tools on the site.
    # A copy that is NEWER is kept, so a change this run has made is
    # not thrown away.
    git fetch origin main >>"$LOG" 2>&1 || true
    python3 -u tools/sync_source.py origin/main >>"$LOG" 2>&1 || true
    ./refresh_site.sh "" "the seasonal: the $(date -u +%B) init" >>"$LOG" 2>&1
    PUB_RC=$?
fi

# ------------------------------------------------------------------
# 5b. THE OPERATIONAL SITE, WHEN THE C3S GUIDANCE IS ALL IN.
#
# THE OWNER'S WORD (9 December 2026): "After 12/10, we will reopen ops
# site once all C3S guidance comes in then."
#
# The reopening is one script and it carries its own condition: every
# member of the C3S mean on the new init, the mean drawn from that
# complete set, and the init audit saying yes.  Until then it says so
# and changes nothing - so this line is safe on every run of the
# watcher, including the ones before the 10th.
#
# The script lifts the mark, makes the operational repository public
# again, switches its Pages site back on and publishes there once.
say "the operational site, if the C3S guidance is all in"
python3 -u tools/reopen_ops.py 2>&1 | tee -a "$LOG"
OPS_RC=${PIPESTATUS[0]:-0}

# ------------------------------------------------------------------
# 6. one line
LEFT=$(python3 -u tools/seasonal_init_plan.py --due 2>/dev/null | tr '\n' ' ')
say "done: the monthly fetch rc=$FETCH_RC, the daily snowfall rc=$SNOW_RC,"
say "the daily wind rc=$WIND_RC, the SEAS5 daily rc=$SEAS5_RC,"
say "the state commit rc=$STATE_RC, the publish rc=$PUB_RC (0 = published,"
say "2 = the init audit said no), the operational site rc=$OPS_RC;"
say "still missing: ${LEFT:-none}"
exit "$PUB_RC"
