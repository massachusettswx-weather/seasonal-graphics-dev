#!/usr/bin/env bash
# The daily pull: the products that move every day.
#
#     ./tools/daily_refresh.sh
#
# Everything here is read from a PUBLIC source and needs no key and no
# queue, so it can be run by anything, at any time:
#
#   fetch_oisst.py       the observed SST the ENSO plumes are drawn against
#   fetch_enso_noaa.py   the NOAA ENSO index
#   fetch_cfsv2.py       the NOAA CFSv2
#   fetch_sfs.py         the NOAA SFSv1, the seasonal model of our own
#   fetch_polar_core.py  NOAA's CORe reanalysis - the polar cap page's
#                        reanalysis half
#   fetch_polar_gefs.py  the GEFSv12's 35-day extended range - the polar
#                        cap page's forecast half
#
# THE LAST TWO ARE NEW HERE, and they are the reason the polar cap page
# went stale: the GEFSv12 panel was drawn from a run that was a week old
# because NOTHING called the GEFS fetcher.  The fetcher existed and worked;
# it was simply never wired into anything, so the panel could only be
# refreshed by hand.
#
# THE SLOW ONES RUN IN THE BACKGROUND.  The GEFS fetcher downloads 35
# daily leads for 31 members - an hour when the run is new - and the SFS
# takes a few minutes, so this script must not hold a caller up for an
# hour.  They are started detached and their own logs carry the result.
#
# ONCE A DAY, not once a run: the mark file is dated, so a keepalive that
# fires every twenty minutes does the work once and then stops.  The mark
# lives in data/, which a sandbox rebuild takes away - and that is right:
# after a rebuild the data is gone too, so a refresh is what is wanted.
# The mark is REMOVED again if a step failed, so the next run finishes
# the job instead of skipping it.
set -u
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"

export HOME="${HOME:-/workspace/.home}"
export PYTHONPATH="${PYTHONPATH:-/workspace/.home/.local/lib/python3.11/site-packages}"

LOG="${DAILY_LOG:-logs_daily_refresh.log}"
mkdir -p data
MARK="data/.daily_fetch_$(date -u +%Y-%m-%d)"
if [ -f "$MARK" ]; then
    echo "the daily refresh for $(date -u +%Y-%m-%d) has already run"
    exit 0
fi
touch "$MARK"

say() { echo "[$(date -u +%H:%M:%S)] $*" | tee -a "$LOG"; }

# in the foreground: quick, and the site wants them today
say "the daily refresh"
FAILED=0
for f in fetch_oisst.py fetch_enso_noaa.py fetch_cfsv2.py; do
    if [ ! -f "$f" ]; then
        say "  $f is not here - skipped"
        continue
    fi
    say "  $f"
    if ! python3 -u "$f" >> "$LOG" 2>&1; then
        say "  $f FAILED"
        FAILED=1
    fi
done

# in the background: slow, and nothing waits on them
#
# THE GEFS FETCH CAN BE HANDED TO SOMEONE ELSE.  Set SKIP_GEFS=1 and the
# GEFSv12 is not started here: tools/gefs_subs_disseminate.sh owns it,
# because the trigger for publishing is the RUN FINISHING and not the
# pull's start - so the fetch must be in the foreground of the job that
# waits for it.
SLOW="fetch_sfs.py fetch_polar_core.py"
if [ "${SKIP_GEFS:-}" != "1" ]; then
    SLOW="$SLOW fetch_polar_gefs.py"
fi
for f in $SLOW; do
    if [ ! -f "$f" ]; then
        say "  $f is not here - skipped"
        continue
    fi
    say "  $f (in the background)"
    setsid nohup python3 -u "$f" >> "logs_$f.log" 2>&1 < /dev/null &
    sleep 1
done

# THE CORe AT 3-HOURLY RESOLUTION.  The polar section's reanalysis half is
# drawn from it, so the analysis is an INSTANT at the model's own clock
# hour and not a day's mean - that is what makes the handover with the
# forecast a like-for-like comparison.  The pull needs no key and no queue,
# and the cache keeps what it has, so a day's cost is eight stamps.
if [ -f fetch_polar_core_3hourly.py ]; then
    days3=""
    i=0
    while [ $i -lt 45 ]; do
        days3="$days3 $(date -u -d "-$i day" +%Y%m%d)"
        i=$((i+1))
    done
    setsid nohup python3 -u fetch_polar_core_3hourly.py $days3 \
        >> "logs_fetch_polar_core_3hourly.log" 2>&1 < /dev/null &
    sleep 1
