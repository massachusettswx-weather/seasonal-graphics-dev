#!/bin/bash
# ---------------------------------------------------------------------------
# Publish the site whenever new data lands.
#
# The CDS queue is slow - a request can take hours - so the site should not
# wait for a human to notice that a file arrived.  This watches the model's
# data directory and, when anything changes, rebuilds the graphics and the
# pages and pushes them.
#
#     ./auto_publish.sh <github-token>
#
# It only acts when the INPUT DATA has changed, so it does not push on every
# poll, and it does not publish a build that changed nothing.
# ---------------------------------------------------------------------------
set -u
cd "$(dirname "$0")"

# THE BUILD TARGET.  The publisher pushes to the DEVELOPMENT repository, so
# everything it builds has to be the DEVELOPMENT site - otherwise the dev
# copy would carry the operational addresses in its links and its header.
# (The push script rebuilds for its own target as well, but a build that is
# committed with no working token never reaches the push, and an
# operational build committed to the dev repository is a stale copy of the
# live site on the dev address.)
export SITE_DEV=1
export SITE_URL="https://massachusettswx-weather.github.io/seasonal-graphics-dev/"
export SITE_REPO_URL="https://github.com/massachusettswx-weather/seasonal-graphics-dev"
export HOME="${HOME:-/workspace/.home}"
export PYTHONPATH="${PYTHONPATH:-/workspace/.home/.local/lib/python3.11/site-packages}"
# The token lives in data/.github_token with mode 600, not on the command
# line, so it is never visible in the process list.  It is passed as the
# first argument for compatibility and written into the file.
TOKFILE="data/.github_token"
if [ -n "${1:-}" ]; then
    mkdir -p data
    printf '%s' "$1" > "$TOKFILE"
    chmod 600 "$TOKFILE"
fi
TOK="$(cat "$TOKFILE" 2>/dev/null || true)"
WATCH="data/models"

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

# the fingerprint of the input data: every model file, with its size and
# modification time
fingerprint() {
    find "$WATCH" -type f \( -name '*.grib' -o -name '*.npz' -o -name '*.nc' \
         -o -name 'enso.json' \) \
        -printf '%p %s %T@\n' 2>/dev/null | sort
    # the observed SST series the plumes are drawn against - a new one
    # changes every plume chart, so it has to be watched as well
    for f in data/oisst_enso.npz data/ersst_enso.npz data/era5_enso_clim.npz; do
        [ -f "$f" ] && printf '%s %s %s\n' "$f" "$(stat -c %s "$f")" \
            "$(stat -c %Y "$f")"
    done
    # the polar-cap section: the model's own daily series and the ERA5
    # reanalysis in front of it.  A new chunk extends the section, so both
    # have to be watched.
    for f in data/polar_model_z.json data/polar_era5_recent.npz \
             data/polar_ec46_z.json data/polar_cap_clim.npz \
             data/polar_cap_clim_monthly.npz; do
        [ -f "$f" ] && printf '%s %s %s\n' "$f" "$(stat -c %s "$f")" \
            "$(stat -c %Y "$f")"
    done
}

