#!/usr/bin/env bash
# THE PUBLISH, RUN BY HAND, WITH A MESSAGE.
#
# The same render the general publisher runs, in the same order, and then
# the site itself.  The message is the one that goes into the update log.
set -u
cd "$(dirname "$0")/.."
export HOME="${HOME:-/workspace/.home}"
export PYTHONPATH="${PYTHONPATH:-/workspace/.home/.local/lib/python3.11/site-packages}"
LOG=logs_publish.log
MSG="${1:-the seasonal: the December init}"

say() { echo "[$(date -u +%H:%M:%S)] $*" | tee -a "$LOG"; }

say "the plumes of every centre whose SST is on disk"
for tag in ecmwf-seas5 ukmo-gloseas6 meteo-france-s9 cmcc-sps4 dwd-gcfs2 \
           eccc-gem5 eccc-canesm5 jma-jra3 bom-access-s2; do
    if [ -f "data/models/$tag/sst_monthly.grib" ]; then
        python3 -u build_enso_json.py "$tag" >>"$LOG" 2>&1
    fi
done

say "the ECCC's pooled canSIPS ensemble"
python3 -u build_cansips.py >>"$LOG" 2>&1

say "the ECMWF's field, carried over to the map"
python3 -u tools/carry_over_seas5.py >>"$LOG" 2>&1

say "the seasonal panels"
python3 -u plot_snow_models.py --unit snow >>"$LOG" 2>&1

say "the interactive map"
python3 -u export_snow_map.py >>"$LOG" 2>&1

say "the multi-model mean"
python3 -u plot_snow_multi.py >>"$LOG" 2>&1

say "the ENSO plumes"
python3 -u plot_enso.py >>"$LOG" 2>&1

say "the polar-cap sections"
python3 -u build_polar_charts.py >>"$LOG" 2>&1

say "the site"
./refresh_site.sh "" "$MSG" >>"$LOG" 2>&1
say "the publish is done (rc=$?)"