fi

# THE EC46 IS PULLED ON THE OWNER'S DAYS: MONDAY, TUESDAY, WEDNESDAY,
# THURSDAY and SATURDAY (30 November 2026).  Not Friday, not Sunday.
# The owner's earlier days were Monday, Thursday and Saturday (22 Nov
# 2026); they are now the five above, and this gate has to match
# tools/ec46_disseminate.sh exactly - a pull that happens on a day the
# publish does not is a wasted download, and a publish on a day the pull
# does not is a night that finds nothing new.
#
# The reason the pull is gated at all is the queue, not the product: the
# extended range runs EVERY day (measured 22 Nov 2026 - the Saturdays and
# the Sundays carry the 46 days too), and each pull asks the store for
# nine chunks, and the account may hold two jobs at once, and the
# seasonal requests want those slots in December.
# The run is the NEWEST one the store has, found by probing for the 46-day
# window, and a run that is already on disk is not asked for again.
EC46_DAYS="${EC46_DAYS:-1 2 3 4 6}"     # date +%u: 1 = Monday ... 6 = Saturday
# THE OWNER'S OWN WEEKDAYS, NOT UTC's.  The nightly job runs at 03:00 UTC,
# which is the PREVIOUS EVENING where the owner is, so a UTC weekday test
# skipped the owner's Thursday entirely (26 November 2026: the job ran at
# 03:00 UTC on Friday and the fetch was refused - the owner's word was that
# the EC46 had to be updated every one of their three days).
EC46_TZ="${EC46_TZ:-America/New_York}"
if [ -f fetch_polar_ec46.py ]; then
    today_u=$(TZ=$EC46_TZ date +%u)
    case " $EC46_DAYS " in
        *" $today_u "*)
            setsid nohup python3 -u fetch_polar_ec46.py \
                >> "logs_fetch_polar_ec46.py.log" 2>&1 < /dev/null &
            sleep 1
            ;;
        *)
            say "  fetch_polar_ec46.py - not one of the EC46 days (Mon/Thu/Sat)"
            ;;
    esac
else
    say "  fetch_polar_ec46.py is not here - skipped"
fi

# ------------------------------------------------------------------
# ECCC's OWN canSIPS - the release of the 1st.
#
# The card follows ECCC's own release, issued on the 1st of the month
# (the members are initialized on the last day of the month and four
# days before that), while the C3S multi-model mean keeps the archive's
# pooled pair, released on the 10th.  The datamart is not reachable from
# every machine, and when it is not, the script says so and the card
# keeps the data it has.
if [ -f fetch_eccc_cansips.py ]; then
    say "  fetch_eccc_cansips.py"
    python3 -u fetch_eccc_cansips.py >> "$LOG" 2>&1 || true
fi

# ------------------------------------------------------------------
# THE RELEASE TIMES OF THE PRODUCTS THAT ARE NOT IN THE C3S ARCHIVE.
#
# The NOAA systems are read straight from NOAA and from NCEP's CPC, and
# each one is released on its own date - the CFSv2's new init turns up
# around the turn of the month (measured: the December 2026 init
# replaced the file on 29 November 2026 at 21:33 UTC) and the SFSv1's
# by the 6th of the month (measured: the November 2026 init was in the
# store on 8 November 2026 at 19:25 UTC).
#
# So they do NOT wait for the C3S's 6th and 10th, and the recorder
# writes down when each new init actually turned up: the next month's
# schedule is planned against the measurement and not against the
# calendar.  The C3S centres' arrival times are recorded by the
# seasonal watcher, which is the one that watches the release window.
if [ -f tools/seasonal_release_times.py ]; then
    python3 -u tools/seasonal_release_times.py --check cfsv2 sfsv1 \
        >> "$LOG" 2>&1 || true
fi

if [ "$FAILED" != "0" ]; then
    rm -f "$MARK"
    say "a step failed - the mark is cleared so the next run finishes the job"
else
    say "the daily refresh is done (the slow fetches are still running)"
fi