# The fingerprint is kept in a file, so that a restart of this watcher
# still knows what was published last.  Without it, a restart would treat
# everything as a first look and never rebuild - which is exactly what
# happens after the sandbox rebuilds and the data changed in between.
FPFILE="data/.publish_fingerprint"
prev=""
[ -f "$FPFILE" ] && prev=$(cat "$FPFILE")
while true; do
    # The daily refresh.  The NOAA systems are read straight from NOAA and
    # are not in the CDS queue, and the observed SST series has to be
    # carried forward every day - so once a day they are refreshed here.
    # Without this the December run would never be picked up for the NOAA
    # models, and the plume's observed line would stop at the day the
    # series was last built.
    # The daily refresh lives in its own script now, so the keepalive can
    # do it too - the polar cap page needs the GEFS and the CORe, and
    # nothing else was ever going to fetch them.
    bash tools/daily_refresh.sh >> logs_auto_publish.log 2>&1
    cur=$(fingerprint)
    # A MISSING FINGERPRINT MEANS THE SITE HAS NOT BEEN BUILT YET, NOT
    # THAT THERE IS NOTHING TO DO.
    #
    # The fingerprint lives in data/, and data/ is gitignored - so a
    # sandbox rebuild takes it away.  The publisher then read the empty
    # fingerprint as "first look - nothing to do yet" and sat there for
    # ever: the site was six days stale and nothing had gone wrong, the
    # publisher simply believed it had already published the data it had
    # just fetched.  So a missing fingerprint is a full rebuild.
    if [ -z "$prev" ]; then
        prev="(the site has not been built in this tree yet)"
    fi
    if [ -n "$cur" ] && [ "$cur" != "$prev" ]; then
        log "the data changed - rebuilding"
            # The plume indices of every centre whose SST is on disk.  A
            # centre that moves to a new init has its SST replaced, and the
            # plume has to follow it - otherwise the card would keep the
            # old init's indices while its label says the new one.
            for tag in ecmwf-seas5 ukmo-gloseas6 meteo-france-s9 cmcc-sps4 \
                       dwd-gcfs2 eccc-gem5 eccc-canesm5 jma-jra3 \
                       bom-access-s2; do
                if [ -f "data/models/$tag/sst_monthly.grib" ]; then
                    python3 -u build_enso_json.py "$tag" >> logs_auto_publish.log 2>&1
                fi
            done
            # the ECCC's two systems are pooled into the official canSIPS
            # ensemble before anything is rendered
            python3 -u build_cansips.py >> logs_auto_publish.log 2>&1
            # The ECMWF's field is carried over from the committed SEAS5
            # files.  The GRIB in data/models/ is gitignored and a sandbox
            # rebuild takes it away, and the archive's queue is slow - but
            # the same numbers are already in the repository, so the panels
            # and the map are built from those instead of waiting for a
            # request that is not needed.
            python3 -u tools/carry_over_seas5.py >> logs_auto_publish.log 2>&1
            python3 -u plot_snow_models.py --unit snow >> logs_auto_publish.log 2>&1
            # the interactive map: the same fields, on the model's OWN global
            # grid, with the anomaly against the model's own hindcast
            # climate.  It has to be rebuilt whenever the data changes, or
            # the map on the site is a month out of date with the panels.
            python3 -u export_snow_map.py >> logs_auto_publish.log 2>&1
            python3 -u plot_snow_multi.py >> logs_auto_publish.log 2>&1
            python3 -u plot_enso.py >> logs_auto_publish.log 2>&1
            # the polar-cap time-height sections.  Every system that has a
            # series on disk gets its chart rebuilt, so a new chunk, a new
            # system or a new ERA5 half all land in one publish.
            python3 -u build_polar_charts.py >> logs_auto_publish.log 2>&1
            # A revoked token would fail the push and leave a dead
            # credential behind, so it is checked once.  Either way the site
            # is rebuilt and committed locally; only the push is
            # conditional, so a missing token never stops the work.
            if [ -z "$TOK" ]; then
                log "no GitHub token - the site is built locally but NOT published"
                SKIP_PUSH=1 ./refresh_site.sh "none" "New seasonal data" >> logs_auto_publish.log 2>&1
            else
                code=$(curl -s -o /dev/null -w '%{http_code}' -m 20 \
                    -H "Authorization: token $TOK" https://api.github.com/user)
                if [ "$code" != "200" ]; then
                    log "the GitHub token is no longer accepted (HTTP $code) - the site is built locally but NOT published"
                    SKIP_PUSH=1 ./refresh_site.sh "$TOK" "New seasonal data" >> logs_auto_publish.log 2>&1
                else
                    ./refresh_site.sh "$TOK" "New seasonal data" >> logs_auto_publish.log 2>&1
                    log "published"
                fi
            fi
            python3 -u verify_site.py "$SITE_URL" >> logs_auto_publish.log 2>&1
            rm -f /workspace/seasonal-graphics-site.zip
            ( cd docs && zip -qr /workspace/seasonal-graphics-site.zip . )
        prev="$cur"
        echo "$cur" > "$FPFILE"
    fi
    # ONE PASS AND STOP.  The publisher used to be a keepalive: a loop
    # that watched the data and rebuilt when it changed.  A keepalive
    # needs a process that stays alive, and the sandbox is rebuilt every
    # hour or so and takes every process with it - so the publisher was
    # not there to do its job, and the site went stale for six days
    # without anything failing.  With ONCE=1 it does one pass and stops,
    # and a scheduled job calls it again.
    if [ "${ONCE:-0}" = "1" ]; then
        log "one pass is done"
        break
    fi
    sleep 120
done
