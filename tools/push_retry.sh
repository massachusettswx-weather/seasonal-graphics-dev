#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Push the built site, and do it again when the push was refused.
#
#     ./tools/push_retry.sh [branch]
#
# It pushes to the `origin` remote that is configured at the moment - the
# caller points it at the repository it wants, with the token in the URL,
# and puts the old URL back afterwards.
#
# WHY THIS EXISTS
#
# A refused push is not a hiccup: it is permanent.  When the push is
# refused the tree stays BEHIND the server, and every later push from that
# tree is refused in the same way - so the site silently stops updating
# and every run reports the same failure.  The narrow publishers (the
# polar-cap products) already repair this themselves:
# publish_with_retry in tools/publish_polar_subseasonal.py puts the tree
# back on the remote and publishes again.  The GENERAL publisher - the one
# the December seasonal release goes through, through refresh_site.sh - did
# not, and it is the one that publishes the whole site.
#
# THE REPAIR
#
# A RESET onto the remote, not a rebase.  The remote's history is taken
# and this tree's files are laid on top of it.  A rebase would stop on the
# files the two runs both write - the registry and the pages that carry it
# - and the whole site would not come out.
#
# THE SITE FILES COME FROM THE REMOTE.  docs/data/models.json (the
# registry) and the top-level pages are the files a narrow publisher and
# the general publisher both write.  The narrow publisher PATCHES its one
# entry into the registry and into the pages that carry it; so the
# general publisher takes the remote's copy of those files, and the narrow
# publisher's entry is not thrown away.  The pages are then rebuilt from
# that registry, so the published site is coherent again.
#
# build_registry.py is deliberately NOT run again here: it writes the
# registry from scratch out of output/, and that would throw the narrow
# publisher's patched entry away - which is exactly the thing this repair
# exists to protect.
#
# Everything else is left alone: the charts and panels this run has just
# rendered, the archive, and the fetch state in data/.
# ---------------------------------------------------------------------------
set -uo pipefail

BRANCH="${1:-main}"
cd "$(dirname "$0")/.."

ATTEMPTS=3

log() { echo "   $*"; }

# THE PAGES ARE REBUILT FOR THE COPY THAT IS BEING PUBLISHED.  The
# rebuild below takes the site's URL from the environment, and the
# DEFAULT is the OPERATIONAL one - so without this the repair path
# rebuilt the DEVELOPMENT copy's pages with the operational site's
# nav, crumbs and canonical links in them, and the development copy
# pointed at the operational site.  The general publisher exports its
# target's URL before it calls this script, so this only fills in the
# blanks.
DEV_OWNER_NAME="${GITHUB_DEV_OWNER:-massachusettswx-weather}"
DEV_REPO_NAME="seasonal-graphics-dev"
if [ -z "${SITE_URL:-}" ]; then
    export SITE_URL="https://${DEV_OWNER_NAME}.github.io/${DEV_REPO_NAME}/"
    export SITE_REPO_URL="https://github.com/${DEV_OWNER_NAME}/${DEV_REPO_NAME}"
    export SITE_DEV=1
    log "the rebuild target is the development copy"
fi

# the files that two runs both write: the registry and the pages that
# carry it.  They are taken from the remote, not from this tree.
#
# AND THE POLAR SECTIONS OF THE THREE PRODUCTS WITH THEIR OWN
# PUBLISHER - the EC46's, the EPS's and the GEFSv12's.  They are
# written by their own jobs and by nobody else (one writer for one
# chart), so the tree that publishes the general build must take them
# from the remote as well.  It did not, and the general build put the
# EPS's chart of the 7 December back over the one the EPS publisher
# had published minutes before: the working tree held the old file,
# the remote held the new one, and the commit took the old one.
site_paths () {
    git ls-tree --name-only -r FETCH_HEAD 2>/dev/null | \
      awk '
        /^docs\/data\/models(_public)?\.json$/ { print; next }
        /^docs\/[^/]+\.html$/                 { print; next }
        /^docs\/assets\/polar\/polar_(cap|sectors)_(ec46|eps|gefsv12)\.png$/ { print; next }
        /^docs\/assets\/polar\/archive\//                    { print; next }
      '
}

attempt=1
while [ "$attempt" -le "$ATTEMPTS" ]; do
    if git push -u origin "$BRANCH"; then
        log "pushed (attempt $attempt)"
        exit 0
    fi
    log "the push was refused (attempt $attempt)"

    # is it a refusal because the remote moved, or a real failure?
    if ! git fetch origin "$BRANCH"; then
        log "the remote cannot be reached - the site is not published"
        exit 1
    fi
    local_head="$(git rev-parse HEAD 2>/dev/null || echo none)"
    remote_head="$(git rev-parse FETCH_HEAD 2>/dev/null || echo none)"
    if [ "$local_head" = "$remote_head" ]; then
        log "the remote is not ahead of this tree - the push failed for"
        log "another reason (a revoked token, a protected branch).  The"
        log "site keeps the old build."
        exit 1
    fi

    log "the remote has commits this tree does not have - putting the tree"
    log "back on it and publishing again"
    if ! git reset --mixed FETCH_HEAD; then
        log "the tree cannot be put back on the remote - the site keeps"
        log "the old build."
        exit 1
    fi

    # THE SOURCE IS PUT BACK IN LINE WITH THE REMOTE.  The reset above
    # moves the HEAD and leaves the WORKING TREE alone, so the tree's
    # files can be older than the commit they sit on - and the publish
    # below takes the whole tree with it.  A file the remote has newer
    # would then be committed as a REVERT of the remote's own change:
    # that is how the SFS's rename was rolled back on 9 December 2026,
    # how a tool that had been added was deleted, and how every panel
    # went back to the older name.
    #
    # A copy that is NEWER is kept - a change this run has made and not
    # yet published is not thrown away - and so is a copy that was never
    # committed.  The site's own output, the panels this run has drawn
    # and the fetch state in data/ are left alone: they are this run's
    # work.
    if ! python3 tools/sync_source.py FETCH_HEAD --base "$local_head"; then
        log "the source cannot be put in line with the remote - the tree"
        log "keeps its own copy."
    fi

    # THIS RUN's REGISTRY, KEPT BEFORE THE REMOTE's IS TAKEN.  The
    # registry is merged per model afterwards: the model this run
    # advanced keeps this run's entry, and the model the OTHER job
    # advanced keeps the other job's.  Taking the remote's registry
    # whole put the ECCC card back to the archive's release on 1
    # December 2026, and the site's own card and its panels then
    # disagreed about the month.
    MINE="$(mktemp -d)"
    for f in docs/data/models.json docs/data/models_public.json \
             data/polar_charts_state.json; do
        if [ -f "$f" ]; then
            mkdir -p "$MINE/$(dirname "$f")"
            cp "$f" "$MINE/$f"
        fi
    done

    paths="$(site_paths)"
    if [ -n "$paths" ]; then
        # shellcheck disable=SC2086
        if ! git checkout FETCH_HEAD -- $paths; then
            log "the site's files cannot be taken from the remote - the"
            log "site keeps the old build."
            exit 1
        fi
        log "the pages are taken from the remote, so the other run's"
        log "entry survives"
    fi

    # THE REGISTRY IS MERGED, MODEL BY MODEL.
    for f in docs/data/models.json docs/data/models_public.json; do
        if [ -f "$MINE/$f" ] && [ -f "$f" ]; then
            if ! python3 tools/merge_registry.py "$MINE/$f" "$f" "$f.new"; then
                log "the registries cannot be merged - the remote's is kept"
                continue
            fi
            mv "$f.new" "$f"
        fi
    done
    # THE CHART STATE IS MERGED TOO.  It says which run each published
    # section was drawn from, and the narrow publishers write their own
    # products' entries - so the remote's entries win for those, and
    # the tree's for the ones this run drew.  Without it a repair
    # commits the tree's older state, and the site publishes a card
    # whose init and a section whose run are a day apart.
    if [ -f "$MINE/data/polar_charts_state.json" ]; then
        if git checkout FETCH_HEAD -- data/polar_charts_state.json 2>/dev/null; then
            if ! python3 tools/merge_chart_state.py \
                   "$MINE/data/polar_charts_state.json" \
                   data/polar_charts_state.json \
                   data/polar_charts_state.json.new; then
                log "the chart state cannot be merged - the remote's is kept"
                rm -f data/polar_charts_state.json.new
            else
                mv data/polar_charts_state.json.new data/polar_charts_state.json
            fi
        else
            log "the remote's chart state cannot be taken - this run's is kept"
            cp "$MINE/data/polar_charts_state.json" data/polar_charts_state.json
        fi
    fi

    rm -rf "$MINE"

    # the pages are rebuilt from that registry, so the site is coherent
    if [ -f build_site.py ]; then
        if ! python3 build_site.py >/dev/null 2>&1; then
            log "the pages cannot be rebuilt from the remote's registry -"
            log "the site keeps the old build."
            exit 1
        fi
    fi

    git add -A
    if ! git diff --cached --quiet; then
        git -c user.name="MCode" -c user.email="mcode@local" commit -q \
            -m "Publish the site (after the remote moved under this run)"
    fi
    attempt=$((attempt + 1))
done

log "the site could not be published after $ATTEMPTS attempts"
exit 1
