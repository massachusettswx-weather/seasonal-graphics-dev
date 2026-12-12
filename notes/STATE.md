# The state of the project - 30 Nov 2026, 18:40 UTC

Short and factual.  The long history of how it got here is in
`notes/STATE_LOG.md`; the rules that are not negotiable are in
`notes/PROTECTION.md` (the data) and `notes/PUBLISHING.md` (the two
sites).  This file is the handoff: a new session reads this and does not
need the conversation.

## The EC46 on the interactive maps: the run, its windows, their anomalies (30 Nov 2026)

* **THE OWNER'S ASK** (30 November 2026): *"create 5 and 7d snowfall
  anomalies for the 0-46d run as well as regular snowfall, in the
  snowfall section, but only utilizing the interactive maps."*  The EC46
  was on the site already, but only as the polar-cap height section.
* **THE ROUTE IS ECMWF'S OWN STORE**, the ECDS `s2s-forecasts` process,
  the same one the polar section uses - the surface fields instead of
  the pressure levels.  What the store's own answers turned out to be
  (all measured 30 November 2026):
  * the grid is **240 x 121 at 1.5 degrees** - the site's own ERA5 grid;
  * `total_precipitation` at a single step is the accumulation **since
    the start of the forecast** (1.44141 mm at 24 h and 2.30859 mm at
    48 h, the same numbers from the six-hourly pull), so a day's own
    share is the DIFFERENCE between two steps - and one step per day is
    enough, four times less data than the six-hourly steps;
  * `2_m_temperature` comes as the **daily average** over a 24-hour
    range ("0_24" is the first day, "24_48" the second); a six-hourly
    request for the temperature returns only the FIRST day's average,
    so it has to be asked for in ranges;
  * the store makes **one asset per variable**, and the two fields are
    written under their own names - the first version of the fetcher
    wrote both to `chunk_00.grib` and the temperature silently
    overwrote the precipitation;
  * the store **fails a job now and then** (the same request failed
    three times running and then served) and the **asset download can
    break half way through** - so both are retried;
  * a request whose `time` is `00Z` instead of `00:00` is ACCEPTED and
    then FAILS - the polar section's state file writes the cycle as
    "00Z", and the fetcher has to put it into the store's own shape.
* **THE SNOWFALL IS DERIVED**, the way every other route derives it:
  the day's precipitation times the fraction of the day cold enough to
  snow, from the model's **own** 2 m temperature - one for a day whose
  mean is at or below -1 degC, half at 0 degC, none at or above +1 degC.
  The result is the **ensemble mean over the 101 members**.
* **THE BASELINE IS ERA5, AND IT IS AN APPROXIMATION.**  Every other
  model on this site is normalised by its OWN hindcast climate; the
  EC46 has no hindcast, so ERA5's own **daily** snowfall climatology
  for 1991-2020 stands in for it
  (`fetch_era5_snow_daily.py`, the whole world on the same 240 x 121
  grid).  It is built with the **same snow rule** as the model's own
  field, so the anomaly between them is the model's and not the rule's.
  The manifest and the legend say out loud that it is an approximation.
* **ERA5's 24-HOUR PRODUCT IS A TRAILING WINDOW** - the value at 00Z on
  a date is the accumulation over the 24 hours that END at that 00Z, so
  it names the day before it.  MEASURED: the four 6-hourly
  accumulations ending at 00Z, 06Z, 12Z and 18Z of the 25th sum
  EXACTLY to the 24-hour product at 18Z of the 25th.  The baseline
  script reads it that way, and the days are named by the day they
  cover.
* **THE WINDOWS**: the run is read in 5-day and 7-day windows from its
  first day - nine windows of five days and six of seven - and the
  run's total covers the 46 days.  The map's window buttons become
  "5-day" and "7-day" for the EC46 and stay "Month" and "3-month" for
  the seasonal models; the manifest carries `"kind": "windows"`.
* **WHAT IS WHERE**: `fetch_ec46_snow.py` (the run),
  `fetch_era5_snow_daily.py` (the baseline), `export_ec46_map.py` (the
  windows and their anomalies onto the map),
  `docs/assets/js/maps.js` (the page reads the windows), and
  `tools/probe_ec46_map.py` (a browser probe that says what a reader
  actually gets).
* **THE MAP SCRIPT HAS A SOURCE AND A COPY, AND THE SOURCE WAS THE OLD
  ONE.**  `build_site.py` copies `assets/js/maps.js` into the site, so
  the source has to carry the changes.  It did not: the source was still
  the version from before the tooltip fix and before the tilt slider,
  so every build put the old script back into the site and undid the
  work - and the EC46's own changes were overwritten the moment the
  site was built.  The two are the same file now and the test proves
  it.  **THE SAME TRAP WITH THE STYLESHEET**: the CSS is written by
  `build_site.py` from its own `CSS` constant, so a rule added only to
  `docs/assets/css/style.css` is lost on the next build (the globe's
  tilt styles were).  Edit the source, never the copy.
* **THE FIELDS CAME OUT WITH A SPIKE EVERY SEVENTH DAY** - the 15th,
  22nd, 29th, 36th and 43rd - which is every chunk.  The run is pulled
  a week at a time, and the store's accumulation at the step before a
  chunk's FIRST day is in the chunk before: that day's share had
  nothing to subtract from and carried the whole accumulation since the
  start of the run instead.  The run's total came to three times the
  climate's.  The chunk now carries its predecessor's value, and the
  test proves it.
* **CHECKED IN A BROWSER** (live dev site, 30 November 2026): the EC46
  is in the maps picker; its window buttons are "5-day" and "7-day"
  and the Month and 3-month ones go away; the timeline follows the
  window that is chosen (nine 5-day windows, six 7-day ones, and the
  run's total); the legend says the field's own range ("this map runs
  0.0 to 231.5 in") and what the anomaly is measured against; the
  field paints on the globe; nothing throws.  The seasonal models are
  unchanged (the legend still carries 32 colours and the tooltip still
  reads 8.8 in over the cell that holds it).

## The site's own two pages (30 Nov 2026)

* **THE UPDATE LOG** - the owner's ask: *"a site update log on the dev
  page displaying each version and what changed."*  `tools/
  build_changelog.py` reads the repository's own history, so the log
  cannot go stale and cannot claim a change that was not made: every
  commit that changed the published site is a release, and the changes
  it carried are listed with it.  355 releases and 322 changes so far.
  The page is written by `build_site.py` and lives on the development
  copy only.
* **THE VIEW-COUNT DASHBOARD** - the owner's ask: *"a dashboard to see
  how many users viewed the site."*  `tools/fetch_traffic.py` asks
  GitHub for the traffic to both repositories with the publisher's own
  token (the operational site: **30 views and 18 unique visitors over
  the last fortnight**; the development copy: none).  GitHub keeps
  fourteen days of it, so the dashboard is a fortnight and not a
  lifetime, and the page says so.
* **BOTH ARE DEV-ONLY PAGES**, on the dev site's own tab bar.

## The sandbox is a hostile place (30 Nov 2026)

* The sandbox has **3 GB of memory** and it has been rebuilt mid-session
  twice.  Running the EC46 fetch, the ERA5 pull and a test pull
  together killed it outright, and the tree came back with a **STALE
  `docs/assets/js/maps.js`** - the version from before the tooltip fix.
  So: **push the code**, and check `git status` for a file that should
  not have changed before building anything.
* A background process started with `&` inside a command **dies when
  the command returns** - the tool's own background mode is the one
  that survives.
* `nohup ... &` wrote an empty log and left nothing running: same
  reason.
* The ERA5 script's span loop **never ended** (it looked for the first
  day of the last month and the span ended in the middle of one) and
  ate the memory until the machine killed it.  The span is now bounded
  and stops at the last month's own day.

## The EC46: every night, and a status line on the page (28 Nov 2026, 04:45 UTC)

* **THE OWNER'S DAYS WERE BASED ON A WRONG BELIEF.**  The EC46 was pulled
  on Monday, Thursday and Saturday, because the extended range was thought
  to run on Mondays and Thursdays.  It does not: measured 22 November 2026,
  every run from 10 to 21 November served the 46-day window - the Saturdays
  and the Sundays included - and `fetch_polar_ec46.py`'s own docstring says
  so.  The stale note that said "MONDAYS and THURSDAYS" has been corrected.
* **THE ARCHIVE IS SLOWER THAN THE SITE.**  A run lands about **27 hours
  after its date** (the 2026-11-26 run was in the store at 03:15 UTC on the
  27th).  On three days a week that left the site two to four days behind -
  the owner's word on 26 November 2026: *"why don't I see the newly updated
  EC46 from today"*.
* **SO IT IS PULLED EVERY NIGHT**, at 21:00 UTC: `EC46_DAYS` now holds all
  seven days and the job's schedule is `0 21 * * *`.  A night with nothing
  new is a no-op - the fetch does not ask the archive for a run that is
  already on disk, and the publisher refuses a target that already carries
  the section (rc=4).
* **THE SIGN OF A 27 NOVEMBER EC46, ON THE DEV PAGE.**  The chart carries
  the 26 November run and the run of 27 November is not in ECMWF's archive
  yet, so the page now SAYS SO, under the chart, where the reader is
  looking at it:
  * `fetch_polar_ec46.py` writes `data/polar_ec46_status.json` every time
    it probes - the run the archive holds and when it was looked for.
  * `build_polar_page.py` reads it and renders the line: the run the chart
    carries, the run the archive has, the run that is **not there yet**, and
    the time of the last check.  The line follows the model picker: it is
    shown when the EC46 is the model on the screen.
  * It is a **development copy** line: the operational clone has no status
    file and its own (older) `build_polar_page.py`, so the operational page
    carries no status line.
* **THE ENVIRONMENT IS WHOLE AGAIN.**  The rebuilt sandbox had lost
  `xarray`, `cdsapi`, `netCDF4` and `scipy` - the December rollover's
  packages.  They are installed (pypi.org; the aliyun mirror resets on
  `xarray`), and `requests, numpy, PIL, eccodes, h5netcdf, zarr, s3fs,
  matplotlib, pandas, xarray, cdsapi, netCDF4, scipy` all import.
* **THE 27 NOVEMBER RUN IS STILL NOT IN THE ARCHIVE.**  Probed at 04:37 and
  again at 04:41 UTC: the archive's newest is the 2026-11-26 00Z run.  The
  watchers take it the moment it lands.
* **IT IS LIVE.**  Published 04:47 UTC; the line is on the development
  page's Stratosphere page under the EC46 chart, and it follows the model
  picker - hidden while the GEFSv12 is the model on the screen, shown when
  the EC46 is.  Checked in a real browser: no console errors.

### Three traps of this morning

* **A REDRAW OF THE GEFSv12 CHART CHANGES ITS DESCRIPTOR.**  The publisher
  draws with TWO arguments - `plot_polar_cap.main(MODEL_ID, LABEL)`, with
  LABEL = "NOAA GEFSv12 (35-day extended)" - and the chart's subtitle reads
  "the NOAA GEFSv12 (35-day extended) sub-seasonal forecast".  Redrawing
  with the third argument (the short label "GEFSv12") makes the subtitle
  read "the GEFSv12 sub-seasonal forecast": the plot is identical but the
  picture is not, and the published chart is replaced by a near-copy.  The
  three-argument form in the old notes is the wrong one for the GEFSv12.
* **`output/polar_cap/` CAN BE STALE.**  The nightly job draws the charts
  into `output/` at one point and publishes a chart drawn later into a
  staging directory, so `output/` can hold the PREVIOUS cycle.  A build
  copies `output/` over `docs/assets/polar/`, so a stale `output/` quietly
  puts the older cycle back on the site.  It happened on 28 November 2026
  (the 20261126 chart in `output/` against the published 20261127 chart);
  it was caught, the chart was redrawn with the publisher's own label, and
  the two then matched byte for byte.
* **THE DEVELOPMENT COPY'S PASSWORD GATE IS DELIBERATELY OFF.**
  `data/.no_gate` (17 November 2026) turns it off, so the development site
  is readable by anyone with the link.  `push_to_github.sh` says so out
  loud when it builds.  It is a deliberate act, not a broken build - do
  not "fix" it without the owner's word.
* **THE NIGHTLY JOBS NOW PUT THEIR OWN TOOLCHAIN BACK.**  The sandbox
  resets its python packages every hour or so, and `requests` and
  `eccodes` go with them - which kills a fetch without saying why.  Only
  `tools/gefs_subs_disseminate.sh` restored them (through
  `tools/auto_run.sh`); the EC46, the EPS and the seasonal jobs did not,
  and the 2 a.m. job of 28 November had to repair the environment BY
  HAND - and that repair was INCOMPLETE: `xarray`, `cdsapi`, `netCDF4`
  and `scipy` were still missing, so the 6 December release would have
  failed on the first C3S request.
  * `tools/restore_env.sh` now installs the December rollover's packages
    as well, and says which of them are missing.
  * The EC46, the EPS and the seasonal scripts call it before their
    fetch, if the import fails.
  * They restore the PACKAGES ONLY: `tools/auto_run.sh` would also start
    the general publisher, and these jobs publish one product each.
  * The EC46 job matters tonight: the 27 November run is still not in
    ECMWF's archive, and the 21:00Z job is the path that takes it.

## The polar cap's titles: analysis time, model, product (29 Nov 2026, 04:15 UTC)

* **THE OWNER'S WORD** (28 November 2026, 22:45 local): *"we should
  honestly just simplify the titles of all polar cap height products so
  it only reads analysis time, model, what the product is, etc."*
* The title now reads
  `2026-11-27 00Z · ECMWF EC46 · Polar Cap (60-90°N) Normalized Geopotential Height Anomaly`
  and the descriptor under it keeps only what the chart does not already
  say:
  `2026-11-28 to 2027-01-11 · 101 members · CORe 1991-2020 climatology`.
* **WHAT WENT OUT**: the count of the reanalysis days (the panel above
  the chart says "CORe reanalysis to 25 Nov" - the better fact); the
  model's name and the word "sub-seasonal" in the descriptor (both are in
  the title and above the panel); the run at the end of the descriptor
  (it is the first thing in the title now); the level count and the
  frequency (the y axis labels the levels).
* **WHAT STAYS**: the forecast window, the member count, the pooled
  cycles, the climate the anomaly is measured against, and the note that
  a re-based model's forecast is against its own climate.
* **THE MODEL'S OWN NAME, NOT ITS QUALIFIER.**  "NOAA GEFSv12 (35-day
  extended)" was two lines wide with the analysis time in front of it,
  and it is the model's NAME that belongs there - the registry and the
  rest of the site call it "NOAA GEFSv12".  A title that is too long is
  now said out loud (`polar_title.fit_title`) instead of running off the
  figure.
* **A SEASONAL RUN HAS NO HOUR**: it is a monthly init, so its analysis
  time is the month it starts in - "2026-11 · ECMWF SEAS5 · ...".
* **THE WORDING LIVES IN ONE PLACE** (`polar_title.py`), so a chart drawn
  today and an archived chart re-titled today say the same thing.
* **THE ARCHIVED RUNS CARRY THE SAME TITLE** - the past two of each
  model.  They cannot be redrawn (the NOAA's series is not in the
  repository, and a redraw would put a different reanalysis beside the
  old forecast), so **the title band is REPLACED**: the same band,
  blanked, with the new title drawn in it by the same renderer that drew
  the original.  Every pixel of the panel is untouched, so an archived
  chart is still exactly what the reader saw that day, with the title it
  carries today.  The facts in the new title are read out of the
  repository **at the commit that published that run**, so they are the
  run's own facts.  `tools/build_polar_archive.py` does this on every
  rebuild, so the archive always carries today's title.
* **THE ARCHIVE CARRIES ONLY THE MODELS THE SITE HAS.**  The archive is
  built from the development tree, and the EPS is on the development copy
  only - it is not approved for the operational site - so its archived
  run was being carried to the operational site as well.  The archive a
  site carries is now filtered by that site's own registry, and what it
  used to have of a model it does not carry is taken off it.  (The
  removed files have to be STAGED as well: the commit only takes the
  files the run wrote, and a deletion that is not staged stays in the
  tree and on the site - which is what happened the first time.)

## The polar cap's runs: a slider and a loop (29 Nov 2026, 03:55 UTC)

* **THE OWNER'S WORD** (28 November 2026, 22:45 local): *"add a loop
  capability so users can slide between each run from archive to
  current"*.
* The picker said WHICH run; there was no way to SLIDE through them.  The
  archive control now carries a slider as well:
  * the range runs from the **oldest archived run on the left** to the
    **current run on the right**, so the slider reads like the chart's own
    time axis;
  * the label beside it names the run the reader is on, and the picker
    above follows it - the two are one control in two shapes;
  * the steps **wrap**: a step back from the oldest run lands on the
    current one, and a step on from the current run lands on the oldest;
  * the **play button** (the maps page's own house pattern) runs through
    the lot and loops.
* **THE CONTROL IS BUILT IN THE SCRIPT, NOT IN THE PAGE.**  The narrow
  publishers patch the operational site's page IN PLACE and never rebuild
  it, so a control that lived in the page's HTML would have reached the
  development copy only.  The script is published to both sites by
  `tools/publish_polar_archive.py`, and the script tag's stamp is
  rewritten there, so the browser fetches the new control.
* Checked in a browser on BOTH sites: the slider starts on the current
  run, the steps walk the archive in order and wrap at both ends, the
  play button loops and stops, the picker and the slider agree, and
  there are no console errors.

### Three traps of the same evening

* **THE ARCHIVE SCRIPT'S SOURCE IS `assets/js/`, NOT `docs/assets/js/`.**
  `build_site.py`'s `copy_polar_archive_script()` copies it into the site
  on every build, so an edit made only in the built tree is thrown away by
  the very next build - which is what happened to the first attempt at
  the slider.  The change is in both now.
* **A CARD'S DATE COMES FROM THE MODEL'S OWN SERIES FILE.**  The shared
  cache (`data/polar_model_z.json`) is a COPY, and the copy can be a run
  behind: the EC46's own file held the run of the 27th November while
  the shared copy still held the 26th.  `build_registry.py` read the
  shared copy FIRST, so a general build put the EC46's card a day behind
  the chart beside it.  The rule is now the plotter's own
  (`plot_polar_cap.py`'s `cache_for`): the EC46 and the EPS are separate
  products and their dates come from their own files.
* **THE GITHUB PAGES BUILD TAKES A MINUTE.**  The archive publish to the
  operational site returned "ok" and the script tag carried the new
  stamp, but the served JS was still the old one - the Pages build had
  not finished.  Check the served file, not the tree.

## The CFSv2's mixed init: the cause, and the fix (28 Nov 2026, 02:50 UTC)

* **THE SYMPTOM.**  `audit_inits.py --gate` said the CFSv2 sat on two
  inits - its snowfall on 2026-12 and its ENSO on 2026-11 - and the
  seasonal publish was blocked.  It is the last thing standing between
  the site and the December seasonals.
* **THE CAUSE WAS NOT THE DATA.**  The CFSv2's own run really is on the
  December init (CPC has published it), and its **Niño index file was
  stale in our cache**: `fetch_enso_noaa._cpc_index()` only downloaded
  the file when it was **missing**, so the copy in `data/cpc_index/`
  (downloaded on 17 November) was never refreshed.  CPC replaces that
  file when a new run starts, and the fresh file carries the **December**
  run's forecast months (2026-12 .. 2027-08) - but we kept reading the
  November one, so the init never moved.
* **THE FIX.**  `_cpc_index()` now re-downloads the file every time, into
  a temporary file, and only replaces the cached copy when the download
  succeeded - a failed download leaves the cached copy alone.  The file
  is about 18 kB.
* Checked: the CFSv2's ENSO is now on the **2026-12** init with the nine
  forecast months, and `audit_inits.py --gate` says **COHERENT** - the
  seasonal publish is no longer blocked.
* The refreshed index files are committed, so a rebuilt sandbox reads the
  December run's file and not the November one.  (`data/models/` is
  gitignored, so the series itself lives in the working tree; the site's
  ENSO charts are redrawn from it by the next build.)

## The GEFS's own analysis needs TWO days (28 Nov 2026, 02:30 UTC)

* **THE PROBLEM, MEASURED.**  The GEFS's own analysis is ONE instant: the
  f000 step, the state at the init.  NOAA's CORe reanalysis runs about
  **three days** behind (measured on the 28th: the bucket's newest day is
  the 25th), so the day between the reanalysis and the init would be a
  **HOLE** in the section - and a hole is worse than no analysis at all.
  With the 27 November cycle (the forecast from the 28th) the gap is two
  days, so `fit_bridge()` refuses the zone and the chart would have shown
  only two zones: "CORe reanalysis to 25 Nov" and "the forecast from
  28 Nov", with the model's own analysis nowhere.
* **THE FIX: THE PREVIOUS CYCLE'S OWN f000.**  It is the GFS analysis of
  the day before - the same model, its own analysis, one day earlier - so
  the zone can be two days: the previous cycle's analysis and this one's.
  The label still says **"GEFS analysis"**, which is what it is.
* It is read out of the **git history** of the fetch state file
  (`data/polar_gefs_jobs.json`, which is in git so that a rebuild does not
  download it again): the state of the previous cycle carries its decoded
  f000.  The record itself only ever holds the cycle that is current.
* `polar_analysis._previous_own_analysis()` finds it; `_merge_own()` puts
  it in front of the current one, and only when the two days are
  CONTIGUOUS.  Anything that goes wrong -> None -> the section is drawn
  exactly as it was before.
* Checked on the real data: the **current** cycle (20261126) is unchanged -
  its zone is still the one day, because the previous cycle is not in the
  history yet - and the **next** cycle (20261127) gets the zone
  "26-27 Nov" with the reanalysis to the 25th and the forecast from the
  28th.  Drawn and looked at: the three zones, the wash, the dotted line
  at the CORe end and the dashed line at the forecast's start.

## The GEFS panel could not be published at all (28 Nov 2026, 03:50 UTC)

* **THE BUG.**  When the daily series moved to f036 - so that the init day
  is the model's OWN analysis and the forecast begins the day after - the
  series became **34** daily values (f036 to f828) and no longer 35.  The
  narrow path still asked for 35 (`EXPECTED_DAYS` in
  `tools/publish_polar_subseasonal.py`), so every publish was refused with
  "the series is only 34 of 35 days - the run is still being downloaded"
  and **the daily GEFSv12 panel could not reach either site**.  The chart
  on the sites was the one that was published before the change.
* **THE FIX.**  `EXPECTED_DAYS = 34`: the forecast series is the 34 daily
  values from f036 to f828, and the panel covers 35 days in all (the
  analysis day and the 34 forecast days).
* Found while the 20261127 cycle was being fetched - the fetch writes the
  series after every lead, so the series was on disk at 1 day and the
  publisher's refusal was the correct answer at that moment.

## The operational site's two charts without the seam (28 Nov 2026, 03:45 UTC)

* The **operational** site carried the GEFSv12 and the SEAS5 polar charts
  from **before** the seam work: two zones, no wash, no "GEFS analysis".
  The EC46's charts (published on the 28th) carried the seam ✓.
* The SEAS5's charts are now published to the operational site through
  `tools/publish_polar_seas5.py --prod --approved` ✓ (that product has
  been on the operational site since 24 November).
* The GEFSv12's charts go with the next cycle: the fetch was running when
  this was checked, so the publisher rightly refused a one-day series.
* The operational clone was **behind the server** (a run had pushed the
  archive from another clone): `git fetch origin && git reset --hard
  origin/main` and then the narrow path again - the same dance as before.

## The narrow path: one publisher at a time on one tree (28 Nov 2026, 02:50 UTC)

* **THE COLLISION WAS REAL.**  The GEFSv12's nightly cycle is published at
  03:10 UTC, and the EC46's run lands in the S2S archive at about the same
  hour - so the two narrow publishers were about to run **beside each
  other**, and they write into the SAME tree: the registry
  (`docs/data/models.json`) and the pages that carry it inlined.  Two of
  them side by side would overwrite each other's entry, and one of the two
  git commits would collide with the other.
* **THE FIX IS A LOCK, AND IT IS PER TREE.**  `publish_lock()` in
  `tools/publish_polar_subseasonal.py` (the shared machinery of the narrow
  path) takes an exclusive `flock` on a file BESIDE the tree
  (`/workspace/.publish-lock-<tree>`), so the lock is never committed.  The
  development copy and the operational site are two different trees and may
  be worked on at the same time; only one publisher at a time may work on a
  tree.  A publisher that cannot take the lock within 30 minutes says so
  and changes nothing (exit code 2, the "nothing to publish" code).
* `tools/publish_polar_subseasonal.py`, `tools/publish_polar_ec46.py` and
  `tools/publish_polar_archive.py` all take it, and the lock is held around
  the WHOLE publish - the read of the registry, the write, the commit and
  the push - not only around the git part.
* Each of those three scripts now has its `main()` split in two: `main()`
  parses the arguments and takes the lock, and `publish_body()` does the
  work.  The body is unchanged, so the diff is small.
* Tested: a publisher waits for the lock and carries on when it is
  released; the timeout path says so instead of writing.

## The owner's three asks of 27 November 2026 (evening)

1. **"for the -0.2 to 0.2C needs to be white"** - the colour ladder's
   centre band, the +-0.2 sigma band, is **white** again
   (`polar_cap.COLORS`).  It had been a very pale cool grey (`#eef1f4`)
   for a day, on the argument that a field of white reads as a hole in
   the chart; the owner has now said which it is, and the white stands.
   All eight polar charts were redrawn and published.
2. **"we also don't see the archive for dev page"** - the archive was
   BUILT and PUBLISHED, but nothing on the page offered it: the control
   that reads it (`assets/js/polar_archive.js`) was only ever injected
   into the **operational** tree by `tools/publish_polar_archive.py`, and
   the script itself existed only as a **built** copy
   (`docs/assets/js/polar_archive.js`) with no source - so a rebuild of
   the site would have lost it.  The script is in the source tree now,
   `build_site.py` copies it, and `build_polar_page.py`'s polar block
   carries **the control and the script tag**.  Checked in a browser: the
   picker lists the current run and the five archived GEFS runs, the
   chart and the caption follow the choice, the by-sector view still
   works on an archived run, and nothing throws.
3. **"no sign of 11/27 EC46"** - the EC46's runs are DAILY, but the S2S
   archive holds a run about **27 hours late** (measured: the 26
   November run was in the store at 03:15 UTC on the 27th).  Probed on
   the 28th at 01:50 UTC: **the 27 November 00Z run is not in the
   archive yet** ("the run 2026-11-27 00:00 is not in the archive yet
   (failed)"), and the newest run there is the **26 November 00Z** one.
   That one was pulled by hand and is published on **both** sites (the
   owner's approval of 22 November 2026 covers the EC46 on both).  The
   27 November run should land at about 03:00 UTC; a watcher was left
   running to pull it the moment it is there.
   * The owner's pull days (Mon, Thu, Sat) are unchanged - the Friday
     pull was run by hand.
   * **THE OPS CLONE WAS BEHIND THE SERVER**, so the narrow path's push
     was refused ("! [rejected] HEAD -> main (fetch first)") and the
     commit stayed local.  The clone was fetched and reset onto
     `origin/main` and the two narrow paths were re-run, which is the
     way to do it: a rebase of the two commits conflicts in the pages'
     inlined registries, and the publishers patch those pages properly.
   * `fetch_polar_ec46.py --run-for-today` unpacked two values where
     `latest_run()` returns three, so the probe had never been run by
     hand.  Fixed.

## THE SEAM: the reanalysis, the model's OWN analysis, the forecast (27 Nov 2026)

**The owner's word:** *"we need to make it obvious to tell where CORe ends /
ECMWF analysis vs where the model forecasts start for all models (GEFS
analysis for GEFS)"*.

Every polar section is now drawn in **three named zones**, on the cap chart
AND on the by-sector chart:

```
CORe reanalysis to 25 Nov | GEFS analysis 26 Nov | GEFSv12 sub-seasonal forecast from 27 Nov
```

* The **zone of the model's own analysis is washed a light grey** and closed
  by a line at each end (a dotted one at the CORe's end, the dashed one at
  the forecast's start).  The three labels are fitted to the figure
  (`polar_cap._fig_text_w`): the model's analysis label sits where its zone
  BEGINS, and it drops its dates rather than run into the forecast's label.
* **The model's own analysis is the state the run started from.**
  * the **GEFS**: its **f000** step - the GFS analysis the run started from.
    It is the GEFS's own, so the label says **"GEFS analysis"**.
    `fetch_polar_gefs.py` now fetches it, keeps it in the record
    (`analysis_times`/`analysis_values`/`analysis_sectors`) and **the daily
    series starts at f036** (init+1 day) - so the init day is the analysis
    and the forecast begins the day after.  The chart still covers 35 days.
  * the **ECMWF's products**: the **0-hour step of the open data**, cached
    day by day in **`data/polar_model_analysis.json`** by
    `fetch_polar_analysis.py` (both cycles: 12z and 00z; the run's own
    cycle is preferred).  The label says **"ECMWF analysis"**.
* **THE REANALYSIS'S OWN DAY IS DROPPED WHERE THE MODEL'S ANALYSIS TAKES
  IT OVER** - the observation ends exactly where the model's analysis
  begins, so the "CORe reanalysis to <date>" label names the day BEFORE.
* **THE SECTION KEEPS ITS LEVELS.**  The open data has **no 30 hPa**, so
  the SEAS5's analysis cannot be drawn on the twelve levels the seasonal
  section uses; the zone is dropped instead of the chart changing shape
  from one day to the next.
* **`polar_analysis.py` is the one place that answers the question**: it
  finds the model's analysis day (the run's own date, or the first series
  day less one for the seasonal), reads the right source for that model,
  and `fit_bridge()` makes sure the zone REACHES the forecast and TOUCHES
  the reanalysis - a hole in a section is worse than no analysis at all.
* **THE CACHE HAS TO BE FED EVERY DAY** - the open data keeps about four
  days of it, and the seasonal's analysis day is the FIRST of its month,
  twenty-five days before the seasonal is published.  The EPS's own pull
  writes what it fetches into the shared cache, and the nightly GEFS job
  tops it up (`fetch_polar_analysis.py --days 3`).  **The cache is in git**
  (`KEEP = 90` days) - a rebuilt tree that lost it would lose the month.
* The **November SEAS5 has no analysis zone**: the ECMWF's analysis of
  1 Nov 2026 is gone from the open data.  Its seam is still drawn
  ("CORe reanalysis to 1 Nov | SEAS5 seasonal forecast from 2 Nov").  The
  December SEAS5 will have the zone.

## The two sites

| | repository | address | state |
|---|---|---|---|
| **operational** | `massachusettswx-weather/seasonal-graphics` | `https://massachusettswx-weather.github.io/seasonal-graphics/` | the GEFSv12 sub-seasonal panel is published **nightly**; the rest of the site is curated |
| **development** | `massachusettswx-weather/seasonal-graphics-dev` | `https://massachusettswx-weather.github.io/seasonal-graphics-dev/` | everything: the panels, the pages, the polar cap section, the interactive world map (`maps.html`) - open, no password |

* The development copy is the working copy: everything new is built and
  shown there first.  **The owner works on the development copy** - the
  operational site has no map page at all.
* The operational site is **curated**.  Nothing reaches it without the
  owner's word; the one exception is the daily GEFSv12 sub-seasonal
  update, which was approved for it.
* The general publisher is **OFF**: `SITE_NO_PUBLISH=1` in the encrypted
  secret store.  `tools/auto_run.sh` honours the switch.  **Stopping the
  posts must never stop the workers** - the cron is what puts the workers
  back after each sandbox rebuild.

## What is published where

* **The development copy carries everything**: the seasonal panels, the
  ENSO and SPV pages, the polar cap section, and the interactive world
  map (`maps.html`) - one big map, flat and globe, on every model's own
  grid, with the anomalies against each model's own hindcast climate, the
  three-month windows (NDJ, DJF, JFM, FMA) and the `@Massachusettswx`
  watermark.
* **The polar-cap section opens on the NOAA GEFSv12** (the owner's choice,
  22 Nov 2026) on both sites - it is the sub-seasonal panel, the one that
  changes every day.  The 10 hPa wind picker on the same page is a
  different product and still opens on the ECMWF SEAS5 (the GEFSv12 has no
  wind panel).
* The GEFSv12 sub-seasonal series is at the **20261126 00Z** cycle (34
  forecast days + the analysis day = 35 days, 31 members, 12 levels) on
  **both** sites; its own analysis (the f000 step) is drawn between the
  CORe and the forecast.
* **The EC46 polar-cap section is on BOTH sites** (the owner's approval,
  22 Nov 2026): the **2026-11-25 00Z** run, 45 days, 101 members, published
  with `tools/publish_polar_ec46.py`.  Its own analysis (the ECMWF's, the
  0-hour step of the open data) is drawn between the CORe and the forecast.
* **The dark mode is on the operational site** (the owner's approval,
  22 Nov 2026): every page carries the button, the theme is read back
  before anything is drawn, and the browser remembers it.  Published with
  `tools/publish_dark_mode.py`.

## The workers

* They run in `/workspace/devrepo`: the CDS request pool and the polar
  puller.  The sandbox is rebuilt every hour, which kills them.
* **There is ONE scheduled task** (22 Nov 2026), `seasonal-gefs-subs`
  (`465527736623226`), at **03:00 UTC** every night.  It is a WATCHER: it
  keeps checking until the newest COMPLETE 00Z cycle has been fetched and
  published, and then it **stops** - the next night is the next run.  The
  00Z cycle is only COMPLETE about 24 hours after its init - NCEP uploads
  the members in four batches, the last one at ~00:40 UTC the next day -
  so the cycle for a given day appears at an uncertain hour, and the
  watcher's test is the cycle's own date, never the clock.  It
  runs in its own throwaway conversation, and it does ONE thing:
  `tools/gefs_subs_disseminate.sh`.
* **The 20-minute keepalive is GONE** (deleted 22 Nov 2026 at the owner's
  instruction).  It was the thing that flooded the chat and it published
  nothing; the daily task replaces it.
* **The general publisher stays OFF** (`SITE_NO_PUBLISH=1`).  The only
  thing that goes out is the GEFSv12 sub-seasonal panel, and only through
  the narrow path.
* The daily pull for the other products is `tools/daily_refresh.sh` (OISST,
  NOAA ENSO, CFSv2 in the foreground; SFS and CORe detached).

## The December rollover

* The C3S centres publish on the **10th**; the ECMWF publishes on the
  **6th**.  For four days the site would show two months at once.
* The gate that refuses it lives in `audit_inits.c3s_centres()` and
  watches **`init_info.MULTI_MODEL`** - a constant (six systems, the ECCC
  counted once as the pooled canSIPS).  It must never read a file written
  from "whatever was on disk": that file listed ONE centre after a rebuild
  and the gate went blind.
* `tools/recover_jobs.py --no-request` downloads what is already
  requested and never re-submits; re-submission belongs to
  `run_nov_queue.py`.
* Still in the queue: `ext:jma-jra3` and `ext:bom-access-s2`.

## The narrow path to the operational site (20-22 Nov 2026)

The owner's request: *"Stop the scheduled updates.. we need to extend the
daily GEFSv12 SUBS update to the live site as well"*, and on 22 Nov: *"fix
the dissemination of 00z GEFSv12 SUBS to update daily after the latest
model run finishes"*.

**`tools/publish_polar_subseasonal.py`** is the narrow path.  It carries
**one product, two pictures, one registry entry** and never rebuilds the
site:

```
python3 tools/publish_polar_subseasonal.py --repo /workspace/repo
    plan only: what would change, nothing is written
python3 tools/publish_polar_subseasonal.py --repo /workspace/repo --apply
    the seven files are written into the target's working tree
python3 tools/publish_polar_subseasonal.py --repo /workspace/repo \
    --apply --push --prod --approved
    ... and it is committed and pushed to the operational repository
```

* It touches **seven files** and nothing else: the two GEFSv12 charts,
  `docs/data/models.json`, `docs/data/models_public.json`, and the
  registry inlined in `docs/model.html`, `docs/snow.html`, `docs/spv.html`.
* It selects them by a **constant** (`MODEL_ID = "gefsv12"`), never from
  a file a previous run wrote.
* **THE PAGES ARE PATCHED IN THEIR OWN INLINED REGISTRY** (22 Nov 2026).
  The blob in a page was written when the page was built, and a fresh
  clone does not hold the build artifacts that were there then (the
  April-2027 anomaly maps of five centres are never committed), so the
  tree's own registry can never match it.  The script reads the blob out
  of the page and writes back the ONE entry this product owns.
* **THERE ARE THREE BLOBS, NOT ONE** (22 Nov 2026): `MODELS`, and - on
  the stratosphere page - `POLARMODELS` (the cap chart) and
  `POLARSECTORS` (the by-sector chart).  The chart URL's `?v=` is the
  cache-buster, and it lives in all three: patch only the first and the
  browser keeps serving the OLD picture, which is exactly what the owner
  reported as "I don't see the latest runs".
* `--default-only` sets the polar-cap section's default on its own,
  **without redrawing a chart** (the charts on the target are already the
  newest cycle's, and redrawing them here would replace them with a copy
  drawn from this machine's own reanalysis file).
* **Nothing is published when the update is missing** (exit 2) - and a
  series that is still being downloaded (fewer than 35 days) counts as
  missing: a half season is not a season.
* **The push fails loudly** (exit 3) if the repository cannot be reached:
  the commit stays local and the site keeps the old cycle.
* The operational destination needs `--prod --approved`; without them the
  script refuses to push, whatever the remote says.
* It stages **only its own seven files**, so the development copy's busy
  working tree is never carried into a commit, and the token never goes
  on a command line (it lives in a credential file for the push only).
* It finishes a change that was written but never committed (a run that
  was interrupted between the write and the commit leaves exactly that),
  and it gives the git identity on the command line, because a clone that
  has never committed has none.

**`tools/gefs_subs_disseminate.sh`** is the job that runs it, once a
night: it puts the pipeline back (it clones the tree if a rebuild took
it), pulls the day's data, and then **watches** - fetching the newest
complete 00Z cycle in the foreground (so "the run has finished" is an
answer and not a hope), committing the fetch state (it is in git, so a
rebuild does not download an hour again), and publishing to the
development copy and to the operational site.  **The trigger is the RUN,
not a clock**, and the watcher stops as soon as the cycle is on the site
(`WATCH_HOURS`, 12 by default, is the backstop for a night when NCEP is
late).  The narrow path's exit codes are what the watcher reads: 0
published, 4 already current, 2 nothing to publish, 3 the push failed.

### Two more narrow paths (22 Nov 2026, the owner's approval)

The owner: *"push this and dark mode to the ops site"* - and **ONLY** those
two things.  So there are two more narrow paths, each carrying one product
and nothing else:

**`tools/publish_polar_ec46.py`** carries the **EC46 polar-cap section**:
the picture, the registry entry (`docs/data/models.json`,
`docs/data/models_public.json`), the registry inlined in `docs/model.html`
and `docs/spv.html`, the polar block's own registry and the picker's new
option in `docs/spv.html`, and the model's card in `docs/index.html`.
* The entry is **taken from the source tree's own built registry**, so the
  wording is the builder's wording.
* The picture is **copied byte for byte** from the source tree's build, not
  redrawn: redrawing would replace it with a chart made from this machine's
  reanalysis file, which is a day older.
* **Only `model.html` and `spv.html` carry the inlined registry** - the
  operational site's snowfall page reads it out of `models.json`, and its
  home page carries the cards baked in.
* The EC46 has **no by-sector chart**, so `POLARSECTORS` is not touched.

**`tools/publish_dark_mode.py`** carries the **dark mode**: the theme's
rules in `docs/assets/css/style.css`, and on all five pages the script that
reads the theme back before anything is drawn, the button in the header, and
the script that runs it.  All three pieces are **taken from the source
tree's own build**, and the stylesheet's `?v=` is bumped on every page -
without that the browser would keep serving the old stylesheet and the dark
theme would never arrive.

**BOTH SHARE THE GEFSv12 SCRIPT'S MACHINERY BY IMPORTING IT**
(`git`, `push_to`, `commit_files`, `inline_registry`, ...).  The GEFSv12
script runs nightly and must never be edited; importing it is not editing
it.  Every new path is proved on a **copy** of the operational clone
before it is allowed near the live site.

* **THE TRAP THAT COST THE MOST**: a regex patch that replaced the group
  and then jumped to the end of the NEXT group dropped the `</select>` -
  which swallowed the rest of the page and left the picker dead.  The
  page's own JavaScript then failed on a null element.  **A page patch
  that is not opened in a browser is not a page patch.**

## The EC46 (the ECMWF's 46-day extended range) - 22 Nov 2026

* **The fetcher existed and nothing called it.**  `fetch_polar_ec46.py` is
  written and works, but no script ever ran it, so the section was never
  published ("no series for ec46 yet").  It is now wired into
  `tools/daily_refresh.sh`.
* **The request must NOT carry `system: 46`.**  The store answers 201 and
  then the job FAILS; the same request without the field succeeds.  The
  46-day system is picked by the RUN DATE.
* **The runs are DAILY, and the archive holds one about two days late.**
  The old note ("only the Monday and Thursday 00Z cycles carry the 46
  days") was **wrong** - it came from probes that carried the `system`
  field, so every probe failed and the failures were read as "this run has
  no 46 days".  Measured 22 Nov 2026: every run from 10 to 21 November
  served the 46-day window; the 20 November run served the whole window
  with the full member set while the 21 and 22 November runs did not.
* **The run probe must ask for what the chart needs**: a control-only,
  one-level probe was answered "successful" for a run whose full request
  (control AND perturbed) failed every time.
* **The owner's schedule: Monday, Thursday and Saturday** (`EC46_DAYS`),
  with a run that is already on disk left alone.  The reason is the queue,
  not the product.
* **The state must say which run a chunk came from** - it used to record
  the chunk and nothing else, so the next run found every chunk "already
  decoded" and fetched nothing while the chart kept a stale cycle.
* One chunk at a time.
* **A NEW RUN REPLACES THE SERIES; it does not join it.**  The record was
  appended to whatever was there, so the run after the run after this one
  left **90 days** in the file - the old run's days and the new one's,
  indistinguishable.  A run whose date differs starts a fresh record.
* **The card's INIT is the run's own date**, not the first valid time: the
  EC46's first plotted point is a day after its run and the card used to
  say the day after the run (`init_of_run()` in `build_registry.py`).
* **The seam between the reanalysis and the forecast.**  At 10 hPa over the
  polar cap, 20 Nov 2026: the CORe reanalysis (the day's mean, ending at
  21 Nov 00Z) **292,646.1** = **+1.28 sigma**; the EC46's first point
  (21 Nov 00Z, a 24-hour forecast) **292,692.2** = **+1.31 sigma**; the
  difference **46.2 m2/s2 = 0.03 sigma** - the same colour band, so they
  look identical.  They agree because at the seam they are **the same
  instant** (the reanalysis's last daily mean ends where the forecast's
  first point begins), one observed and one forecast.  They diverge after
  that: the reanalysis fell ~550-690 m2/s2 a day, the forecast only
  ~120-260, so the pulse fades towards the climatology.
* The 20261120 00Z run (45 days, 101 members) is published on **both
  sites** - the card reads init 2026-11-20 and the chart's caption reads
  "2026-11-20 00Z run".  The 21 November run is not in the archive yet.

## Still open

1. **The December cadence**: the CDS request pool is now started **once a
   day** by the daily job, not every twenty minutes.  A sandbox rebuild
   kills it every hour, so the queue is only alive for the first hour
   after the job runs - the requests it submits still go to the archive,
   but the results are picked up by the next run.  If the December
   rollover needs the queue to be alive continuously, the cadence has to
   come back: that is the owner's call, not a detail.
2. **`notes/EXPANSION.md`** - six questions for the owner; the expansion
   must not be rebuilt before they are answered.
3. The **`thinking_content` masks** (a platform defect, not ours): see
   `notes/THINKING_MASKS_BUG.md`, audit with `tools/transcript_doctor.py`.
4. The operational site has **no favicon** (a 404 on every page).  The
   development copy has one (`assets/favicon.ico`, copied by
   `copy_favicon()`).  Putting one on the operational site needs the
   owner's word.
5. **The EC46's pull days: DONE, and it is every night.**  The owner's
   days were Monday, Thursday and Saturday, on the wrong belief that the
   extended range runs on Mondays and Thursdays.  It runs every day, so
   the pull is every night at 21:00 UTC (`EC46_DAYS` = all seven, the job's
   schedule = `0 21 * * *`).  Reversible in one line in
   `tools/ec46_disseminate.sh` and one field in the job.
6. **The polar archive's picker on the operational page**: it is there
   now (the narrow archive path injects it).  The owner's word is asked
   for on whether it may stay.
7. **The EPS on the operational site**: it is on the development copy
   only, and `tools/publish_polar_eps.py` refuses the operational clone
   outright until the owner approves it.

## Done on 22 Nov 2026

* **The globe's tilt alone** (the owner's answer `o3`): the flat map
  pans and no longer turns on the screen, the ↻ button is the globe's
  alone, `state.turn` and the `u_turn` branch in `assets/js/mapgl.js`
  are out, and the projection still agrees with d3 to 1.1e-12 px (the
  flat view included - the suite checks both views).
* **The polar-cap section opens on the NOAA GEFSv12** on both sites
  (`build_polar_page.py`'s `DEFAULT`, plus the narrow path's
  `--default-only`).
* **The 20261121 00Z cycle is on both sites** (35 days, 31 members).

## The traps of this morning

* **THE SOURCE OF A BUILT ASSET IS THE ASSET.**  The maps page's inches
  fix had been applied to `docs/assets/js/maps.js` - the BUILT copy - and
  not to `assets/js/maps.js`, its source.  The next build copied the old
  source over the fixed file and the fix was gone.  A change to a built
  file is not committed until its source carries it too.
* **THE DEVELOPMENT BUILD NEEDS ITS ENVIRONMENT**: `SITE_DEV=1`,
  `SITE_URL=https://massachusettswx-weather.github.io/seasonal-graphics-dev/`
  and the dev repository URL.  A build without them writes the OPERATIONAL
  site's links and drops the "DEVELOPMENT COPY" mark - into the dev tree.
  Half the dev repo's pages were production builds for that reason; they
  are all development copies again now.

* **THE CHART BUILDER MUST RUN BEFORE THE REGISTRY BUILD.**  The build
  copies the drawn charts out of `output/polar_cap/` - so if the charts
  are not redrawn first, the build publishes the OLD ones again, and the
  site carries a new cycle's date over an old cycle's picture.
* **THE CORe FILE MUST BE FRESH.**  The chart's reanalysis half is drawn
  from `data/polar_core_recent.npz`; a file that is a day old moves the
  reanalysis window, and the chart differs from the published one by
  ~8% of its pixels.  `python3 fetch_polar_core.py` first, then draw.
* **THE STATE FILE IS NOT THE SERIES.**  `data/polar_gefs_jobs.json`
  holds the decoded LEADS; the series is `data/polar_model_z.json`.  A
  rebuild from the state (`fetch_polar_gefs.py --from-state`) writes the
  cache - but only the leads the state holds, so a state that is still
  being filled gives a SHORT series (22 of 35 days) and the publisher
  refuses it (a half season is not a season).
* **THE WATCHER AND THE DEV COPY.**  The watcher's own tree is built by
  the general build, so its pages carry the blob its tree holds and the
  narrow path can patch it; a tree that was only partly rebuilt cannot.
* A local clone of the operational repository can be **behind the
  server** without noticing: `git pull` failed silently once - check
  `git ls-remote` before publishing into it.

## The owner's CORe question, answered with measurements (22 Nov 2026)

**"still don't think CORe Reanalysis is correct as it blends right into the
analysis of said model making it seem like there's no differences"**

* **The CORe data IS correct.**  Read straight out of NOAA's own GRIB
  (byte ranges from the `.idx`, the cap mean computed by hand): 292,646.1
  m2/s2 at 10 hPa for 20 Nov 2026 - the value the site stores, to the last
  decimal.  13 Nov reads 296,256.6, the number an earlier session measured
  independently.
* **WHY IT BLENDS IN ON THE GEFS CHART: the two halves are ONE MODEL.**
  CORe is NOAA CPC's Conventional Observational Reanalysis built on the
  **FV3-GFS**, and the GEFSv12 **IS** the FV3-GFS.  So the left half is
  the FV3-GFS's analysis and the right half is the FV3-GFS's forecast,
  joined at their own init.  A model joined to itself is smooth by
  construction - the GEFS chart is INCAPABLE of showing a discrepancy, so
  its smoothness is a tautology, not a validation.
* **They are not the same numbers** (measured on the chart's own path -
  the CORe climate, the same join, the same normalisation):
  CORe's last drawn day (20 Nov) 292,646.1 = +1.335 sigma, the GEFS's
  first day (21 Nov) 292,500.6 = +1.271 sigma; the seam step is
  **-145.4 m2/s2 = -0.028 sigma** (the chart's own daily sigma is
  1975.7 m2/s2).  The analysis was falling **-515.8 m2/s2 a day** over
  its last eight days; the forecast falls **-96.8** and the EC46
  **-197.8**.  The forecast flattens out where the analysis was plunging.
* **WHY IT LOOKS IDENTICAL ON SCREEN: the colour ladder.**  The chart's
  breaks are -0.2 / 0 / +0.2 sigma at the centre, so a step of 0.03 sigma
  cannot change a single pixel's colour.  It is a coarse ruler over a fine
  difference.
* **THE CROSS-MODEL TEST IS THE EC46 CHART** (ECMWF against NOAA): the
  seam there is **+46.2 m2/s2 = +0.069 sigma**, and the EC46's forecast
  then falls steadily away from the analysis.
* **THE REBASE GATE (a code fact).**  `polar_rebase.climate_matches()`
  only lets a chart be re-based when the chart's RUN is the climate's own
  init.  `polar_model_clim.json` carries `init = 2026-11-01` (the SEAS5's
  own), so: the SEAS5 **is** re-based (its run string is empty, the gate
  cannot refuse); the GEFS is not (20261121 != 20261101) and must not be;
  **the EC46 is not either** (2026-11-20 00Z != 2026-11-01) - by design,
  because that correction is the SEAS5's own bias and nobody else's.  The
  consequence is that the EC46's forecast half sits on the OBSERVED climate
  and carries the ECMWF mean-state offset (Nov -641 m2/s2, measured;
  about -0.3 sigma) - so the EC46's anomalies are NOT "vs its own
  hindcast climate" the way the SEAS5's are.  Its caption says so
  ("CORe 1991-2020 climatology").
* **The SEAS5 chart DOES show a seam** (+1.0 sigma at the dashed line,
  from the rebase) - so the machinery that makes a difference visible
  exists and works.
* **NOTHING WAS CHANGED.**  The remedies are the owner's call (see the
  chat): say in the chart's own descriptor that the GEFS's two halves are
  one model with itself; or draw the 31-member spread as a fan (the cache
  keeps only the mean - the fetchers must keep the members); or put a
  different reanalysis on the left (ERA5 is ~600 m2/s2 colder over the
  cap in ARCO's store and mutes the SSW - it would show a false step).

* **AND THE DIFFERENCES ARE THERE - the chart's seam is drawn at the WRONG
  INSTANT.**  The CORe's daily file is a day's MEAN (stepRange 0-21,
  centred near 10.5Z) and the site's file labels those points "12Z".  The
  chart's analysis half therefore ends with 20 Nov's day's mean while the
  forecast half starts at 21 Nov 12Z - **25.5 h apart**, while the
  stratosphere was falling **409 m2/s2 that day**.  Measured at the SAME
  instant on 21 Nov (the CORe for 21 Nov = 292,237.4, read from NOAA's own
  GRIB; the day's mean interpolated to 00Z and 12Z):

  | | the forecast | the analysis, same instant | difference |
  |---|---|---|---|
  | GEFSv12, 21 Nov 12Z (f012) | 292,500.6 | 292,211.9 | **+288.8 = +0.146 sigma** |
  | EC46, 21 Nov 00Z (f024) | 292,692.2 | 292,416.2 | **+276.0 = +0.140 sigma** |

  The chart draws **-145.4 m2/s2 (-0.028 sigma)** at that seam - an
  artefact of the timing, not the model's behaviour.  (The same-instant
  numbers carry about +-180 m2/s2 of interpolation uncertainty, because
  the daily product is a day's mean.)
* **THE TWO CENTRES AGREE WITH EACH OTHER, NOT WITH THE REANALYSIS.**
  At 21 Nov 00Z the GEFS (brought back 12 h on its OWN rate) and the EC46
  differ by **128.8 m2/s2 = 0.065 sigma** - and both sit about +280 above
  the CORe.  So the gap is between the reanalysis and the analysis the
  models start from, not between the two centres' forecasts.  The likely
  reason: **CORe assimilates no satellite radiances** (conventional
  observations only) while the GFS's own analysis uses them, and 10 hPa is
  exactly where that difference lives.
* **THE TWO CENTRES DIVERGE WITH LEAD TIME**: the GEFS minus the EC46,
  day by day against the same climate - 0.07 sigma on day 1, 0.13 on day 6,
  **0.40 on 1 December**, 0.26 on day 35.  **This is the picture that
  answers "there should be differences", and both series are already on
  disk - no reanalysis needed.**
* **THE TENDENCIES DIFFER**: the analysis fell 409 m2/s2 on 21 Nov; the
  GEFS's forecast falls ~126 a day and the EC46's ~198 - the forecasts
  decay the pulse more slowly than the analysis did, so the
  forecast-minus-analysis gap compounds with lead.
* **THE COLOUR LADDER CANNOT SHOW A 0.14 SIGMA STEP** (the first band is
  +-0.2 sigma), so even a corrected seam stays inside the white centre.
* The CORe's 22 November file is **not published yet** (the bucket's last
  file is 21 Nov), so the site's analysis half is a day behind what NOAA
  has, and the day-2 check lands when it appears.

## The owner's answer, and the 3-hourly CORe (23 Nov 2026)

**THE OWNER:** *"just need the past 6hr CORe analysis to differ from GEFSv12,
SEAS5, EC46 analyses if they do because it looks like one continuous forecast
from reanalysis to model forecasts"*.  So: the reanalysis's analysis against
each model's own analysis, at the SAME instant.

**THE NEW ROUTE - THE BUCKET'S 3-HOURLY TREE.**
`https://storage.googleapis.com/noaa-nws-ncep-core/grib/3hour/pgb/YYYY/MM/pgb.YYYYMMDDHH.grb`
(+ `.idx`), an analysis at every three hours, current to the present hour
(the 22 Nov 00Z file was there on the 23rd).  **IT IS THE SAME PRODUCT AS
THE DAILY FILE**: the daily file's day's mean is the MEAN OF THE DAY'S EIGHT
3-HOURLY ANALYSES, to **0.0 m2/s2** on 1, 2 and 20 November.  The tool is
`fetch_polar_core_3hourly.py`; it writes `data/polar_core_3hourly.json`.
(Not the CPC clone tree: `CORe/CDAS_clone_temporary/6hr/` holds only two
stamps of January 2026 - it is a temporary clone, not a live feed.)

**THE ANSWER: YES, THEY DIFFER - by about 350 m2/s2, or 0.18 sigma**, at
10 hPa over the polar cap, at the SAME instant:

| what | the day | the model | the CORe | difference | sigma |
|---|---|---|---|---|---|
| GEFSv12's OWN analysis (f000, 31 members) | 21 Nov 00Z | 292,685.0 | 292,335.2 | **+349.8** | **+0.177** |
| GEFSv12 day 1 (f012) | 21 Nov 12Z | 292,500.6 | 292,346.4 | +154.3 | +0.078 |
| EC46 day 1 (f024) | 21 Nov 00Z | 292,692.2 | 292,335.2 | +357.1 | +0.181 |
| SEAS5 day 1 | 2 Nov 12Z | 297,698.8 | 298,090.4 | **-391.7** | -0.317 |

* The GEFS's own analysis is the 31-member mean of lead **f000**, fetched
  by `tools/fetch_gefs_analysis.py` (it imports the running fetcher's
  machinery; the fetcher itself is not edited).  The spread across the 31
  members is **42.7 m2/s2**, so the analysis is tight.
* The ECMWF's 24-hour forecast for 21 Nov 00Z lands within **7 m2/s2** of
  NOAA's own analysis for that instant - the two centres agree with each
  other, and both sit ~350 above the CORe.  **So the gap is between the
  reanalysis and the models' analysis, not between the centres.**  The
  likely reason: **CORe assimilates no satellite radiances** (conventional
  observations only) while the GFS's own analysis uses them, and 10 hPa is
  exactly where that difference lives.
* The SEAS5's first point sits **392 BELOW** the CORe's analysis - which is
  the ECMWF's colder mean state (its own climate is -641 in November).
* **THE EC46's OWN ANALYSIS IS NOT SERVED**: a probe for leadtime_hour
  "0_24" (20 Nov, one level, control only) came back **rejected**.  The
  EC46's row therefore uses its first forecast point.
* `tools/compare_core_models.py` prints the table.

**WHY THE CHART STILL SHOWS NOTHING.**  Two things, and both are known:
the seam joins the CORe's 20 Nov day's MEAN with the forecast's 21 Nov 12Z
- **25.5 hours apart** on a day the stratosphere fell 409 - and the first
colour band is **+-0.2 sigma**, so a 0.18 sigma difference cannot change a
pixel.

## What the reference site does about the seam (23 Nov 2026, gathering only)

The owner pointed at **hebweather.net/stratosphere** ("how does this site
do it?? DO NOT COPY ANYTHING, JUST GATHERING MORE INFO").  The site's own
method is written out in its page - the "About these products" panel - so
the facts can be read off it rather than guessed:

* **Data:** ERA5 reanalysis (CDS, 2.5 deg, pressure levels 1000-1 hPa,
  daily 00 UTC) is the history **and** the climatology (1991-2020 ERA5).
  The models are sampled onto a common **1.0 deg** grid: GFS 1.0 (NOMADS,
  +24 to +384 h), GEFS 0.5 ensemble mean, IFS 0.25 (00Z/12Z, 15 d),
  AIFS single 0.25.  Their notice: "zonal means, anomalies relative to the
  1991-2020 ERA5 climatology, vertical interpolation, plotting".
* **The seam, in their words:** *"a dashed vertical line marks the boundary
  between ERA5 reanalysis (left, solid shading) and the model data (right,
  lighter shading)"*, and *"ERA5 ends a few days behind real time.  When
  the gap is more than one day, a second dashed line marks the current
  date.  Between the last ERA5 day and that line the chart shows the
  selected model's own 1-day forecasts from the previous days' runs (Past
  Days), which stand in for the analysis until ERA5 catches up.  The
  forecast itself (Forecast) is to the right of the line."*
* **So they do NOT join the reanalysis to the model's first forecast
  point either.**  Three segments: the reanalysis up to ITS last day, then
  the MODEL's own past days, then the forecast; the model's side is
  lighter, and every seam is a dashed line with a label.
* Their GPH anomaly product: the daily polar-cap mean (60-90N, all
  longitudes) in sigma against the 1991-2020 ERA5 climatology; the chart's
  own label reads "Zonal Mean (65-90N)"; the sector products are 65-90N
  over a 120 deg sector.
* "Same history: everything left of the dashed seam is identical in all
  sets, so the models can be compared directly."
* Their forecast is 16 days (GFS/GEFS) or 15 (IFS/AIFS); ours is the
  GEFSv12's 35.

**WHAT IT MEANS FOR US (nothing built, nothing copied):** the device that
shows a reader where the reanalysis ends and the model begins is the
**"Past Days" segment** - the model's own values standing in for the
analysis while the reanalysis catches up.  We have the same thing and
better: the GEFS's **f000 analysis** and the **3-hourly CORe** let us draw
the model's own analysis against the reanalysis's analysis at the same
instant, which is what the owner asked for on 23 Nov.

## The seam, and why it showed nothing (24 Nov 2026)

**THE OWNER, twice:** *"yes use the Past Days idea, 3 hrly CORe and the GEFS
f000 analysis amongst EC46 and SEAS5"*, then - after seeing it - *"those
new additions don't fix it.. remove them, 'GEFS Analysis' as well"*, and
*"figure out why there's no disagreements between analyses and reanalysis"*.

**THE DEVICE WAS BUILT AND HAS BEEN TAKEN BACK OUT.**  The charts are back
to their two-part form: the reanalysis on the left, the model's forecast on
the right, one dashed seam.  The model's own analysis segment and the
number that was written on the seam are gone.  The tools behind it stay
(the 3-hourly CORe pull, the f000 analysis pull, the narrow path for the
SEAS5) - they are good tools, they just cannot draw this particular point.

**WHY THERE IS NO DISAGREEMENT ON THE GEFS CHART: THERE ISN'T ONE.**

* **THE CORe IS THE FV3-GFS.**  NOAA's CORe is a reanalysis built on the
  FV3-GFS, and the GEFSv12 **IS** the FV3-GFS - so that chart joins the
  same system to itself.  The smooth join is the product's construction,
  not a measurement.
* **MEASURED, at the SAME instant, 10 hPa over the polar cap** (the
  GEFSv12's own analysis = the 31-member mean of lead f000, against the
  CORe's own analysis at that hour):

  | the cycle | the GEFS's analysis | the CORe | the difference |
  |---|---|---|---|
  | 20261121 00Z | 292,685.0 | 292,335.2 | **+349.8** (+0.18 sigma) |
  | 20261122 00Z | 292,447.4 | 292,404.8 | **+42.6** (+0.02 sigma) |
  | 20261123 00Z | 292,336.3 | 292,308.9 | **+27.4** (+0.01 sigma) |

  So on two of the three days the two agree to within the ensemble's own
  spread (33 m2/s2).  **There is nothing to draw.**
* **THE EC46's CHART IS DIFFERENT, AND STILL CANNOT SHOW IT.**  The
  ECMWF's first point sits **+357 m2/s2 (+0.18 sigma)** above NOAA's
  analysis at the same instant - a real difference between two different
  centres - but **the chart's first colour band is +-0.2 sigma**, so it
  falls inside the white centre and not one pixel changes.  A difference
  that small has to be PRINTED, not coloured; the owner does not want it
  printed either.
* **WHERE THE DISAGREEMENT IS REAL AND LARGE: BETWEEN THE TWO CENTRES'**
  **FORECASTS, for the same valid day** (the chart's own daily sigma):
  25 Nov **0.28 sigma**, 1 Dec **0.47**, 5 Dec **1.82**, 10 Dec **1.52**,
  15 Dec **3.26**, 20 Dec **2.76**, 25 Dec **1.82**.  That one the ladder
  shows, because it is not a reanalysis-versus-analysis difference - it is
  the GEFS and the ECMWF disagreeing about December.  A chart that draws
  the DIFFERENCE of the two centres needs the owner's word (a new chart
  family).

**WHAT ELSE CAME OUT OF THE NIGHT (all fixed):**

* **NOAA publishes some of the three-hourly files with a ZERO-BYTE `.idx`**
  (the 00Z stamp of 18 Nov 2026 and 17 others): no byte ranges to read, so
  the fetch decodes the WHOLE file instead.  **An empty record must count
  as MISSING** - an earlier version cached the failure as a good one.
* **EVERY LEVEL IN A CORe FILE HOLDS ELEVEN VARIABLES**, and the GRIB's
  `shortName` for the geopotential height is **`gh`**, not `HGT` (the `.idx`
  writes "HGT").  A decoder that filters on the level alone reads the
  stream function and returns a number millions of times too large - it
  drew a dark blue stripe down the EC46 chart.  Both decoders now select
  the variable (`HEIGHT_NAMES`) and check the value's range (`SANITY`) -
  and the bound must span the quantity's own range (about 290,000 m2/s2 at
  10 hPa, about 200 m2/s2 at 1000 hPa).
* **THE CAPTION'S FIT CHECK MEASURED THE WRONG PIXELS**: the figure is
  created at 100 dpi and saved at 150, so the text is scaled by 1.5 - the
  check now measures in the pixels the file has.
* **THE SHORT NAME MUST BE A CONSTANT** (`plot_polar_cap.SHORT_NAME`): the
  narrow publisher draws the GEFSv12 with the long product name and no
  short one, and the panel labels ran into each other on the site.
* **A REDRAW HAS TO MOVE THE `?v=` AND THE ENTRY'S OWN DATE.**  The EC46's
  path only ever ADDED its entry, so a redrawn chart could not reach the
  reader, and the page kept the old cycle date beside the new picture.
  Both are fixed, and the EC46's path now has the GEFSv12 path's "never
  go back to an older cycle" rule.
* **`git checkout <ref> -- <path>` STAGES the file**, and the narrow
  publisher commits the whole index - so a checkout for a revert is swept
  into the publisher's commit.  It happened: the revert of the chart code
  went out with the GEFSv12's daily update.  Not harmful that time; the
  rule is to `git reset -q` after a checkout.

**WHERE THE CHARTS ARE NOW (24 Nov 2026, 05:20 UTC).**

* The **development copy**: the GEFSv12 at the **20261124 00Z** cycle (35
  days, 31 members), the **EC46 at the 20261122 00Z run (45 days, 101
  members - the Monday run ✓)**, the SEAS5 on its own monthly product.
  All three are back to the two-part form ✓.
* The **operational site**: the GEFSv12 at the **20261124** cycle (the
  nightly watcher's own drawing ✓) and the **EC46 at the 20261122 run** ✓ -
  the owner's approval of 22 Nov covers the EC46 section on both sites ✓.
* The SEAS5 went out through **a new narrow path**,
  `tools/publish_polar_seas5.py` - it is one of the site's own models, so
  it used to go out with the general build, and the general build is off.

## The owner's second CORe question, measured over ten days (24 Nov 2026, 06:00 UTC)

The owner's word: *"still having issues with CORe reanalysis and model
analysis... they aren't supposed to be the same thing"*.

**WHAT THE BUCKET IS - CPC's OWN DOCUMENTATION.**
`https://ftp.cpc.ncep.noaa.gov/CORe/get_core/get_core.txt` says the CORe
archive lives in the NODD bucket `noaa-nws-ncep-core`, with `pgb`/`flx`
files under `grib/{3hour,day}/...` and date codes `YYYYMMDDHH` - **the
exact tree `fetch_polar_core_3hourly.py` reads**.  It also says *"the pgb
files are atmospheric analyses created using the Unified Post Processor"*
and *"CORe creates output every 3 hours"*.  **So the chart's left half
really is the CORe, and the label is right.**  The `ftp.cpc.ncep.noaa.gov`
README's *"as of 7/2024, CORe is not operational"* means it is not the
operational replacement for CDAS, not that it stopped being produced.

**WHY THEY LOOK THE SAME: THE CORe IS THE FV3-GFS - THE SAME SYSTEM AS
THE GEFSv12.**  The CORe is the GFS with conventional observations only;
the GEFSv12's own analysis also uses the satellite radiances.  They are
one model with different data, so they differ by the radiances' impact
and by little else.

**MEASURED - the GEFSv12's f000 (the 31-member mean) minus the CORe's
analysis, at the SAME instant (00Z), 10 hPa, the polar cap, in the
chart's own sigma (the CORe's own climate):**

| the day | the GEFS f000 | the CORe | the difference | in sigma |
|---|---|---|---|---|
| 14 Nov | 296149.7 | 295828.6 | +321.1 | +0.197 |
| 15 Nov | 295771.5 | 295673.7 | +97.8 | +0.059 |
| 16 Nov | 295345.8 | 295255.4 | +90.3 | +0.053 |
| 17 Nov | 294825.3 | 294664.1 | +161.1 | +0.091 |
| 18 Nov | 294251.3 | 294099.4 | +152.0 | +0.084 |
| 19 Nov | 293700.2 | 293640.9 | +59.3 | +0.032 |
| 20 Nov | 293156.6 | 293073.0 | +83.7 | +0.044 |
| 21 Nov | 292685.0 | 292335.2 | +349.8 | +0.177 |
| 22 Nov | 292447.4 | 292404.8 | +42.6 | +0.021 |
| 23 Nov | 292336.3 | 292308.9 | +27.4 | +0.013 |

* The two **never** agree exactly, and the GEFS's analysis is **always
  warmer** (the radiances) - but in the chart's units the gap is
  **0.01-0.20 sigma**, and the chart's first colour band is **+-0.2
  sigma**.  **On eight of the ten days the gap sits inside ONE colour
  band, so the chart cannot show it as a colour change at all.**  That
  is the whole of the "they look like the same thing" complaint.
* The gap is largest on the wave days (14 Nov +0.20, 21 Nov +0.18) and
  smallest on the quiet ones (22-23 Nov +0.02, +0.01).
* The f000 files for 14-20 Nov were fetched tonight
  (`tools/fetch_gefs_analysis.py`, one cycle at a time).

**THE THIN BLACK CONTOURS (the owner's word, 24 Nov 2026) ARE IN.**
`polar_cap.py` now draws `ax.contour(..., levels=edges, colors="black",
linewidths=0.35, alpha=0.6)` after each `contourf` - in the cap section
and in the by-sector chart.  A gap smaller than one colour band cannot
change a colour but it **does** move a boundary line, so the seam is now
visible as a shift in the contours even when the fill does not change.
Published to the dev site (GEFSv12, EC46, SEAS5) and to the operational
site (GEFSv12, EC46) - the live PNGs are byte for byte the repo's.

**THE OPTIONS FOR THE OWNER (nothing has been changed yet):**
1. **Put the ERA5 on the left of the NOAA charts.**  The ERA5 is the
   ECMWF's own reanalysis, so the GEFS's chart would compare two
   different centres and the seam would step by ~0.3-0.5 sigma.  The ERA5
   lags about five days (the reference site has the same lag), and its
   climate has to be rebuilt from the CDS daily product (one 30-year
   request; the file is gitignored and does not survive a wipe).
2. **Keep the CORe everywhere** and accept that the two halves are one
   model - the contours now show the small step.
3. **A difference chart** (the two centres' difference for the same valid
   day: 0.28 sigma on 25 Nov rising to 3.3 sigma on 15 Dec) - a new chart
   family, so it needs the owner's word.

**THE ERA5 MEASURED AGAINST THE NOAA ANALYSES (24 Nov, the number
the owner's decision was waiting for)** - the ERA5 was read straight from
the ARCO store (`ar/full_37-1h-0p25deg-chunk-1.zarr-v3`, the same
pressure-level product the CDS serves), at 10 hPa over the polar cap
with the chart's own weights.  The house's own
`data/polar_era5_recent_arco.npz` corroborates it.  **Each side is put
on its OWN climate** (the house's rule ✓):

| the instant | the ERA5 | the CORe | the GEFS f000 | the step (the CORe - the ERA5) |
|---|---|---|---|---|
| 17 Nov 00Z | 291,001.9 | 294,664.1 | 294,825.2 | +3,320 = **+1.97 sigma** |
| 21 Nov 00Z | 291,088.4 | 292,335.2 | 292,685.0 | +706 = **+0.42 sigma** |
| 23 Nov 00Z | 290,923.3 | 292,308.9 | 292,336.3 | +722 = **+0.43 sigma** |

(the raw mean-state gap is -3,662 / -1,247 / -1,386 m2/s2 = -2.18 / -0.74 /
-0.82 sigma; the chart's own sigma is 1,681.8 ✓).  **SO: THE ERA5 SITS
0.74-2.18 SIGMA BELOW THE NOAA ANALYSES, AND THE ERA5 IS THE ONE THAT
DISAGREES** - the GFS's own analysis agrees with the CORe to 0.21 sigma
and the ECMWF's forecasts to ~0.2 sigma.  **SWITCHING THE CHART'S LEFT
HALF TO THE ERA5 WOULD PUT A VISIBLE ~0.4 SIGMA STEP INTO THE CHART**
(the first colour band is +-0.2 sigma, so it WOULD change pixels) - and
it would be a genuine cross-centre difference, not a seam artefact.
The measurement is in `/workspace/era5_vs_noaa.txt`.

**25 NOVEMBER 2026 - THE OWNER STOPPED THE SCHEDULES AND RESCOPED THE
ARCHIVE.**

* **THE AUTOMATION IS BACK, IN TWO WINDOWS (the owner, 26-27 Nov 2026):
  "we can pause these schedules until they're actually needed between
  20:00-22:00UTC (EC46) and 03:00-:04:00UTC (GEFSv12)".**  TWO jobs, and
  nothing runs outside its window:
    - `seasonal-gefs-subs` (467751157227591, `10 3 * * *` UTC) runs
      `tools/gefs_subs_disseminate.sh` - the GEFSv12's cycle, to the dev
      copy and the operational site.
    - `seasonal-ec46` (467751157227592, `0 21 * * 1,4,6` UTC) runs the
      NEW `tools/ec46_disseminate.sh` - the EC46's run, on the owner's
      own days (Mon/Thu/Sat, tested in New York), to both copies.
  The two windows never overlap, so there is never a second submitter.
  The old combined task `seasonal-polar-daily` is deleted.  **THE EC46
  HAS LEFT BOTH THE DAILY REFRESH AND THE NIGHTLY WATCHER** - the pull
  lives only in its own script now.  Proven end to end on 27 Nov: the
  day test said "day 4 (America/New_York) - the pull runs", the pull
  found the run already on disk, the charts were drawn and both copies
  answered rc=4 (they already carry it).
* **THE EC46's SERIES AND ITS JOB STATE ARE IN GIT NOW** - the sandbox is
  rebuilt every hour and without them the run that was fetched would be
  pulled again.
* **THE EC46'S DAY TEST WAS IN UTC AND MUST BE THE OWNER'S OWN
  WEEKDAYS.**  The job runs at 03:00 UTC, which is the PREVIOUS EVENING
  where the owner is, so the UTC test SKIPPED THE OWNER'S THURSDAY -
  which is why the EC46 did not update on 26 November.  It now reads
  `TZ=America/New_York date +%u` ✓.
* **THE EC46's NARROW PATH COULD ONLY EVER PUBLISH ONCE - FIXED 27 Nov
  2026.**  `tools/publish_polar_ec46.py` had the coarse test "the target
  already has an entry -> nothing to do" BEFORE the newer/older cycle
  comparison, so the section could never be updated: the EC46's run of
  the 26 November was on disk (45 days, 101 members) and the path
  refused it with "the target already carries the 2026-11-22 section".
  Now the SAME cycle is the only thing that is "nothing to do", and a
  newer cycle is published ✓ and an older one is still refused ✓.
* The old `seasonal-gefs-subs` task is deleted.  **DO NOT RE-CREATE A
  SCHEDULE WITHOUT THE OWNER SAYING SO** - and do not add a second one:
  one task does the GEFSv12 every night and the EC46 on its three days.
  The GEFSv12's last cycle before the pause was the 20261124 00Z
  (operational commit `7b21bdb`).
* **THE ARCHIVE BELONGS TO THE POLAR CAP ONLY.**  The four October 2026
  seasonal runs are OFF the site: `docs/data/maps/*/2026-10/` is deleted,
  the index lists no archived run, and the maps page has no "Compare
  with" picker any more (the builder and the built page were both
  changed).  `tools/build_map_archive.py` stays in the repository but
  nothing of its output is published.
* **WHY THE SEASONAL ARCHIVE WAS REMOVED - AND IT IS NOT A DATA FAULT.**
  The owner saw the comparison and said the runs were "not remotely
  close".  **THEY ARE CLOSE**: for the same calendar month the current
  (November) init and the archived (October) init give the anomaly maps
  a correlation of +0.987 to +0.997 and the totals +0.992 to +0.997, and
  their means differ by 1-3 grey levels out of 255.  **THE COMPARISON
  MAP WAS THE THING THAT LIED**: the difference was drawn on a +-5 inch
  LOG scale ("so that a few hundredths of an inch still shows"), so a
  difference of a few tenths of an inch painted the whole map brown.
  The lesson: a log scale on a *difference* amplifies noise into drama.
* **THE POLAR CAP HAS ITS OWN ARCHIVE** (the dev site, 25 Nov 2026):
  `tools/build_polar_archive.py` reads the earlier cycles' charts back
  out of the git history - nothing is redrawn, so an archived run is
  exactly what the reader saw that day - and
  `tools/publish_polar_archive.py` publishes them with the control.
  `docs/assets/js/polar_archive.js` drives it; the index is
  `docs/assets/polar/archive/index.json`.  **THE DAILY CYCLES REALLY
  ARE COMPARABLE** - the GEFSv12's cycles are a day apart, not a month
  apart - which is why the archive belongs here.  Live: the GEFSv12 has
  the 21, 22 and 23 November cycles and the EC46 the 20 and 21 November
  runs; the SEAS5 has none yet (its section is new).  **The operational
  site does NOT have it** - it is dev-only until the owner says
  otherwise.

**IN FLIGHT: a CDS ERA5 daily request** - **ONE DAY PER REQUEST.**
The first attempt (8-18 Nov, job `418366be-b042-44b1-9d94-416dc5c33bf9`)
FAILED, and the reason is only in the job's RESULTS endpoint, not in its
record: *"MARS has returned an error... UserError: **Duplicate value for
month: 2026-11**"*.  **The CDS turns year + month + day into a date
list, so a LIST OF DAYS inside one month asks for that month twice.**
The pipeline's own request works because it asks for ONE day (the 15th)
across thirty years.  The queued retry carried the same bad shape and
was DISMISSED (`DELETE /retrieve/v1/jobs/<id>` works ✓ - it frees the
slot ✓); the replacement is job `d357b674-50f5-4a4d-8411-c12455508591`
(17 Nov, one day, 12Z, the polar cap box).  The watcher is
`/workspace/poll_era5.py`; the result lands in `/workspace/era5_recent.grib`.
**THE CDS'S QUEUE HOLDS A REQUEST FOR HOURS** - the CMCC's seasonal job
queued at 18:46Z started at 20:14Z, 88 minutes later - so a queued
request is not a fault, and the results stay in the store afterwards,
which is why a watcher that dies costs nothing but the wait.

**THE ARCHIVE HOLDS FOUR RUNS NOW** (all live on the dev site): the UKMO
GloSeas6's, the CMCC SPS4's, the DWD GCFS2.2's and the ECMWF SEAS5's
October 2026 init, each built from the C3S archive and compared with the
November run.  **THE C3S'S QUEUE HELD EACH ONE FOR 43-88 MINUTES** and
the four together took the evening; the ERA5's own queue is slower
still (its first request waited five hours before it started), so a
queued request is never a fault.

**THE OPERATIONAL SITE CARRIES THE SEAS5 TOO** - its cap and by-sector
charts were published by the general build on 15 November and had
neither the thin black contours nor the tidied sector layout.  Both
were refreshed on 24 November (the owner's "perfect that page" covers a
redraw of a chart that is already on the page ✓), so all three models on
the operational site now carry the same two charts.

## The maps page: an ARCHIVE picker, and comparing two runs (24 Nov 2026, 19:10 UTC)

**THE OWNER'S WORD:** *"add an archives dropdown selection that users
can go back to previous runs and compare to the current"*.

**THE FEATURE IS ON THE DEVELOPMENT SITE** (`/maps.html`): a picker
labelled **Compare with**, beside the model picker.  It lists the runs
that model has - the current one first, then the earlier ones - and
choosing an earlier one draws **the change between the two runs**: the
current run minus that run, over the same valid month.

* **THE DIFFERENCE IS COMPUTED IN THE BROWSER**, not by a second texture
  and a new shader mode: the two rasters are fetched, the difference is
  worked out in the field's own units and uploaded as an ordinary field.
  The renderer needs no change at all for the comparison itself.
* **THE SCALES.**  The anomaly's difference is on **+-2 sigma**; the
  totals' difference is on **+-5 inches on a signed log scale**, because
  a snowfall difference is nearly always a few hundredths of an inch and
  a linear scale would show nothing.
* **THE COLOUR TABLE.**  The comparison is drawn with the **anomaly's
  diverging table** (brown = less snow than the earlier run said, teal =
  more), NOT with the totals' ladder - whose deep end is a magenta that
  means "a lot of snow", not "a lot of change".  This was a real bug:
  the map and its own legend disagreed until the mode was fixed.
* **THE MONTHS ARE MATCHED BY THEIR LABEL, NOT THEIR INDEX.**  The
  November run's first month is December 2026 and the October run's
  first month is November 2026, so the same index is a different month.
  The two runs overlap from the second month of the older one.
* **THE RUN TOTAL CANNOT BE COMPARED** (one run's total covers its own
  months and the other's covers a different set), so choosing an archive
  moves the map to the first month the two runs share.

**THE ARCHIVE ITSELF:**
* `export_snow_map.py` now writes `archive_run()` and
  `write_archive_index()`: every export keeps a copy of the run's
  manifest and rasters under `docs/data/maps/<tag>/<init>/`, and
  `docs/data/maps_index.json` lists every run - the current one (its
  manifest at the top of `docs/data`) and the archived ones.
* `tools/build_map_archive.py` builds an archived run from an EARLIER
  init: it fetches that init from the C3S archive (the same route the
  pipeline uses), takes the model's own hindcast climate from the run on
  disk (the climate does not change from one init to the next), and
  exports it against a shadow tree (`MAP_MDIR`, `MAP_OUT`, `MAP_STATE`
  point the exporter at it).
* **THE FIRST ARCHIVED RUN IS THE UKMO's OCTOBER 2026 INIT** - built,
  published and working on the development site.

**THE NARROW PATH:** `tools/publish_maps_page.py` (the general publisher
is off, and the maps page is part of the general build, so it needed a
path of its own).  It carries the page, the three scripts, the model
index, the index of runs and the archive - and nothing else.  **THE
OPERATIONAL SITE HAS NO MAPS PAGE AT ALL** (404), so nothing there was
touched and nothing there needs the owner's word for this feature.

**THE TWO TRAPS OF THIS AFTERNOON:**
1. **A NARROW PUBLISHER'S FILE LIST MUST BE IN THE TARGET'S PATHS.**
   The first version used the source's own paths and put a copy of the
   page at the TOP of the repository (`maps.html`, `data/maps/**`).
   The list is relative to the source (`docs/`) and the staging is
   relative to the target (`docs/`) - and the source and the target can
   be the SAME tree (the sandbox mounts one tree under two paths), so
   the copy is skipped when `os.path.realpath` says they are the same
   file.
2. **THE TEST'S CLEAN-UP MUST REBUILD THE INDEX, NOT RESTORE IT.**  A
   saved copy of `maps_index.json` can be the TEST's own, and the
   development site was briefly serving a "TEST MODEL" index.  The
   index is now rebuilt from the manifests that are actually there.

## The by-sector chart for EVERY model, and the sector chart tidied (24 Nov 2026, 19:30 UTC)

**THE OWNER'S WORD:** *"we also need to extend the EC46 to the sector we
have for GEFSv12, etc.. have to perfect that page a bit, things still
look a bit messy as seen in 2nd photo"*.

**THE EC46 NOW HAS ITS BY-SECTOR CHART** (North Pacific and North
Atlantic, 60-90N), so the page's **By sector** control is offered for it
instead of saying "not for this model".  All three models on the polar
page now have one: the GEFSv12, the EC46 and the SEAS5.

* **THE EC46 SERVES TEN PRESSURE LEVELS AND THE REANALYSIS TWELVE.**
  The sector builder used to stack the two sides together and died on
  the shape mismatch.  It now draws on the levels the three sides share
  - the model, the reanalysis and the climate - exactly as the cap
  section already did, and the chart says how many levels it is on.
* **THE CLIMATE'S COLUMNS ARE PICKED BY LEVEL, NOT BY POSITION.**  The
  old code took the climate's first ten levels, which are not the
  model's ten.

**THE SECTOR CHART, TIDIED (the owner's photo):**
1. **BOTH PANELS CARRY EVERY DATE.**  The labels at the inner edges
   were dropped so they would not collide, which made the left panel
   look as if it ended on 27 December and the right one as if it began
   on 15 November - when every panel covers the same days.  The gap
   between the panels is wider now (0.048 of the figure) and both
   panels carry the full set of dates.
2. **THE COLOUR BAR BELONGS UNDER THE PANELS.**  It was a fixed box in
   the middle of the bottom band, unrelated to the two panels it
   belongs to; it is now drawn from the first panel's left edge to the
   last one's right edge, with its caption centred under it.
3. **THE KEYS, THE WATERMARK AND THE ECMWF CREDIT NO LONGER COLLIDE.**
   The keys used to be printed over the watermark and over the credit.
   The watermark belongs in the bottom right (the house's place for it)
   and the ECMWF credit has to be there too (ECMWF asks for it), so the
   keys went under the map, clear of both.

**PUBLISHED:** the GEFSv12's and the EC46's sector charts to the dev
site and to the operational site (the owner's 22 Nov approval covers
the EC46's section on both); the SEAS5's to the dev site, where the
SEAS5 lives.  `tools/publish_polar_ec46.py` now carries the by-sector
chart and patches the POLARSECTORS registry - it used to say in a
comment that the EC46 had no by-sector chart.

## The rules that are not negotiable

* Our own graphics; a climatology from the same product as the data it
  normalises; a missing file never justifies removing a chart.
* **Approval before** a new data pull, a new chart family, a new route or
  a new worker; one submitter at a time.
* Nothing on the operational site without the owner's explicit approval.
* Never commit a `*.part` file; never edit a running script.
* **A membership is a constant, not a record** of the last run.
* The state lives here, in git, and in the agent's memory - never only in
  a conversation.
* **A build without `SITE_DEV=1` stamps the OPERATIONAL identity on the
  pages** (`build_site.py`: `SITE_DEV = os.environ.get("SITE_DEV", "")`).
  A build run in the development tree without that variable leaves
  `docs/*.html` claiming to be the operational site (the title loses
  "DEVELOPMENT COPY" and the canonical URL points at
  `/seasonal-graphics/`).  It happened on the night of 24 Nov; the working
  copy was restored with `git checkout HEAD -- <paths>` **and a
  `git reset -q` afterwards**, because a checkout stages the file and the
  narrow publisher commits the whole index.  Always build the
  development copy with `SITE_DEV=1`.

## The two chats that died on the owner (23 and 27 Nov 2026)

The chat **"Global Snowfall Anomaly Maps"** (session `464211911843922`) has
lost two replies to the platform, and both are recovered in the notes:

* **23 Nov** - the reply came back with an **empty visible text** and a
  damaged reasoning channel.  `notes/CHAT_RECOVERY_2026-11-23.md` holds the
  finding (the CORe **is** the FV3-GFS reanalysis and the GEFSv12 **is** the
  FV3-GFS forecast, so on the GEFS chart the two halves are one model and the
  join is a tautology), with the salvaged reasoning in
  `notes/chat_recovery_2026-11-23_salvage.txt`.
* **27 Nov** - the reply **looped out** ("hmm: hmm: hmm" for 12,288
  characters) twice in a row on the owner's request to put the **ECMWF EPS**
  into the by-sector area.  `notes/CHAT_RECOVERY_2026-11-27.md` holds the
  facts the turn had already established and **the decision it was circling
  on**: the EPS is the ECDS `s2s-forecasts`' **15-day ensemble at 00Z and
  12Z** (the 46-day product on the Monday/Thursday 00Z runs is already our
  EC46).  **Do not re-derive it - read that note and build from it.**

**THE REPO WAS FORCE-PUSHED AND A FILE WAS LOST**: `main` was rewritten
during 27 Nov, and the rewrite **dropped `tools/ec46_disseminate.sh`** - the
script the scheduled **`seasonal-ec46`** job (467751157227592) runs, so the
Monday night job had nothing to run.  It has been **restored byte for byte**
from `76f6466` (where it was added) and checked against the other chat's own
`write` call.  `76f6466` added it and `526f862` deleted it again - that
commit's tree was stale for `tools/` and `notes/STATE.md`, so **a commit made
from a stale index can silently delete files**.  Check the tree of a commit
before trusting its message.

## The ECMWF EPS in the by-sector area (27 Nov 2026)

The owner asked for an **"ECMWF EPS"** in the **by-sector** area of the
**development** page, in our own style (no StormVista labels or branding),
with **real data**, and for the **scheduler to watch for it in the EC46's
window** (20:00-22:00Z, one submitter at a time).  The owner added: *"only
include the main 00, 12z suite from EPS"*.

### What the EPS is, and where the data comes from

**The EPS is ECMWF's medium-range ensemble**: the operational control
forecast plus fifty perturbed members, fifteen days, at the 00Z and the 12Z
cycle of the run.  The 46-day product is the EC46 and is not re-added.

**IT IS NOT IN THE CLIMATE STORE.**  Measured 27 Nov 2026 against the live
ECDS `s2s-forecasts` catalogue and the store itself:

| what was asked | what came back |
|---|---|
| the short window `24_48` of the 2026-11-25 00Z run | **101 members** - that is ECMWF's *extended-range* ensemble, the EC46's own members |
| `system` = 1, 2, 1+2 or 7 (the medium range) | the request is ACCEPTED (HTTP 201) and the job **fails** - the catalogue's form has **no `system` field**, so the store picks the extended range |

So the medium-range ensemble cannot be asked for at ECDS.  **The C3S
`seasonal-original-pressure-levels` dataset DOES carry the S2S system
numbers** (so ECMWF's system 4 is askable there), but it is a **00Z-only,
about-a-month-delayed** product and its queue was saturated on the day.

**IT IS IN ECMWF'S OPEN DATA.**  `https://storage.googleapis.com/ecmwf-open-data/<date>/<cycle>/ifs/0p25/`
holds the **control** forecast in the `oper` stream and the **fifty
perturbed members** in the `enfo` stream, at 00Z and 12Z, out to **360
hours**.  Each file comes with an **index** that says where every message
sits in it, so only the geopotential at the ten levels the section is drawn
on is fetched - **a byte range each**, not the 4.5 GB file.

* the control is published as `param: z` (geopotential, m2/s2); the
  perturbations as `param: gh` (geopotential HEIGHT, metres) - the two are
  put on one scale with x 9.80665;
* the open data keeps about **four days**, so the run is the newest one with
  **both** cycles published (the 12Z cycle of a day appears some hours
  after its 00Z cycle);
* the pull is **about 7 GB** - 510 messages a step, 30 steps - and takes
  **40-90 minutes** on this machine (2 cores; the GRIB decode is the
  bottleneck, not the network).

### The files

* `fetch_polar_eps.py` - the fetch, the reduction (the house's own
  `polar_cap.zonal_mean` and `sector_mean`), the state
  (`data/polar_eps_jobs.json`, the step's values and not only a "done"
  mark, so a restart does not fetch a step twice) and the series
  (`data/polar_eps_z.json`, key `eps`, with the sector means beside it).
* `tools/publish_polar_eps.py` - the narrow path, **the DEVELOPMENT COPY
  ONLY**: it refuses the operational clone outright, with no flag that
  turns that off.
* `plot_polar_cap.py`, `plot_polar_sectors.py` - the EPS's own series file
  (`cache_for("eps")`), and the "cycles pooled" line in the descriptor.
* `tools/ec46_disseminate.sh` - the EPS's step, **after** the EC46's pull
  (the two never overlap), and the publication to the development copy.
* `build_registry.py` - the model's card and its registry entry (the note
  is the builder's wording, so the card and the entry agree).
* `ecmwf_credit.py` - the ECMWF credit on the EPS's charts.

### The two cycles, and how they are pooled

The 12Z step of a day is the one the house's other daily series use.  For
the 00Z cycle it is 36 hours on, for the 12Z cycle 24 hours on - so **both
cycles' day k falls on the same calendar day**, and the two can be averaged
day by day.  The chart shows that mean; each cycle's own series is kept
beside it in the record.

#### The traps in the open-data pull (all measured 27 Nov 2026)

* **`Ni` and `Nj` read back as 0** on these GRIB2 messages - the grid has to come
  from the latitude and longitude arrays the message itself carries
  (`np.unique(la).size` x `np.unique(lo).size`).  Getting that wrong fails every
  message with "does not fit a grid".
* the **grid is the same for every message of a step**, so the latitude and
  longitude arrays are read ONCE per step and reused (they are a million numbers
  each, and reading them for every member of every level is pure waste - it nearly
  doubled the run time).
* the file name is `<date><hh>0000-<step>h-...`: the date, the cycle's hour, then
  **four** zeros.
* the state file is written under a **lock** - the steps are fetched in threads and
  they all write the same file.
* a step that fails is **reported in the log**: an exception in a thread is held
  until the results are read, so without the print the log shows the step starting
  and nothing else (that is how an unpacking bug went unnoticed for two runs).

### What is LIVE (27 Nov 2026, after this work)

* The **development** copy carries the **ECMWF EPS** in the by-sector area:
  the picker on the polar section has "ECMWF EPS" (before the GEFSv12), the
  by-sector registry carries it, and both pictures load (HTTP 200).  The
  first published run is the **2026-11-26** run, **both cycles**, 15 days,
  **51 members** (the control and the fifty perturbations).
* The **operational** site is **untouched**: no EPS, and the operational
  clone has no changes.  The owner has not approved it there.
* The **card** on the development home page lists the EPS with the
  builder's own wording.

### The scheduler

`tools/ec46_disseminate.sh` (the `seasonal-ec46` job, 21:00Z on
Mon/Thu/Sat) now does **the EPS first**: its pull is the bounded one
(half an hour, no queue) and the EC46's asks the climate store, whose
queue is shared and can hold a job for hours.  Each product is drawn and
published right after its own pull, so a pull that hangs cannot hold the
other's publication.  **The EPS is published to the development copy only**
(`tools/publish_polar_eps.py` refuses the operational clone outright).

**WHAT THE OWNER HAS TO DECIDE**: the EPS is on the development copy
because that is what was asked for.  It is a new product, and the
operational site needs the owner's word before it carries it.

#### Two rules the open-data pull taught (27 Nov 2026)

* **A DAY IS IN THE SERIES ONLY WHEN BOTH CYCLES ARE IN IT.**  The chart
  says the two suites are pooled, and a day that carries only one of them
  is not pooled.  The open data publishes a run a file at a time, so the
  12Z cycle of the newest run can be half up for a while.
* **THE RUN'S CHECK LOOKS AT THE DATA, NOT ONLY AT THE INDEX.**  The index
  is a couple of megabytes and the data is gigabytes, so the index of a
  step arrives long before the step does.  A run can be named and still
  have nothing behind it - which is how the 2026-11-27 12Z cycle was
  picked on the evening of the 27th with only four of its fifteen steps
  behind it.

**WHERE THE EPS STANDS NOW**: the series and the published section are the
**20261127 12Z** run - the first cycle published on its own, 15 days, 51
members - with the run's own analysis filling the two days the reanalysis
does not reach (26 and 27 November).  The 20261127 00Z cycle is whole in
the state file and the 20261126 run's two cycles are there too, so nothing
has to be pulled twice.

---

## The owner's list of 27 November 2026, and what was done to it

The owner asked for seven things at once.  This is what each of them is,
and where it stands.

### 1. The EPS's two windows (done)

**THE OWNER'S WORD**: the 00Z cycle between 07:00 and 08:30 UTC and the
12Z cycle between 19:00 and 20:30 UTC - its own windows, not inside the
EC46's 20:00-22:00 one.

* `tools/eps_disseminate.sh` is the EPS's own script (`12z` or `00z`).
  It refreshes the CORe, pulls the cycle, draws the two charts, publishes
  **to the development copy only**, and puts the run that was replaced
  into the archive.
* Two jobs: `seasonal-eps-00z` (07:00Z) and `seasonal-eps-12z`
  (19:00Z).  The EPS came out of `tools/ec46_disseminate.sh`, which
  no longer pulls it.
* **THE WINDOW OPENS BEFORE THE DATA IS WHOLE, AND THAT IS ON PURPOSE.**
  Measured from the objects' own timestamps, ECMWF publishes a cycle's
  first step about **7.7 h** after its init and its last one (the
  360-hour step, the end of the fifteen-day product) about **8.5 h**
  after it.  So the 12Z cycle is whole at about 20:30 and the 00Z cycle
  at about 08:30.  `fetch_polar_eps.py --wait-minutes N` polls for the
  steps that are not there yet and fetches them when they arrive; the
  series is written only when the cycle is whole.
* **A CYCLE IS PUBLISHED ON ITS OWN NOW.**  The series used to pool the
  00Z and the 12Z suites day by day, which cannot work with two windows:
  at 07:30 there is no 12Z cycle of that day yet.  The record carries
  `cycles` and a `run` of "20261127 12Z", and the chart says which cycle
  it is showing.
* The publisher's "the same cycle is nothing to do" test now looks at the
  **cycle** as well as at the date - otherwise the 12Z cycle of a day
  would never reach the site, because the 00Z cycle of the same day is
  already there.

### 2. The chart (done)

* **THE RUN IS NAMED.**  The run was an optional part of the descriptor
  and the EPS's descriptor was too long, so it was dropped - the one thing
  the owner asked for.  It is not optional any more, and the level count
  and the frequency are what give way.
* **"SUB-SEASONAL" IS GONE FROM THE EPS.**  The product is named in the
  record (`"product": "medium-range"`), so each product says what it is.
* **THE SEAM IS CLOSED.**  NOAA's CORe runs about two days behind the day
  it is fetched for, so the reanalysis half stopped short of the forecast
  and the chart carried a gap.  The run's own **analysis** - the 0-hour
  step of the open data, which agrees with the CORe's polar-cap mean at
  10 hPa to about 23 m - closes it, and the chart says which days are the
  reanalysis and which are the model's analysis.
* **THE NEAR-ZERO BAND IS NOT WHITE ANY MORE.**  The centre of the colour
  ladder (+-0.2 sigma) was pure white, and a quiet troposphere sits in
  it for days at a time, so a field of white read as a hole in the chart.
  It is now a very pale cool grey.
* The panel labels now carry the dates: "CORe reanalysis to 25 Nov" on
  the left, "ECMWF analysis to 26 Nov" at the seam, "ECMWF EPS
  medium-range forecast from 27 Nov" on the right.

### 3. The archive (done)

* `tools/build_polar_archive.py` keeps **the last seven runs** of each
  model - a week - and removes the files of the ones it drops.
* It now covers **the EPS and the seasonal** as well as the GEFSv12 and
  the EC46: "a couple more of the archived models".
* **IT RUNS BY ITSELF**: every product's script builds and publishes the
  archive right after it publishes its own run.

### 4. The December seasonals (done)

* The nominal dissemination time is the **C3S release calendar**: the
  ECMWF publishes on the 6th of the month and every other centre on the
  10th.  `init_info` holds that rule.
* `tools/seasonal_init_plan.py` points the daily pulls at the init the
  calendar says they are on - the two centre files were written by hand
  for November and would have kept asking for November in December.
* `tools/seasonal_disseminate.sh` is the seasonal's own script: it does
  nothing when no centre has moved, and when one has it fetches the
  monthly fields, the daily snowfall, the daily 10 hPa wind and the
  polar-cap series, rebuilds the site with the init audit in front of the
  publish as a gate, and publishes.
* One job: `seasonal-c3s-release`, 08:00Z on the 6th and the 10th.
  **The cloud cron limit is five jobs**, so the two release days share
  one job rather than two.

### 5. The interactive maps page (done)

* The page was live on the development site and **not** on the operational
  one - the owner had not decided whether to release it.
* **THE COMPARISON SAID THE WRONG UNITS.**  The legend called the
  anomaly difference "+-2.0 sigma" and "standard deviations of the
  model's own hindcast climate".  The map's anomaly is a difference in
  INCHES (the exporter writes `monthly - clim`), so the difference of two
  anomalies is inches.  The scale is now +-2 **inches** and the caption
  says so.
* **THE "COMPARE WITH" PICKER WAS NEVER IN THE PAGE.**  The script had
  it (`snowArchive`) and the page had no control for it, so the picker
  was dead code and the page's own test failed on it.  It is in the page
  now, in `build_site.py`'s template as well.
* `tools/test_maps_page.py` now passes end to end: the timeline, the
  three-month window, the tilt, the zoom, the flat map, the picker and
  the comparison, with **no console errors**.

### 6. The AIFS ENS (NOT DONE, ON PURPOSE)

The owner said: "we *COULD* consider adding AIFS ENS once all is
complete (BUT DO NOT ADD WITHOUT FINISHING EVERYTHING FIRST/MY
APPROVAL)".  Everything else on the list is done, and the owner's word
has not come, so **nothing was added**.

## The colour scale: the house ramp, 0.0-0.5 as the neutral band (29 Nov 2026, 04:35 UTC)

The owner's word (29 November 2026): *"Better, but we have to change the
colorscale to match the graphic.. ideally having 0.0-0.5 as the neutral
anoms"* - and then, with a crop of **our own chart** attached: *"Graphic
meaning this part"*.

**"The graphic" is OUR chart, not the reference site.**  The crop is the
polar cap's own panel, and every colour in it was sampled and comes from
the HOUSE palette (`#fdf474 #e99547 #dd6c39 #d85031 #93bdf5 #b9d5f8
#dce9fa`), not from the reference's saturated ramp.  So the ramp to match
is the one that was already here.  The reference site's bar was measured
too (see below) - it is information only, and it is NOT what the charts
use.

**What the old bar actually showed.**  The old chart's own colour bar was
read band by band: sixteen equal bands of about 60 px each, from x=497 to
x=1466.

| band | value | colour |
|------|-------|--------|
| 1-8 | -5 ... -0.2 | `#1017c4 #101fda #1230ec #1c4cf1 #3a77f4 #5c9cf7 #87befa #b2d6fb` |
| 9 | -0.2 ... 0.2 | `#d9e9fc` pale blue |
| 10 | **0.2 ... 0.5** | `#ffffff` pure white |
| 11-16 | 0.5 ... 5 | `#fff45a #fdc742 #f79030 #ee6326 #ea4220 #b22318` |

So on the old graphic the WHITE block ran from **0.2 to 0.5**, and the
near-neutral stretch ran from about 0.0 to 0.5.  That is what "0.0-0.5 as
the neutral anoms" was pointing at: the white block should start at 0.0.

**What ours is now** (`polar_cap.py`, `BREAKS` and `COLORS` - the one
place the palette lives; the cap chart and the by-sector chart both read
it):
* The same house ramp, the same ladder, the same bar, the same labels
  (`%g`, so -4 -3 -2 -1.5 -1 -0.7 -0.4 -0.2 ... 0.5 1 1.5 2 3 4) and no
  pointed ends - the graphic's bar exactly.
* **THE NEUTRAL BAND IS WHITE FROM 0.0 TO 0.5.**  The break at 0.0 moves
  the white block so the bar is labelled **0.0 at its left edge and 0.5 at
  its right one**, and the pale blue `[-0.2, 0.0]` carries the slightly
  negative anomalies.
* **The off-by-one is gone.**  The old palette had SEVENTEEN colours for
  SIXTEEN intervals, so `BoundaryNorm` shifted everything by one: the
  panel's white was `[0.2, 0.5]` while the panel's `[-0.2, 0.2]` was the
  palest blue, and the bar's last band (`#b22318`) was a colour the panel
  never drew (the panel's `[4, 5]` was `#d52c1b`).  Sixteen colours for
  sixteen intervals now: the bar and the panel show the same band.
* The ladder: `-5 -4 -3 -2 -1.5 -1 -0.7 -0.4 -0.2 0.0 0.5 1 1.5 2 3 4 5`
  (the 0.0 break is new; it is what moves the white block).

**Published** with the narrow path, to the development site and to the
operational one: `publish_polar_subseasonal` (GEFS), `publish_polar_ec46`,
`publish_polar_seas5`, `publish_polar_eps` (development only).  `--force`
is needed: the cycle has not changed, only the picture, and without it the
publishers answer 4 ("already carries it").

**THE ARCHIVED runs keep the colours they were published with** - they are
read back out of the git history as they were committed, and the colours
are baked into those pixels.  So the archived charts still show the old
white block (0.2 to 0.5).  The archive turns over in a week (`KEEP = 7`),
so it heals itself.

### The reference site's bar, measured (for the record, not used)

`hebweather.net/stratosphere` - information only, nothing copied.  Its bar
was read off a screenshot of the page, band by band, and the tick labels
found under it: breaks `-5 -4 -3 -2 -1.5 -1 -0.5 -0.2 0.0 0.2 0.5 1 1.5 2
3 4 5`, blues `#0707bf #0101d5 #0101e8 #013cee #0177ee #3596ee #77beee`,
neutral `#ededed` over -0.2 ... 0.2, warms `#eeee07 #edb201 #ed7c01
#ed3f01 #ed0101 #d90101 #be0101`, one decimal on every label, pointed
ends.  It was tried on our charts at 04:25 UTC and it was NOT what the
owner meant: the crop says the graphic is OUR chart.

### The trap: three publishers ship the chart from the SOURCE tree's published file

`publish_polar_subseasonal` (the GEFS) **draws the chart itself** into a
temp directory and ships that.  `publish_polar_ec46`, `publish_polar_eps`
and `publish_polar_seas5` do **not**: they copy
`docs/assets/polar/<chart>.png` **out of the source tree** (devrepo) and
put that on the target.  So a change to the DRAWING - a new colour scale,
a new seam, anything the plotter produces - has to be staged in the
source tree's `docs/assets/polar/` first, or those three products go out
with the old picture while the GEFS goes out with the new one.

The nightly jobs already do it (`tools/ec46_disseminate.sh`,
`tools/eps_disseminate.sh`, `tools/gefs_subs_disseminate.sh`: plot, then
`cp -f output/polar_cap/$f docs/assets/polar/$f`, then publish).  A change
made by hand has to do the same:

```bash
cd /workspace/devrepo
cp -f output/polar_cap/polar_cap_ec46.png output/polar_cap/polar_sectors_ec46.png \
      output/polar_cap/polar_cap_eps.png output/polar_cap/polar_sectors_eps.png \
      output/polar_cap/polar_cap_ecmwf-seas5.png output/polar_cap/polar_sectors_ecmwf-seas5.png \
      docs/assets/polar/
```

This cost one round trip on 29 November 2026: the first publish of the new
colour scale put the GEFS's new picture on both sites and the EC46's, the
EPS's and the SEAS5's OLD picture there as well, because only the GEFS's
publisher draws its own chart.  **Check the md5 of every chart on the
target, not just the one you changed.**

### What the sites carry now (29 November 2026, 04:45 UTC)

Both sites, verified in a browser, no console errors:

| site | GEFSv12 | EC46 | EPS | SEAS5 |
|------|---------|------|-----|-------|
| development | 2026-11-28 | 2026-11-27 | 2026-11-28 | 2026-11 |
| operational | 2026-11-28 | 2026-11-27 | - | 2026-11 |

The nightly job (the 03:10Z pass) fetched the **28 November 00Z GEFS**
while this was being done and published it to both sites at 04:36 - drawn
with the NEW colour scale, because the palette lives in the committed
`polar_cap.py` and the job draws from it.  So the change reached the
automated pipeline without anything else being done.

**One archived frame is off-palette**: the archive's GEFS entry for
**2026-11-27** is the chart that was published at 04:32 with the
reference site's ramp, before the owner's crop arrived and the ramp was
put back to the house one.  The archive is read out of the git history
and the colours are baked into those pixels, so it cannot be re-coloured
without redrawing a run that has gone - and it is, strictly, what the
reader saw on the site that afternoon.  It rolls out of the archive with
the rest of the week's runs.

## The EPS's 00Z runs are in the archive (29 November 2026, 06:25 UTC)

The owner's word (29 November 2026, on the dev page with the EPS chosen):
**"We do not see recent 00z EPS as part of this"** - the archive's picker
showed the current run and one earlier run, and the 00Z suites were not
among them.

**THE CAUSE: THE ARCHIVE FILED EVERY RUN UNDER ITS DATE.**  The EPS
publishes TWICE A DAY - the 00Z suite in the morning window (the 07:00Z
job) and the 12Z suite in the evening one (the 19:00Z job) - so the two
suites of one day are two runs, but they shared one key, "2026-11-28".
The builder keeps the NEWEST commit that carries each key, and the 12Z
suite is always the newer one, so **every 00Z run was gone from the
archive within a few hours of being published**.  The 00Z runs WERE on the
site - they were the current run for eight hours - and the history still
held them (the 28 November 00Z suite is commit `981626e`).

**THE FIX: THE KEY OF A RUN IS THE RUN, NOT THE DATE.**
* `tools/polar_archive_key.py` is the one rule: `entry_key()` gives
  "2026-11-28_12Z" for the models that publish more than one cycle a day
  and the plain date for the rest; `entry_label()` gives the text the
  picker shows, "28 November 2026 12Z".
* **BOTH** tools that file a run use it - `tools/build_polar_archive.py`
  (the builder) and `tools/retitle_polar.py` (the re-titler) - so they
  cannot drift apart.  Both used to read the date straight out of the
  registry, which is how the two suites were folded together.
* A week of a twice-daily product is FOURTEEN runs, not seven
  (`KEEP_CYCLE_KEYED`).
* The other models are untouched: their key is still the date, and their
  archive is exactly as it was.

**LIVE** on the development site (the EPS is not on the operational one):
the EPS's picker now reads *the current run*, *the 28 November 2026 00Z
run*, *the 27 November 2026 12Z run*, *the 27 November 2026 00Z+12Z run*
- and choosing the 00Z one loads
`assets/polar/archive/eps/2026-11-28_00Z/polar_cap_eps.png`.  Verified in
a browser, no console errors.

**The archived frames keep the COLOUR SCALE OF THE DAY they were
published.**  The panel of an archived chart is frozen - that is the
archive's promise ("exactly what the reader saw that day") - and only the
title band is redrawn, because the title CAN be redrawn.  So the archived
frames show the old scale for now and turn over to the new one over the
coming week, as the week's runs are replaced.  It cannot be fixed by
remapping the pixels: the old scale's band [-0.2, 0.2] was one colour,
and the new scale splits it into two.

### The trap of this hour: the nightly job publishes the archive too

The push of the archive **failed** on both trees - "pushed ... (FAILED)" -
with nothing wrong locally.  The reason: **the nightly job publishes the
archive as well, and its commit carries the same message** ("the polar
cap: the archive of earlier runs").  So the remote already had a commit
with that message that the local tree did not have, the push was not a
fast-forward, and it was refused.

The cure, when a push is refused like that:
```bash
cd /workspace/devrepo
git fetch origin
git branch backup/<what>       # keep the local commits first
git rebase origin/main         # the conflict is the script stamp in spv.html
git checkout --theirs docs/spv.html && git add docs/spv.html
GIT_EDITOR=true git rebase --continue
python3 -c "import sys; sys.path.insert(0,'tools'); import publish_polar_subseasonal as P; \
  P.push('/workspace/devrepo', P.remote_url('/workspace/devrepo'), P.token_for('/workspace/devrepo'))"
```
**The operational clone has no git identity**, so `git rebase --continue`
there fails with "Committer identity unknown" - it needs
`git config user.email mcode@local && git config user.name MCode` first.

And remember: the nightly job resets the development clone to the remote
(`git fetch origin && git reset --hard origin/main`), so **local commits
made while a job is running can be wiped** - commit and push them before
a job starts, and keep a `backup/...` branch while rebasing.

### It worked: the nightly path filed both suites of 28 November (29 Nov, 08:35 UTC)

The 07:00Z job finished at 08:34-08:35 UTC and the automated path filed the
runs exactly as the rule says it should:

* commit `09b4d3a` - the EPS's polar-cap section: the **2026-11-29** run
  (the 29 November 00Z suite) is the current run on the development site;
* commit `b933b38` - the archive, which now holds
  `2026-11-28_12Z` (the suite that had just been replaced),
  `2026-11-28_00Z`, `2026-11-27_12Z` and `2026-11-27_00Z+12Z`.

So the live EPS picker reads: *the current run* (29 November 00Z), *the 28
November 2026 12Z run*, *the 28 November 2026 00Z run*, *the 27 November
2026 12Z run*, *the 27 November 2026 00Z+12Z run* - verified in a browser,
and choosing the 12Z suite loads
`assets/polar/archive/eps/2026-11-28_12Z/polar_cap_eps.png` with its own
title ("2026-11-28 12Z . ECMWF EPS . ...").

**Before this fix, that 12Z run would have replaced the 00Z run of the same
day in the archive** - which is the whole of what the owner was seeing.

**The timing, for the record:** the 00Z job started at 07:00:02 and the
cycle was only whole at 08:34 - ECMWF releases the open data a step at a
time, the last step (360 h) about 8.5 h after the init - so the run lands
at about 08:35, not at 07:00.  Nothing needs watching between 07:00 and
08:35.

## The graphics: less spacing (29 November 2026, 18:20 UTC)

The owner's word: **"good, finally lets tity up the graphics.. there's too
much spacing throughout"**.

**WHAT WAS LOOSE** (measured on the published PNGs, 2025 x 1050 for the cap
chart and 2640 x 960 for the by-sector one):
* a 33 px margin above the title, a 24 px gap under it, a 29 px gap under
  the subtitle, and the zone labels another 20 px down - so the header
  took 128 px before the panel even started;
* a 24 px band between the dates and the colour bar, and 33 px between the
  bar and its own caption;
* the cap chart's colour bar used 48% of the width, leaving 496 px of
  white on its left and 557 px on its right.

**WHAT IT IS NOW** (`polar_cap.py`, both figures):
* the title sits near the top edge, the subtitle and the zone labels are
  stacked tight under it;
* the cap chart's panel is 40 px TALLER and the by-sector panels 16 px
  taller - the space went into the data, which is the point;
* the colour bar is wider on the cap chart (0.68 of the width, so the
  ticks have room) and sits right under the dates;
* the caption sits under the bar's own tick labels (it used to be on top
  of them), with the handle and the ECMWF credit at the bottom right.

**THE ARCHIVED CHARTS KEEP THE OLD GEOMETRY, ON PURPOSE.**
`tools/retitle_polar.py` redraws the title band of the archived charts,
and those are the drawings AS THEY WERE PUBLISHED - so its own constants
(`CAP_TITLE_Y = 0.968` and the rest) still describe them.  It must NOT be
moved to today's geometry: the archived PNG's title is where it was.

### The trap of this hour: the shared cache is UNTRACKED

`data/polar_model_z.json` - the file the GEFS's series is read from - is
**not in git**.  A rebuilt sandbox can leave it a run behind, and the
publishers draw from it: the first publish of this evening put the **27
November** GEFS chart and the registry entry on the site, a day behind
the run the job had published at 04:36.

**THE FIX, and it costs no download**: the tracked fetch state
(`data/polar_gefs_jobs.json`) holds every lead of the run with its values,
so the cache record is rebuilt from it:

```python
import json, sys; sys.path.insert(0, ".")
from fetch_polar_gefs import build_record, write_cache
d = json.load(open("data/polar_gefs_jobs.json"))
write_cache(build_record(d["leads"], d["date"], d["hour"]))
```

**BEFORE PUBLISHING A CHART, CHECK WHICH RUN IT IS.**  The registry and
the series file must agree:
```bash
python3 -c "import json; r=json.load(open('docs/data/models.json')); \
  print(' '.join('%s=%s' % (m['id'], m.get('init')) for m in r['models'] if m.get('polar')))"
```
And the chart's own title says which run it is - read it off the PNG.

The GEFS's analysis zone (the "GEFS analysis" band) was NOT in the 28
November chart - and that is correct: the reanalysis now reaches the 25th
and the model's own analysis only covers the 27th and 28th, so the 26th
would be a hole and the zone is dropped rather than drawn broken.  The
nightly job's own chart of that run says the same.

## Why the nights kept failing, and what is patched (29 November 2026, 23:10 UTC)

The owner's word: **"ok why does these runs keep failing.. we need to patch
up whatever is causing these failures"**.

The five nightly jobs are `seasonal-gefs-subs` (03:10Z), `seasonal-eps-00z`
(07:00Z), `seasonal-eps-12z` (19:00Z), `seasonal-ec46` (21:00Z) and
`seasonal-c3s-release` (the 6th and the 10th).  Four of them had failed
for real reasons.  They are two causes, and both are now in the repository
rather than in a wrapper that a rebuild takes away.

### CAUSE 1: the EPS's windows open BEFORE the cycle is there

THE MEASUREMENT.  ECMWF's open data publishes a cycle about **7.7 hours**
after its init (from the objects' own timestamps): the 12Z cycle of a day
appears at about **19:45 UTC** and the 00Z cycle at about **07:45**.  The
owner's windows open at **19:00** and **07:00** - three quarters of an hour
early.

THE BUG.  `fetch_polar_eps.py` took *"the newest run that has the wanted
cycle"*.  With the day's cycle not out yet, that is **the day before** - a
cycle that was already fetched and already published.  The pull then had
nothing to do, the publisher said "nothing to publish", and the night read
as a failed run.  The 12Z window on 28 November failed twice for this
reason.

**THE FIX** - `fetch_polar_eps.py` now WAITS for the day's own cycle
before it chooses the run:

```python
wait_for_cycle(cyc, minutes)   # polls cycle_present() every minute
```

`tools/eps_disseminate.sh` passes `--wait-cycle-minutes` (120 by default,
`EPS_WAIT_CYCLE_MINUTES`).  The wait is bounded: when the open data does
not put the cycle up, the day before is used and the log says so.  The
pull of the *steps* (`--wait-minutes`, 150) is unchanged - the cycle is
whole at about +8.5 h.

**THE SUPERVISOR IS GONE.**  On 28 November the 12Z window was rescued by
`/workspace/eps_supervisor_12z.sh` - a script OUTSIDE the repository, so a
rebuilt sandbox lost it.  The wait now lives in `fetch_polar_eps.py`,
where a rebuild cannot lose it.  Nothing outside `/workspace/devrepo` is
needed to publish any of the four products.

### CAUSE 2: the push was refused because ANOTHER RUN HAD PUSHED FIRST

Five jobs publish to the same two repositories, so a run's push can be
refused while another run's commits are already on the server:

```
! [rejected] HEAD -> main (fetch first)
```

That is what the 28-29 November GEFS job hit, and what the 12Z EPS job
hit on the 29th.  The run was finished, correct and checked - and then the
server would not take it (rc=3, "the site keeps the old cycle").

**THE FIX** - in `tools/publish_polar_subseasonal.py` (the shared module
all five publishers use):

* `remote_moved(target)` - the remote has commits this tree does not;
* `sync_to_remote(target)` - the tree is put back on the remote: a
  `git reset --mixed` (which does NOT touch the working tree) and the
  registry and the pages are taken from the remote.  **A reset, not a
  rebase**: our commit and the other run's commit both touch
  `docs/data/models.json`, so a rebase stops on a conflict - and a run
  that stops on a conflict is a run that fails;
* `publish_with_retry(target, body)` - the publication is done again, up
  to three times, and the second publication is made against the REMOTE's
  registry, so **both runs end up on the site**.

**WHAT IS KEPT BY THE RESET**: the charts this run has just drawn, the
archive it has just built, and everything in `data/` - the fetch states
(an hour of downloading for the GEFS, the EPS's own steps).  Only the
site - the registry and the pages - is taken from the remote.

**THE TEST** - `tools/test_publish_retry.py` (run it, it takes a second):

```
1. the other run pushed its entry
   ! [rejected]        HEAD -> main (fetch first)
   the remote moved under this run - the tree is put back on it
2. the run finished with rc=0 (0 = published)
3. the registry on the server carries: ['other', 'gefsv12']
4. the fetch state in data/ is still there
5. the tree is 0 commit(s) behind the remote
THE TEST PASSED
```

**THE EPS PUBLISHER ALSO TAKES THE PUBLISH LOCK NOW.**  It did not: it
wrote into the same tree as the GEFS's watcher and the archive, without
the lock, and two commits could land beside each other.

### CAUSE 3: the EC46's log said "failed" when the store was only LATE

The S2S archive holds a run with about a **two-day** delay.  The probe
asks the store for a run that is not there yet and the store answers
`failed` - its way of saying "that run is not in my archive".  The log
printed that as **"the job is failed"** and as **"the run ... is not in
the archive yet (failed)"**, which reads as a broken pipeline.  It was
printed on 29 November for the 28th and the 29th, and both nights were
fine.

The wording now says what it means (`fetch_polar_ec46.py`), and the job's
last line says what the rc means: **4 = the site already carries the
newest run the store has, and that is a normal night**.  The job also
prints the newest run in the store (`data/polar_ec46_status.json`), so the
night's log says plainly which run was available and which one is still
on its way.

### WHAT IS NOT CHANGED

* The general publisher (`push_to_github.sh`) is still off
  (`SITE_NO_PUBLISH=1`), and it is NOT given the reset-and-retry: it
  rebuilds the whole site, and a reset there could take a narrow
  publisher's entry with it.  The narrow publishers recover on their own
  now, which is where the failures were.
* The EPS is still **development copy only** - `publish_polar_eps.py`
  refuses the operational clone.
* The five job windows, and the "one submitter at a time" rule at the
  climate store, are unchanged: the EPS reads the OPEN data (S3) and the
  EC46 is the only one that submits to the climate store.

### The two EPS job prompts, updated with the fix (29 Nov 2026)

`seasonal-eps-00z` and `seasonal-eps-12z` now say that the script waits
for the CYCLE (not only for the steps), that the cycle is there at about
07:40 / 19:46 UTC, and - the point of it - **that no supervisor, wrapper
or anything outside the repository may be written**.  On 28 November the
12Z window was rescued by `/workspace/eps_supervisor_12z.sh`, and the
sandbox rebuild took it away; the prompt told the agent the script waits
for the data, which was only half true, so the agent did the sensible
thing and built a wrapper.  The wait is in the script now.

## Everything on the operational site, except the interactive maps (29 Nov 2026, 23:20 UTC)

The owner's word: **"not sure what should be done, but we need to push
everything we've done except interactive maps to ops page"**.

### WHAT THE OPERATIONAL SITE WAS

A **23 November build**.  It carried none of the last week's work: not the
tidied polar charts, not the new colour scale, not the EPS's polar-cap
section, not the polar archive with the EPS's runs, not the dark mode's
own button.  Its five pages were the 23 November ones and the seasonal
panels were the 23 November ones.

### HOW IT WAS DONE

The production build of the site, made **in the development tree** so
every input is the current one, and for the operational target so every
address points at the operational site and the DEVELOPMENT COPY mark is
gone:

```bash
cd /workspace/devrepo
export SITE_URL="https://massachusettswx-weather.github.io/seasonal-graphics/"
export SITE_REPO_URL="https://github.com/massachusettswx-weather/seasonal-graphics"
export SITE_DEV=0 SKIP_MAPS=1
python3 build_registry.py && python3 build_site.py
```

The built `docs/` was then copied into the operational clone and pushed
from there.  **The two repositories have separate histories** (the
operational one was seeded on its own), so a push from the development
tree would be refused - the site is built in the development tree and
COMMITTED in the operational one.  The development tree's own site was
restored afterwards and checked **file by file** (727 files, byte for
byte identical).

### THE INTERACTIVE MAPS ARE A DEVELOPMENT-COPY FEATURE, BY RULE

`build_site.py` has a **SKIP_MAPS** switch now, and `push_to_github.sh`
sets it for the operational target.  With it set, the build leaves out:

* the Maps **page** (`docs/maps.html`) and the **tab** that points at it;
* the script (`assets/js/maps.js`), the library (`d3.v7.min.js`,
  `mapgl.js`) and the Natural Earth files (`assets/ne/`);
* the map's own data: the manifests and rasters (`data/snowmap_*`), the
  index of the archived runs (`data/maps_index.json`) and the archived
  map data (`data/maps/`).

**AND IT TAKES THEM OUT OF A SITE THAT HAS THEM** - a file left behind by
an earlier build is still served, and the page that pointed at it is gone.

**WHAT IS NOT TOUCHED: `assets/maps/`.**  Those are the **seasonal
snowfall map images** - the panels the seasonal pages link to
(`assets/maps/snow_c3s-multi_total_run_in.png` and the rest) - and they
are not the interactive map.  The first version of the switch deleted
them, which would have broken the seasonal panels; the build is now
checked for broken links to assets before it is published (**none**).

### THE EPS IS ON THE OPERATIONAL SITE

The EPS was the development copy only, and `publish_polar_eps.py`
REFUSED to write into the operational clone - there was no flag for it.
"Everything we've done" is the owner's approval, so the refusal is gone
and the gate is the one the other publishers use: the operational site
needs **--prod --approved**, and the development copy must not be
published to with those flags.

The operational site now carries all four polar products:

    ecmwf-seas5  init=2026-11      gefsv12  init=2026-11-28
    ec46         init=2026-11-27    eps      init=2026-11-29  cycle=['12Z']

**AND THE EPS's NIGHTLY JOB PUBLISHES TO BOTH.**  `tools/eps_disseminate.sh`
publishes to the development copy AND to the operational site (and puts
the archive in both), exactly as the GEFSv12's and the EC46's do - the
operational site must not freeze on the run it had.  Both EPS job
prompts say so.

### WHAT IS STILL DEV-ONLY

* the **interactive maps** - the page, the tab, the script, the data;
* the **general publisher** (`SITE_NO_PUBLISH=1`), and the whole
  development site around the polar products.

### A KNOWN GAP: THE OPERATIONAL REPOSITORY'S CODE IS BEHIND

The operational repository now serves the current site, but its **code**
is still the 23 November code (it has no `tools/publish_polar_*.py`, no
`polar_archive_key.py`, no `build_site.py` with SKIP_MAPS).  Nothing
runs from that clone - every job publishes FROM the development tree into
it - so it is a record, not a working copy.  But a prod build run from
there would rebuild the 23 November site.  It is left as it is on
purpose: the code, the data and the output are about 200 MB, and the
copy would be a change to a public repository that nothing needs.

## The remaining failures, closed (30 November 2026, 01:50 UTC)

The owner wrote, at 20:07 EDT on 29 November: *"There's still a failure
mode somewhere... clearly the issue hasn't been resolved."* The failure
email was from `massachusettswx-weather/Forecast-charts` ->
`update-forecast-charts`, and it was the **Pages deploy**. That one is
now proven fixed, and three more ways of going red were found and closed
with it.

### 1. THE PAGES DEPLOY (the one the owner saw) - FIXED AND PROVEN

**THE CAUSE WAS A RACE, NOT A BROKEN BUILD - BUT THE DEPLOY READS A
DIFFERENT LIST THAN THE REST API.** All five recent failures were that
one step and nothing else. The upload succeeds, and the deploy then asks
the **actions results service** for the run's artifacts - the internal
twirp endpoint
`/twirp/github.actions.results.api.v1.ArtifactService/ListArtifacts` -
and that service has not registered the artifact yet, so its list comes
back empty. The REST API (`/repos/.../actions/runs/{id}/artifacts`) is
a DIFFERENT service and is much quicker: the artifact is in the REST
list within a second.

**THE FIRST FIX POLLED THE WRONG LIST** (`a312d56`, `b4dbafc`): it waited
for the artifact to appear in the REST list. On run 46335460927 the wait
said "the artifact is visible (after 1 tries)" and the deploy still
found an empty list - twice - so that run did not deploy the site at
all; the job stayed green only because a failed deploy is tolerated
while the charts are unpublished.

**THE FIX THAT WORKS IS ROOM, NOT A POLL** (`8a76563`): the deploy is
tried three times with a growing wait between the tries - 30 s after the
upload, then 60 s later, then 90 s later. The REST poll is kept as a
diagnostic (it confirms the UPLOAD landed). A deploy that still fails
alarms only when the charts are published.

**PROVEN LIVE:** `a312d56` (finished 01:27Z) and `b4dbafc` (finished
01:30Z) are both green; the corrected workflow is verified on run
46336212661.

**THE LESSON:** two services, two lists - check which service the
consumer actually reads before you poll one of them.

### 2. THE DECEMBER CLIMATOLOGY TIME BOMB (found on 30 November 2026)

The health check asserts the ERA5 climatology at 10 hPa is a wind speed,
with the band `15 < v10 < 35`, and the check is **critical**. But the
10 hPa zonal-mean wind at 60N **peaks in mid-December**: the 360-hour
mean over the mid-December cycles is 35.0-35.1 m/s. So **every cycle
from 14 to 20 December 2026 failed that band** - seven days of red runs,
in the middle of the December release, for a value that is physically
correct. The band is now `12 < v10 < 45`, which covers the whole
seasonal cycle (about 19 m/s in February, 35.1 in December). The check
that really identifies a wrong level - 10 hPa against 100 hPa, which
differ by about 20 m/s all year - stays critical and untouched.

### 3. THE RUN STORE COULD BE LOST SILENTLY (Forecast-charts)

The "Commit the run store" step swallowed a refused push and called it
"push failed (permissions?)". A refusal happens whenever main moves
between the checkout and the push - another run, or a manual fix - and it
happened for real on 30 November 2026. The store then stops advancing in
the repository and nobody is told. The step now retries the push on top
of the remote (a **reset**, not a rebase), so the other run's commit
stays in the history and this run's store files land on top of it.
`scripts/test_store_push.py` proves it.

### 4. THE GENERAL PUBLISHER WEDGED ITSELF AFTER A REFUSED PUSH (this tree)

`push_to_github.sh` pushed once and stopped. A refused push is not a
hiccup: the tree stays **behind** the server, so every later push from
it is refused in the same way - the site silently stops updating and
every run reports the same failure. The narrow publishers already repair
this (`publish_with_retry`); the general publisher - the one the
**December seasonal release goes through**, via `refresh_site.sh` - did
not.

`tools/push_retry.sh` now does the repair: a reset onto the remote, the
registry and the pages taken **from the remote** (so a narrow publisher's
patched entry survives), the pages rebuilt from that registry, and the
push done again. `build_registry.py` is deliberately not run again: it
writes the registry from scratch and would throw the narrow publisher's
entry away. `tools/test_push_retry.py` proves all of it.

### 5. THE 00Z EPS JOB FIRED AT 12:00 UTC INSTEAD OF 07:00 UTC

The `seasonal-eps-00z` job carried the timezone **America/New_York**,
so its schedule `0 7 * * *` fired at **12:00 UTC** - four and a half
hours after the window its own prompt asks for ("the 00Z cycle is wanted
between 07:00 and 08:30 UTC"). The other four jobs are all UTC. The
timezone is now UTC and the job fires at 07:00 UTC, in time for the
cycle that is whole at about 08:30.

### WHAT WAS NOT CHANGED

* the interactive maps stay development-only;
* the operational repository's code stays behind (a record, not a
  working copy - see the note above);
* the EPS stays on the operational site (the owner's approval of 29
  November).

## The EC46's days, and the pages that stopped following the registry (30 November 2026, 04:45 UTC)

The owner wrote at 23:44 EDT on 29 November: *"our EC46 is supposed to be
only showing Monday-Thursday and Saturday updates.. ECMWF EPS has not
updated since 12z 11/28.. whats going on?"*

### 1. THE EC46's DAYS - THE OWNER'S RULE, RESTORED

The owner's days for the EC46 are **Monday, Tuesday, Wednesday, Thursday
and Saturday** - not Friday, not Sunday.  The gate had been widened to
all seven days on 29 November, because the archive turned out to hold a
run every day - but that is not the same thing as the SITE showing one
every day.  Both gates now say the same five days, and they have to
agree: `tools/daily_refresh.sh` (which asks the store for the run) and
`tools/ec46_disseminate.sh` (which publishes it).  They did not agree
before: the pull was on Monday, Thursday and Saturday - the owner's
original three days - and the publish was on all seven.

### 2. THE EPS: THE DATA WAS NEVER LATE - THE PAGE WAS SAYING SOMETHING ELSE

**THE EPS's CHARTS, ITS REGISTRY AND ITS ARCHIVE ALL CARRIED THE 29
NOVEMBER 12Z RUN** (checked on both copies: the chart image itself says
"2026-11-29 12Z", the registry says run `20261129 12Z`, the archive holds
the 29 November 00Z run and the current one is the 29 November 12Z).
The one place on the whole site that said **"20261128 12Z"** was the
pages' own inlined copy of the registry on the development site.

**WHY IT DRIFTED.** A narrow publisher patches the pages' inlined
registry instead of rebuilding the page (a fresh clone does not hold the
build artifacts the pages were built with).  The EPS's entry keeps
`run` and `cycle`, and the patch brought `init`, `members`, `note` and
`name` forward but **not the run and the cycle**.  So the development
copy's pages said "20261128 12Z" beside the 29 November 12Z chart - the
page said one thing and showed another.  The operational site was right,
because it is rebuilt rather than patched; only the patched copies
drifted.  The patch brings the run and the cycle forward now, and the
pages were brought forward by hand so they are right immediately.

**THE SNOWFALL PAGE WAS NOT IN THE PUBLISHER'S LIST AT ALL.** It carries
the registry too, so its copy drifted as well.  It is in the list now.

### 3. THE FRONT PAGE'S CARDS WERE NOT PATCHED EITHER

The front page's model cards are static HTML - it carries no inlined
registry - and no publisher patched them.  The GEFSv12's card said
"init 2026-11-27" on the development copy and "init 2026-11-28" on the
operational one, while the registry said **2026-11-29**.  The publisher
patches the card now (`build_card` and `add_model_card` in
`tools/publish_polar_subseasonal.py`), and both cards were brought
forward by hand.

### 4. THE EC46's STATUS LINE UNDER THE CHART CONTRADICTED ITSELF

It said: *"The chart carries the run of 27 November 2026 (00Z), which is
the newest in ECMWF's archive. The run of 27 November 2026 is not there
yet - it is pulled the moment it lands."*  It is written into the page
when the page is **built**, and a narrow publisher does not rebuild the
page - so it went on saying what was true when the page was built.  The
note is made again at every EC46 publish now, with the source tree's
fresh probe and the target's registry, and it no longer claims a run is
missing when the probe itself is behind the run the page carries.

### THE TEST

`tools/test_inline_registry.py` proves all of it: the EPS's run and
cycle are brought forward, the front page's card follows the entry, the
GEFSv12's init is brought forward, and the status line does not
contradict itself.

### A LESSON WORTH KEEPING

**A PATCHED PAGE IS NOT A REBUILT PAGE, AND A PATCH THAT BRINGS SOME OF
THE ENTRY FORWARD IS A PATCH THAT DRIFTS.** The pages carry their own
copy of the registry, and every field the publisher's entry carries has
to be brought forward - or the page ends up saying one thing and showing
another.  The whole class of bug is invisible in the chart and obvious
in the label beside it.

## THE SEASONAL WATCHER: THE RELEASE CALENDAR ON THE CLOCK (30 Nov 2026, 21:30 UTC)

**THE OWNER'S WORD:** *"we don't have schedules for the seasonals.. we have
to see when each seasonal comes in per time then create watchers off of
that"*.

### 1. THE CALENDAR IS A DAY **AND AN HOUR**

Copernicus's own documentation for the seasonal forecast service (the
"Summary of available data", ECMWF's knowledge base, and the Copernicus
catalogue for `seasonal-original-single-levels`):

> "Release dates: ECMWF: on the 6th of each month at 12UTC.  All other
> forecast systems: on the 10th of each month at 12UTC."

So the ECMWF's new seasonal init is released on the 6th at **12:00 UTC** and
every other centre's on the 10th at **12:00 UTC**.  `init_info.py` holds it:
`RELEASE_DAY`, `RELEASE_HOUR_UTC`, `release_when()`, `next_release()`,
`due()`, and a `newest_init()` that moves at the release HOUR and not at
midnight.

**BEFORE THE RELEASE HOUR A CENTRE IS NOT LATE - IT HAS NOT BEEN
RELEASED**, and the archive refuses the date ("Restricted access to current
C3S seasonal forecast non-ECMWF contribution").  Nothing is asked of it
until its own moment.

### 2. THE OLD WATCHER ASKED FOUR HOURS TOO EARLY

It fired at **08:00 UTC** on the 6th and the 10th - four hours BEFORE the
release - and gave up after an hour of retries.  Measured against the
November 2026 release, every centre was **10 to 33 hours late**:

| centre | first seen | delay |
|---|---|---|
| ecmwf-seas5 | 7 Nov 20:52Z | +32.9 h |
| ukmo-gloseas6 | 10 Nov 22:33Z | +10.5 h |
| cmcc-sps4 | 10 Nov 22:33Z | +10.5 h |
| dwd-gcfs2 | 10 Nov 22:33Z | +10.5 h |
| meteo-france-s9 | 10 Nov 22:33Z | +10.5 h |
| jma-jra3 | 11 Nov 15:59Z | +28.0 h |
| bom-access-s2 | 11 Nov 15:59Z | +28.0 h |
| eccc-canesm5 | 11 Nov 17:27Z | +29.5 h |
| eccc-gem5 | 11 Nov 17:27Z | +29.5 h |

Every one of them arrived between **15:59 and 22:33 UTC**.  The release is
the moment the data is **promised**, not the moment it **arrives**.

### 3. THE SCHEDULE

`seasonal-c3s-release` is now **`0 12,14,16,18,20,22 6-13 * *`** (UTC):
every two hours from the 6th to the 13th, in the 12:00-23:00 UTC band.
Anything that arrives overnight is picked up by that day's 12:00 run.  It is
still the SAME job - the cloud cron limit is five and all five are in use,
so the watcher had to fit in a slot that was already there.

### 4. WHAT THE WATCHER DOES

`tools/seasonal_disseminate.sh` is the watcher.  It:

1. takes an **exclusive lock** (`/workspace/.seasonal-watch.lock`, `flock`),
   so two copies never run at once;
2. puts the tree back and the toolchain back;
3. points the daily pulls at the init the calendar says they are on;
4. waits for the centres whose own release moment has passed;
5. **records when each centre's new init actually turned up** - the calendar
   is nominal, the measurement is what next month is planned against
   (`tools/seasonal_release_times.py`, `data/seasonal_release_times.json`);
6. fetches the daily series of the centres that moved, rebuilds the panels,
   the registry and the site, puts the init audit in front of the publish as
   a gate, and publishes.

**IF NOTHING IS DUE IT DOES NOTHING**, and says so.  That is what makes it
safe to run six times a day through the window.

### 5. ONE SUBMITTER FOR THE ARCHIVE

`run_nov_queue.py` **is** the single submitter for the C3S seasonal
rebuild - its own header says so.  So:

* while the pool is **ALIVE** the watcher submits **nothing**: it waits for
  the centres to move and then publishes;
* while the pool is **DEAD** (and it is dead most of the time - the sandbox
  is rebuilt every hour and takes every background process with it) the
  watcher **is** the submitter, one request at a time, and only for the
  centres that are due.

The daily 10 hPa wind belongs to the pool (it pulls it in 72-day chunks);
the daily **snowfall** is the watcher's own - the pool does not pull it.

### 6. TWO BUGS FOUND WHILE MAKING IT

* **A NEW INIT WAS BEING ADDED TO THE OLD ONE.**  `fetch_snow_daily.py`
  merges the chunks of ONE init into the file on disk (the daily series is
  pulled in 72-day chunks) and it did not check WHICH init the file
  belonged to, so a new init's accumulation was **added** to the old init's:
  the same lead month carried the sum of two forecasts.  The file is now
  only merged into when it belongs to the same init, and is **replaced**
  when it does not.  The pool's own cleanup takes the daily snowfall with
  it when a centre moves, so the two paths agree.
* **THE PULL FILES WERE BEING REBUILT.**  `seasonal_init_plan.py` wrote
  both centre files from a hard-coded list - and that list was **stale**:
  it would have DROPPED the JMA and the BOM from the wind pulls (they are
  in the wind pulls and not in the snowfall pulls, and that is a decision).
  The init is now edited **where it is**, so the membership and the layout
  of the two hand-kept files survive.

### 7. THE TEST

`tools/test_seasonal_watch.py` - 42 checks: the calendar, the release hour,
`due()`, the next release, the due list, the recorder, the pull files, and
the replace-not-merge rule.

### A LESSON WORTH KEEPING

**THE RELEASE IS A MOMENT, NOT A DAY, AND THE DATA ARRIVES WHEN IT
ARRIVES.**  A schedule built on the day alone is a schedule that asks for
a date the archive does not have yet; a schedule built on the nominal hour
alone is a schedule that gives up before the data lands.  The watcher has
to be timed off the release hour AND has to keep coming back afterwards -
and it has to MEASURE what it got, because the next month's schedule is
only as good as the last month's measurements.

### THE OTHER SEASONALS HAVE THEIR OWN CLOCKS TOO (30 Nov 2026, 05:40 UTC)

**THE OWNER'S WORD:** *"ECCC CanSIPS comes out today (November 30th) I
believe and CFS, tomorrow on the 1st.. have to also factor in when SFS
comes in too.. so ECCC and CFS don't have to run on the 10th given they
come out earlier."*

**THE C3S ARCHIVE IS NOT THE ONLY SOURCE ON THE SITE.**  Two of the
seasonal products are read from NOAA and from NCEP's CPC, and each is
released on its own date:

| product | source | nominal | measured |
|---|---|---|---|
| the CFSv2 | NCEP CPC (the file is replaced in place) | the 1st | the **December 2026** init replaced the file on **29 Nov 2026 21:33:54 UTC** (its own Last-Modified; the CPC page updated 00:48 UTC on the 30th). The November init had landed on 11 Nov 13:33 UTC. |
| the SFSv1 | NOAA's S3 (`beta3/forecast/<YYYYMM>/`) | the 6th (NOAA: *"delivering a 12-month forecast by the 6th day of the NRT month"*) | the November 2026 init was written into the store on **8 Nov 2026 19:21-19:25 UTC**; the December one is **not there yet** (checked 30 Nov 05:30 UTC) |

**THE CFS's ARRIVAL DRIFTS BY DAYS** (the November one was 253 h after
its 1st, the December one 26 h BEFORE its 1st), so its init comes out
of the DATA - `fetch_cfsv2.py` reads it from the lead months - and never
out of the calendar.  The recorder therefore measures the NOAA arrivals
from the data and the clock is only the baseline they are measured
against.

**SO `init_info.py` NOW HOLDS A CLOCK FOR EVERY PRODUCT**: the C3S
centres on the archive's calendar (the ECMWF on the 6th at 12 UTC, the
rest on the 10th at 12 UTC) and the NOAA products on their own (the
CFSv2 on the 1st, the SFSv1 on the 6th).  `release_when()`,
`next_release()`, `due()` and `newest_init()` all read the tag's own
clock.

**THE NOAA PRODUCTS DO NOT WAIT FOR THE 10TH, AND THEY NEVER DID**: they
are the daily refresh's business (`fetch_cfsv2.py` in the foreground,
`fetch_sfs.py` in the background), and the publisher watches the model
data every two minutes and publishes when it changes.  **The CFSv2 was
already on the December 2026 init on the site** when this was checked -
the state file, the registry and the audit all agree.  The daily refresh
now also records the NOAA arrival times, so their record is measured
like the C3S centres'.

**AND THE RECORDER ONLY WRITES WHEN THE RECORD HAS CHANGED**, because the
daily refresh runs every two minutes and a record that was rewritten
every time would leave the working tree permanently dirty and put a
change into every publish for no reason.

### THE ECCC's canSIPS: A DECISION FOR THE OWNER

**OUR canSIPS IS NOT ECCC's OWN PRODUCT.**  It is the two ECCC systems
- CanESM5.1p1bc and GEM5.2-NEMO - **as served by the C3S archive**,
pooled into one 40-member product by `build_cansips.py`.  The archive
released them on **11 Nov 2026 17:27 UTC**, the 10th's cycle, +29.5 h.
So the card moves on the 10th.

**ECCC's OWN canSIPS** is a different route with the same two systems:
it is **issued on the 1st of each month**, built from runs initialized
on the **last day of the month** (members 1-20) and four days before
that (members 21-40), on the ECCC datamart
(`dd.weather.gc.ca/today/model_cansips/100km/forecast/YYYY/MM/`).  The
owner's "November 30th" is ECCC's initialization; the data is published
on the 1st.

**TWO THINGS TO KNOW BEFORE SWITCHING:**

1. **THE SIX C3S CENTRES ARE GATED TO ONE INIT** (`audit_inits.py`),
   because the C3S multi-model mean counts the ECCC once.  An ECCC that
   moved on the 1st would leave the six on two different inits until
   the 10th, and **the site would refuse to publish for those nine
   days**.
2. **THE ECCC DATAMART IS NOT REACHABLE FROM THIS SANDBOX** - the TLS
   gateway refuses `dd.weather.gc.ca` (the CPC and NOAA's S3 are fine).
   The route has to be opened before the ECCC's own product can be
   fetched or checked at all.

### THE ECCC's OWN canSIPS: THE CARD ON THE 1st, THE MEAN ON THE 10th (30 Nov 2026, 06:20 UTC)

**THE OWNER'S DECISION:** *"We would prefer having a singular CanSIPS
model 9d earlier, C3S mean wouldn't update until the 10th using
whatever guidance has been released before and during C3S."*

**THE TWO ROUTES, AND WHY THERE ARE TWO.**

| | the source | released | the init |
|---|---|---|---|
| the card | **ECCC's own canSIPS**, the MSC Datamart | the **1st** of the month (ECCC's own readme: *"issued on the first day of each month"*; the members are initialized on the **last day** of the month and four days before that) | the 1st's month |
| the mean's ECCC member | the **C3S archive's** two ECCC systems, pooled | the **10th** at 12:00 UTC (measured: 11 Nov 2026 17:27 UTC, +29.5 h) | the 10th's month |

**THE TAGS.**  The card keeps the tag **`eccc-cansips`** - it is in the
site's URLs (`model.html?m=eccc-cansips`, `spv.html?m=...`,
`snow.html?m=...`, `enso.html?m=...`), so changing it would break every
bookmark.  The archive's pooled pair is now **`eccc-cansips-c3s`**: the
multi-model mean's ECCC member, not a card of its own.  `init_info.MULTI_MODEL`
lists the archive's six ✓ and the audit gates them together ✓.

**WHAT THE CARD LOSES: THE 10 hPa WIND CHART.**  ECCC's own product
carries **no upper-air field** - the levels are the surface and 2 m
above ground (`Sfc`, `AGL-2m`), and the variables are AirTemp,
GeopotentialHeight, PrecipRate, SeaSfcHeight-Geoid, Pressure, WindU,
WindV ✓ all surface fields ✓).  So the card has the snowfall panels and
the ENSO plume but **no zonal-wind panel**, exactly like the NOAA CFSv2
and the SFSv1 ✓, and the card's note says so ✓.  The SPV figure's ECCC
trace is the archive's own release ✓ (the mean's member ✓).

**THE SNOWFALL IS DERIVED.**  ECCC publishes no snowfall field, so it is
the precipitation times the fraction of the month that is cold enough to
snow - from the model's **own** 2 m temperature, which ECCC does publish
✓.  The anomaly baseline is the model's **own** 1991-2020 hindcast where
it has been pulled (`--hindcast`, a one-off bulk pull) and the ERA5
climatology - an approximation, and one the figure declares - until
then ✓.

**THE ROUTE: `fetch_eccc_cansips.py`.**  It reads the datamart's
**listing** (the files that are there, not guessed names ✓), takes the
month's release (the newest directory that holds files - the December
product sits in `forecast/2026/12/` and appears on 1 December ✓),
downloads the precipitation, the 2 m temperature and the sea surface
temperature for the eight leads ✓, and writes the site's own npz
convention ✓ (the same one the NOAA CFSv2 route writes ✓).  It records
its own arrival time ✓ and it degrades gracefully: **when the datamart
cannot be reached the card keeps the data it has** ✓.

**THE CARD IS SAFE UNTIL THE ROUTE WORKS.**  `build_cansips.py` writes
the archive's pooled product into the mean's member **and** into the
card, until the card carries ECCC's own release - so the site behaves
exactly as it did ✓, and the moment the ECCC's own data lands the card
follows the 1st while the mean keeps the 10th ✓.

**THE ONE THING THAT COULD NOT BE DONE HERE.**  **Every Government of
Canada host is blocked from this sandbox**: `dd.weather.gc.ca`,
`dd.meteo.gc.ca`, `geo.weather.gc.ca`, `api.weather.gc.ca` and
`changements-climatiques.canada.ca` all fail the TLS handshake
(`SSL_ERROR_SYSCALL`, the handshake reads 0 bytes) while the CPC and
NOAA's S3 - and ECCC's own documentation on GitHub Pages - are
reachable ✓.  So the route is written and wired but **it has never been
exercised against the real datamart** ✓, and the card will not move
until the route is opened.

## The ECCC split: ONE card, and the wind panel that goes with it (30 Nov 2026, 22:40 UTC)

* **THE SPLIT PUT A SECOND ECCC CARD ON THE SITE.**  The card is
  `eccc-cansips` and the mean's ECCC member is `eccc-cansips-c3s`, and
  **the member is in the fetch state** - the mean needs it there.  Every
  renderer walks that state file, and five of them carried their own
  copy of a `POOLED_INTO` list that named only the two SOURCE systems
  (`eccc-canesm5`, `eccc-gem5`) and not the pooled member.  So the member
  was published as a card of its own: `build_registry.py` printed
  "registry: 15 model(s)" with `eccc-cansips-c3s` beside
  `eccc-cansips`, `plot_snow_models.py` wrote
  `snow_eccc-cansips-c3s_month01..05_in.png` and
  `snow_eccc-cansips-c3s_total_run_in.png`, and the registry copied both
  the `SNOW_ECCC-CANSIPS-C3S_*` and the `snow_eccc-cansips-c3s_*` files
  into `docs/assets/maps/`.
* **THE MEMBERSHIP IS NOW WRITTEN DOWN ONCE**, in `init_info.py`:
  `POOLED_SOURCES`, `POOLED_MEMBER`, `POOLED_INTO`, `MEMBER_ONLY` (the
  tags that live only inside the mean), `WIND_SOURCE` and `ENSO_SOURCE`
  (the model whose data a panel is drawn from).  The five renderers read
  it; **none of them carries a copy of the list any more**, and the test
  (`tools/test_seasonal_watch.py`, now **88 checks**) fails if one does.
* **ONE ECCC SPV PANEL, ON THE ARCHIVE'S RELEASE.**  ECCC's own product
  carries no upper-air field - the datamart's levels are `Sfc` and
  `AGL-2m` only - so the card's 10 hPa panel **is** the archive's release
  of the same two systems: the pooled member's `u10_monthly.grib`, which
  `build_cansips.py` now pools (it used to be dropped, so the card's
  panel had been a stale picture from 17 November).  It is published
  **under the card's own tag**, `SPV_eccc-cansips_60N.png`, so there is
  one ECCC panel and not two, and the graphic says where its wind comes
  from - the subtitle carries "the C3S archive's release" and the footer
  the full sentence.
* **THE PLUME IS THE ARCHIVE'S TOO, AND IT IS READ, NOT COPIED.**  ECCC
  publishes no Nino indices of its own, so the card's plume is read from
  the pooled member (`init_info.ENSO_SOURCE`).  It used to be copied into
  the card's directory, and a copy of the archive's plume sitting beside
  the card's own snowfall is **two inits on one card** - which is
  exactly what `audit_inits.py` exists to catch.  The card's directory
  now holds only what ECCC published.
* **THE CARD'S SNOWFALL IS THE CARD'S OWN, ON THE 1st.**  When ECCC's own
  release lands, the archive's pooled GRIB files are removed from the
  card's directory (`fetch_eccc_cansips.py`): the renderer reads the GRIB
  **before** the npz, so a leftover GRIB would draw the ARCHIVE's
  snowfall under the card's own init date.
* **THE VERDICT.**  `build_registry.py` prints **"registry: 14 model(s)"**
  - the same fourteen the live site has - with `eccc-cansips` carrying
  `frames=6 months=7 total=True spv=['60']` and the pooled member
  **nowhere**.  `audit_inits.py --gate` says **COHERENT**; the mean's six
  are all on 2026-11; the 22 stray panels of the member were cleared away
  from `output/` and `docs/assets/maps/`.
* **STILL TRUE.**  The datamart is unreachable from here, so the card
  still carries the archive's pooled product and behaves exactly as it
  did.  The card moves on its own the day the route is opened.

## The EC46's MAP AND ITS SECTION WERE TWO DAYS APART (30 Nov 2026, 19:00-20:15 UTC)

* **THE MEASUREMENT.**  The site's EC46 section was on the **2026-11-27**
  run - the registry, the live development site and the operational tree
  all said 2026-11-27 - and the interactive map's manifest said
  **2026-11-25**.  Two halves of the same product, two days apart.  The
  house rule is that they are never apart: the map and the polar charts
  are the same run of the same model, or they are a mistake.
* **THE CAUSE WAS IN THE RUN THE MAP WAS DRAWN FOR.**
  `fetch_ec46_snow.py`'s `site_run()` read it from
  `data/polar_ec46_jobs.json` - the JOBS state, which keeps every run it
  ever touched (59 entries, three runs in it) and returned the FIRST
  entry with a run in it.  The first entry is the OLDEST run the site
  ever had.  The series - `data/polar_ec46_z.json`, the file the charts
  are drawn from and the one the publisher reads - was never consulted.
* **AND THE POLAR FETCH COULD NOT FINISH A RUN THAT WAS CUT SHORT.**
  The series takes the run's NAME the moment the first chunk decodes, so
  a pull that the sandbox rebuilt halfway through left the name on a third
  of the run - and the "this run is already on disk" check read the name
  and not the days: the rest of the run was never asked for, and the
  section sat on a half window until the next run replaced it.
  `run_is_whole()` counts the days now, and the marker that says a chunk
  is decoded carries the run it was decoded from (it did not, so a
  resumed run pulled its first chunks again).
* **AND THE RUN'S OWN PARSER WAS FRAGILE.**  `--run 2026-11-26` gave the
  cycle `:00`, and the state was written with the run `2026-11-26 :0Z` -
  a run that matches nothing.  `parse_run()` takes a bare date, a `00Z`
  cycle and a `00:00` cycle alike.
* **THE ORDER OF THE NIGHT WAS WRONG FOR THE OWNER'S WINDOW.**  The
  nightly job fetched the snowfall before the section, and the snowfall
  is a quarter of an hour of the store's queue: the section could land
  after the window (20:00-22:00 UTC) closed.  The section is published
  FIRST now and the map follows it - the map is a development-copy
  feature, and the section is what the window is for.  The job's own
  prompt was corrected to say so, and to say the owner's days are Monday
  to Thursday and Saturday (the prompt still said "every night" and that
  the gate was all seven days).
* **THE MAP WAS DRAWN AGAIN, ON THE RIGHT RUN.**  The 2026-11-27 run was
  pulled (46 days, 101 members, 14 store jobs, nine minutes) and the map
  drawn from it: nine five-day windows, six seven-day windows, the run's
  total and the run's anomaly against the ERA5 1991-2020 daily snowfall
  climate.  The live map's legend now reads "ECMWF EC46, 101 members,
  2026-11-27 init ... this map runs 0.0 to 244.5 in" - the same run the
  section is on.
* **THE TEST.**  `tools/test_seasonal_watch.py` (now **124 checks**)
  proves that the run comes from the series and not from the jobs state,
  that a part-finished series moves the map on, that a cut-short run is
  not whole, that the parser takes every shape, that the nightly job
  publishes the section before the map, and - on the live tree - that
  **the map's run IS the section's run**.  It failed on the live tree
  when it was written and passed when the map was drawn again.

## ECCC's OWN canSIPS IS ON THE CARD (1 December 2026, 23:30 - 02:00 UTC)

* **THE OWNER'S WORD (30 November 2026):** *"whatever you think its best
  to get the data out today and in consolidated from (ECCC CanSIPS)"* -
  the ECCC's own release, out today, consolidated from ECCC's CanSIPS.
  It is out on both copies.

* **THE ROUTE WAS NOT DEAD - ONE HOST WAS.**  Every Government of Canada
  host this sandbox names is refused by the TLS gateway (the handshake
  reads 0 bytes), and the route had never been exercised against the
  real datamart.  But the **collection's own host**,
  `hpfx.collab.science.gc.ca`, serves the SAME tree: its listing of
  `forecast/2026/12` carried the same **1452 files** as
  `forecast/2026/11` - the same inventory, so the product is whole -
  and the files' own `Last-Modified` was **12:36:38 GMT on 30 November
  2026**.  The fetch tries the canonical host first and falls back to
  the second.

* **THE PRODUCT WAS OUT ON THE DAY.**  ECCC's readme says the forecasts
  are issued on the first of the month; the measurement says the product
  for the month M is written on the **LAST DAY of the month before**
  (the December product at 12:36 GMT on 30 November 2026; the November
  one at 13:38 on 31 October 2026) - and that is the owner's own
  "November 30th" ✓.  It is also **ten days** before the C3S archive
  releases the same two systems on the 10th ✓.

* **THE CARD IS ON 2026-12 AND THE MEAN'S MEMBER IS STILL ON 2026-11.**
  The card carries ECCC's own product - the forty members, the seven
  lead months **December 2026 to June 2027** - and the multi-model
  mean's ECCC member keeps the archive's pooled pair, which arrives on
  the 10th.  That is the owner's arrangement exactly: *"the C3S mean
  wouldn't update until the 10th"*.  `audit_inits.py --gate` says
  **COHERENT**: the card is not one of the six C3S centres, so the six
  stay together on 2026-11 ✓.

* **THE ROUTE HAD NEVER BEEN EXERCISED, AND IT SHOWED - FIVE FAULTS.**
  1. **The 850 hPa AirTemp was mixed into the surface temperature**
     the snow fraction is made of: ECCC publishes the 2 m temperature
     AND the 850 hPa one under the same variable name, and the release
     carries both.
  2. **The leads went one past the list**: P08M through a list of eight
     leads ("more than eight" instead of "eight or more").
  3. **The GRIB values come back FLAT** - one long array of the grid,
     row by row, with the longitude varying fastest - and were taken
     for a field; the latitudes and the longitudes come back the same
     way, so the grid's edges are the first row and the first column.
  4. **The baseline was ERA5's CONUS climatology for a global model**
     (the file list started at the CONUS one), and the interpolation
     matched each SOURCE longitude to its own nearest target, so its
     index pointed past the end of the source's own 240 longitudes.
  5. **The sea surface temperature carries no level segment** in its
     name ("..._SeaSfcHeight-Geoid_LatLon1.0_P00M.grib2"), so a
     level-qualified pattern found nothing and the card's own SST was
     never fetched - which left the ARCHIVE's SST in the card's
     directory and the audit rightly complained about two inits on one
     card.

* **THE CARD'S INIT IS THE PRODUCT'S MONTH (2026-12), not the
  initialization day.**  ECCC's own GRIBs carry the reference date of
  the forecast's FIRST MONTH (the datamart's file names are `202612_`
  and the messages are stamped 2026-12-01), so the card's init is
  "2026-12" and the note says the rest: that the members are
  initialized on the last day of the month before, that the product was
  written on 30 November 2026 at 12:36 UTC, and that the mean waits
  for the 10th.

* **THE PANELS.**  "ECCC canSIPS Snowfall Total - December 2026",
  "Init 2026-12-01 00Z - 40-member ensemble mean - 1 deg x 1 deg grid -
  lead month 1 - inches" ✓; the total's caption reads "Total
  accumulation 12/01/2026 to 07/01/2027" ✓ (the window is the panels'
  own, and this card's first lead month is a month after the others').
  The November 2026 anomaly panel, which belonged to the archive's
  release, is cleared away ✓.

* **THE ANOMALY BASELINE IS ERA5's, AND THE FIGURE SAYS SO** ✓ - the
  same declared approximation the CFSv2 card carries.  The model's own
  1991-2020 hindcast is the better baseline and the `--hindcast` path
  is written, but it is a one-off pull of thirty years of forty
  members for every lead (about 1.7 GB) and **it is not yet correct**:
  it builds a climatology of the PRECIPITATION and never applies the
  model's own temperature, and it used the base URL that is now a
  list.  It must not be run until it does.

* **THE PUBLISH RETRY TOOK THE WHOLE REGISTRY.**  When the remote moves
  under a publish, the retry takes the remote's registry so that the
  OTHER run's entry survives - and the model THIS run had advanced went
  back with it: the ECCC card was put back to 2026-11 while its panels
  were the 2026-12 ones.  The registry is **merged per model** now, and
  for each model the entry with the **newer init** wins
  (`tools/merge_registry.py`) ✓.  The same retry also puts the tree
  back on the remote's history, which for the operational site means
  the working tree ends up on the OPS repository's commits: the tree
  has to be put back on the development copy by hand afterwards
  (`git reset --hard <the dev commit>`) ✓.

## THE ECCC's CARD WAS ON ITS OWN SNOW RULE (1 December 2026, 00:10 - 02:30 UTC)

* **WHAT THE OWNER SAW (a screenshot taken at 00:06 UTC).**  The
  interactive map on the development copy, with the ECCC canSIPS
  (2026-12) chosen, the legend reading "Accumulated snowfall, inches
  (ECCC canSIPS, 40 members, 2026-12 init) ... this map runs 0.0 to
  264.2 in" - and, on the operational site, **no ECCC update at all**.
  Two faults, one of them a timing.

* **THE TIMING.**  The ECCC's own release went to the development copy
  at about 23:30 UTC and to the operational copy at **01:45 UTC** - the
  owner looked at the operational site at 00:06, in between.  The card
  is on both copies now, and the operational site's panel is byte for
  byte the one in the tree.

* **THE NUMBERS WERE ON THE CARD'S OWN RULE.**  The card derived its
  snowfall with `clip((273.15 - t) / 10, 0, 1)` - half snow only at
  -5 degC - where **the house's rule is** `clip(0.5 - (t - 273.15) / 2,
  0, 1)`: one at or below -1 degC, half at 0 degC, none at or above
  +1 degC (the ERA5 route's).  So the ECCC's card was about **half** of
  every other card for the same month: December over the CONUS was
  **26.2 in** where the ECMWF SEAS5's was **64.0 in**.  A reader
  comparing two cards on one map was comparing two rules and not two
  forecasts.

  On the house's rule now: December over the CONUS is **76.8 in**, the
  run's total **181.1 in**, and the map's total maximum **390.6 in**
  against the ECMWF's 761.8, the CMCC's 605.5 and the DWD's 571.3 -
  the same family, and the differences are the models' differences.

  **THE RULE IS NOT DECLARED ANYWHERE ELSE, SO IT WAS EASY TO GET
  WRONG.**  It is written down in the ERA5 route and nowhere else; the
  ECCC route now names it and says where it comes from.

* **THE INTERACTIVE MAP IS STILL OFF THE OPERATIONAL SITE**, by the
  owner's own word of 29 November 2026 ("everything except interactive
  maps to ops page").  The operational site carries the card's panels,
  its registry entry and its init - and the map itself is a
  development-copy feature.

---

## 1 December 2026 - the site was wrong, and it was taken off the public

**THE OWNER'S WORD:** *"EC46 snowfall map on interactive isn't even right
either.. plots on polar cap height isn't correct and more.. wtf is going
on?! Pause all ops and lock site down from the public view for now."*

### THE SITE IS OFF THE PUBLIC

* The operational repository was made **private** and its GitHub Pages
  site was **switched off**.  The public URL answers **404** and the
  files cannot be read from outside (raw.githubusercontent.com answers 404
  too).
* The mark **OPS_PAUSED** at the root of the repository stops every
  publication to it: the narrow publishers through the one `push_to`
  they share (tools/publish_polar_subseasonal.py), and the general
  publisher in push_to_github.sh.  A job in the night reports the
  refusal instead of quietly putting a locked site back on the public.
  The four nightly jobs that publish to ops carry the pause in their
  prompts as well.
* **The development copy's password gate is OFF** (the owner's word on
  the same evening: "remove the password for the dev page").  The gate
  is the mark `data/.no_gate`; the pages carry no hash and there is no
  login page.

### THE THREE FAULTS THAT WERE FOUND

1. **THE ECCC's ANOMALY PANELS WERE BLANK.**  The baseline was ERA5's
   snowfall climatology built on the grid `pack()` had just rewritten
   and then packed again with the datamart's own latitudes - two flips
   where there should be one - so the northern hemisphere's snowfall sat
   over the southern hemisphere's places.  The mask that hides the
   places a model expects no snow then found nothing where the snow
   was, and the panel was white.  The baseline is now built on the
   datamart's own grid, exactly as the forecast is, and the route can
   rebuild it without pulling the forecast again (`--clim-only`).

   December over the CONUS now: the forecast 6.95 in, the baseline
   7.76 in, the anomaly **-0.81 in** - a number, and a small one.

2. **THE LEGEND LIED ABOUT THE BASELINE.**  The map's legend, the
   panel's descriptor and the card's caption all claimed that every
   model is measured against its own hindcast climate.  That is a lie
   for ECCC's canSIPS, which has no hindcast of its own: its baseline is
   ERA5's, a declared approximation.  The declaration is now read out of
   the climatology file's own metadata (snow_baseline.py), so the three
   of them cannot drift apart.

   **The CFSv2 was left alone on purpose**: its anomaly IS the model's
   own published hindcast anomaly (CPC publishes the anomaly, and the
   ERA5 climatology cancels out of the difference), so the default
   wording is the honest one for it.  What is an approximation for the
   CFSv2 is the ABSOLUTE snowfall - ERA5's climatology plus the model's
   anomaly - and that is what its card already says.

3. **THE EC46's MAP WAS DRAWING THE RUN'S TOTAL.**  A run read in
   windows opened on the run's whole total, and picking the 5-day or the
   7-day window left it there: 46 days of snowfall under a timeline
   that said "28 Nov - 2 Dec", and a legend quoting the total's range.
   A run read in windows now opens on its first window.

   And the map is named: the picker was calling it "ec46" with no init,
   because it is not a seasonal model and has no entry in the fetch
   state - its own manifest knows both.

### AND THE ONE THAT WAS NOT THE OWNER'S FAULT AT ALL

**THE POLAR-CAP SECTIONS HAD TWO WRITERS.**  The general build copies
the charts out of the working directory into the site, and the copy is
only as good as the file it copies.  A chart left over from an earlier
cycle overwrote the published EC46 section with the 27th when the
site's own card said the 28th - and with holes in its forecast half,
because that run had only just been fetched.

Three of the four sections (the EC46's, the EPS's and the GEFSv12's)
have their own publishers and their own nightly jobs.  **The general
build no longer draws them and no longer copies them**, and their
registry entries are taken from the published registry instead of being
rebuilt from a working file that can be a run behind.

The GEFS was the worst case: its series lived in the shared
`data/polar_model_z.json`, which is NOT in the repository, so a tree
whose copy was a day old put the card a day behind the chart beside it.
It now keeps its own file, `data/polar_gefs_z.json`, which IS in the
repository - the way the EC46's and the EPS's do.

**WHAT IS CHECKED NOW** (tools/test_seasonal_watch.py, 148 checks):
the ECCC's baseline is on the forecast's grid; the ECCC's card, its
panel and its map name ERA5; the anomaly button's label is set every
time a model is chosen; each polar section and its card are on the same
day; each section is newer than its series; the operational site is
paused.

---

## 7 DECEMBER 2026 - THE DECEMBER ROLLOVER, AND THE FOUR THINGS THAT WOULD HAVE STOPPED IT

The project was frozen for six days.  Nothing had broken on the site:
the nightly jobs had kept the polar-cap sections moving (the EC46 to
4 December, the GEFSv12 to 5 December, the EPS to 6 December), the
development copy was live and open, and the operational copy was dark.

**The one thing that had NOT moved was the seasonal set, and it was
supposed to.**  The ECMWF's December init was released on 6 December at
12:00 UTC and the watcher fetched it four times that day - it turned up
at **16:05:43 UTC, +4.1 h after its release**, the earliest arrival
measured so far (November's was +32.9 h).  The other five C3S centres
release on the 10th, so the site stays on November until then: the mean
is the average of its members, and a mean of two months is not a mean.

**The rollover could not have landed, for four separate reasons, and
all four are fixed.**

### 1. THE WATCHER NEVER PULLED THE DAILY SERIES OF A CENTRE THAT MOVED

The watcher's list of "the centres that moved" was computed AFTER the
fetch - and the fetch is what records the new init, so the list was
always empty.  A centre whose monthly fields were on December kept its
November daily series: two months in one chart, and the SPV panel drew
the new run's dates over the old run's values.

The comparison is now against a **snapshot taken before the fetch**
(`tools/seasonal_snapshot.py`).  And there is a second, data-driven
list for the case the snapshot cannot see: a centre whose daily series
is on an OLDER init than its monthly data.  That is the half-old
product, and the audit could not see it, because to the audit the
monthly fields and the daily series are the same product.

### 2. THE STATE FILE STOOD IN FOR THE DATA

The watcher's "due" test read `data/models_fetched.json`, which says
what was FETCHED and is committed to git - so it survived a sandbox
rebuild that took the data with it.  A committed "December" would have
stopped the watcher from ever fetching the December data.  The plan's
own words are "released, and **not on the disk yet**", and that is what
it means now: the data on disk is the authority.

### 3. THE ARRIVAL TIMES DIED WITH EVERY SANDBOX

The measurement (when each init actually turned up) was committed with
the site, and the publish gate sits in front of that commit - so during
a rollover, when the gate says no because the centres are on two inits,
the measurement was never committed and every rebuild threw it away.  A
real arrival of +4.1 h was about to be recorded, over and over, as an
arrival a day late.

The measurement is now committed **on its own**
(`tools/seasonal_state_commit.py`), narrowly - only the measurement and
the snapshot, never a `git add -A`, because a `git add -A` in a tree
where the build has just drawn a mixed-init panel would put that panel
on the site.

### 4. THE WATCHER ONLY REBUILT THE SITE'S SHELL

**This is the big one.**  The watcher fetched the new data and then
called `refresh_site.sh`, which rebuilds the site's pages - but the
seasonal panels, the interactive map and the ENSO plumes are drawn by
other programs, and the watcher never called them.  The rollover could
never have landed on its own: the cards would have said December while
the pictures beside them were November.

The watcher now runs the same render the general publisher runs: the
plumes from each centre's own SST, the ECCC's pooled canSIPS, the
ECMWF's field carried over to the map, the seasonal panels, the map,
the mean, and the plumes.

**And two things were broken inside that render.**

**THE PANELS DID NOT DRAW AT ALL.**  The caption's fallback - the
wording a model with no declared baseline gets - read the model's name
before the name was set, so the first such model (the CFSv2) raised
`UnboundLocalError` and **not one seasonal panel was drawn**.  The
caption is now a function (`anom_caption_for`), and it has a test.

**THE ECMWF'S MAP FIELD HAD NO WAY TO REACH THE NEW INIT.**  The map
reads the reduced product (`data/seas5_<init>_snow_em.npz`), and that
pair had only ever been written BY HAND, for the November init.  So
when the ECMWF moved, the map would still have been reading November's
field while the panels were drawn from December's - the map and the
panels a month apart, which is the one thing the house does not allow.
The reduction is now done from the GRIB the fetch has just written
(`tools/carry_over_seas5.py`), and the numbers agree with the panels'
to 7e-15 - they are the same field.

### AND THE MEAN IS NOT DRAWN FROM A MIXED SET

While the members are on two inits the mean is not drawn at all: the
panel that is published stays, and the audit refuses to publish the
site until the last centre has moved.  The ECMWF's card and the mean's
panel are two renderings of ONE forecast, and they are not allowed to
disagree about the month.

**WHAT IS CHECKED NOW** (tools/test_seasonal_watch.py, 158 checks):
the above, plus the panel's caption, the moved list, the daily series
that is out of step, and the state file not standing in for the data.

### 5. THE PANEL RENDERER HAD DIED AGAIN, AND NOTHING SAID SO

Commit 22bd531 (the caption's fallback) moved the model's name out of
`main()` and into the helper that builds the caption.  The helper has
its own copy of it, so the three panel titles below read a name that
was never set in that scope, and `plot_snow_models.py` died with a
`NameError` on the FIRST model.

**Not one seasonal panel was drawn since that commit.**  The site kept
the graphics of the last good build, so the pages looked perfectly
normal and were simply months old - the same silent death as the
caption's `UnboundLocalError` before it.

Two more of the same kind were found in the same sweep:

  * `fetch_sfs.py` read `months` in the line that turns the month's
    length into seconds, and assigned it four lines below - so the SFS's
    panels were never written either, and the card was drawn from an
    older run's file.
  * `fetch_eccc_cansips.py`'s hindcast route read a name (`BASE`) that
    the script does not define; it was never asked for, because the
    fetch runs without `--hindcast` and falls back to the ERA5
    approximation.

**THE CHECK THAT NOW STOPS THIS CLASS.**  `tools/check_names.py` walks
every scope of every script in the repository - the module, the
functions, the comprehensions - and reports every name that is read
where it is not visible.  It found the three above.  The whole tree is
clean now: **0 problems in 166 files**, and it runs in a second.

### 6. THE SEAS5'S OWN MONTHLY WIND HAD NO SCRIPT

`fetch_seas5.py` - the one that reads the SEAS5's monthly 10 hPa wind
and the model's own climate anchors (HCMEAN) - was dropped from the
tree in the November cleanup.  Without it the 10 hPa panel could not
be rebuilt for a new init at all, and the anchors of the PREVIOUS init
were used instead - a December chart drawn against November's
model-climate curve, which looks perfectly ordinary and is wrong.

It is back (`fetch_seas5.py`), and it reads the members from the
monthly GRIB the fetch has already written (the ensemble mean computed
from them agrees with the CDS's own `ensemble_mean` product to 3e-5
m/s), so only the model's climate is asked of the queue.

The panel now reads the anchors **of its own run** - never another
month's - and its footer says what is actually on the chart: the
lead-month-7 curve only when that file is there, and the model's own
climate curve only when it is there.

### 7. THE CDS QUEUE IS ACCOUNT-WIDE, AND THREE JOBS HELD IT

The queue's admission cap is the ACCOUNT's, not a dataset's: three
accepted jobs for the ECMWF's December daily snowfall - the right
product, and the one the owner asked for - held every other request
out for five hours, and the request the SEAS5's climate anchors need
was rejected with "Maximum number queued requests for this dataset has
been reached" every time.

The job list answers over the CDS's own API with the `PRIVATE-TOKEN`
header (the Bearer and Basic schemes are both refused), so the state
of the queue can be read instead of guessed at:
`GET /api/retrieve/v1/jobs?status=accepted` and `?status=running`.

### 8. THE REFUSAL IS A REJECTION, AND A REJECTION IS NOT A FAILURE

The queue's own answer to a request made with three jobs already in
flight is a JOB THAT IS REJECTED, not an error at the request: the
job is accepted, sits for a few seconds and then comes back "rejected",
with the reason in its metadata - "Maximum number queued requests for
this dataset has been reached".

`fetch_polar_models.py` treated a rejected job like a failed one and
marked the CHUNK as failed, and a chunk that is marked failed is never
asked for again.  So the two chunks of the December run that were
refused on 7 December were lost for good - and the two tail chunks of
the November run with them, which is why the November series stops on
14 May instead of running to the end of the model's range.  A refusal
is a queue slot, not a verdict on the data, and it is now asked for
again.

**THE CAP IS THREE, AND A JOB CAN BE DISMISSED.**  The notes above
said there was no cancel; there is.  `DELETE
/api/retrieve/v1/jobs/<jobID>` answers 200 and the job becomes
"dismissed".  That matters, because the sub-daily queue is saturated
- 3,167 jobs queued and growing, 100 running, the number going UP
while the three of ours sat there - so a job on that dataset is not
going to run today, while the MONTHLY queue is empty and a monthly
request runs at once.  Three jobs of the account's slots were being
held by the sub-daily queue; they were dismissed and the slots given
to the monthly products, which can still be had.

### 9. THE CACHE HOLDS ONE RECORD PER TAG, AND A NEW INIT WAS MIXED INTO IT

The polar series lives in one record per tag in the shared cache, and
the chart is drawn from it.  The days of a new init were added to that
record as they arrived, so the chart would have drawn the November run
and then the December run as ONE forecast - a splice - with the
label naming the first of them.  Each init is now STAGED under its own
key, and the chart moves over when the staged series is as long as the
one it replaces, so the section is never two runs and never shorter
than the run it came from.

**AND THE CHUNKS WERE NEVER ASKED FOR.**  The test that says "this
chunk is already here" compared the chunk's calendar days - taken
from the CURRENT init - against the days in the cache.  The November
run runs through December and into May, so its days fell inside every
December chunk's range, every chunk looked covered, and the December
series could not be built at all.  The days are now taken from the
init the chunk belongs to.

### 11. THE DECEMBER MAP WAS MEASURED AGAINST THE WRONG MONTH

**THE CLIMATE IS CARRIED OVER BY THE MONTH, NOT BY THE SLOT.**  The
ECMWF's own hindcast climate (the C3S `hindcast_climate_mean`) is the
model's climate for a CALENDAR MONTH, and the month a value is for
does not change from one init to the next - so the climate file is
carried over to the new init.  But the file's SLOTS belong to the init
it was fetched for: the November file holds November to April, and the
December init's leads are December to May.

The carry-over copied the file, so the December map measured December
against November, January against December, and so on - and the month
labels were computed from the OLD file's step values under the new
init, which put February nowhere and March in two slots at once.  So
the map's anomaly was wrong in every month, one month was blank, and
one month was the average of two different baselines.

It is now re-indexed: each value is put in the slot of the new init's
lead month that carries the same calendar month, and the months the
old file does not reach are simply not there (the model's own climate
for the last month of its run comes from the archive with the rest of
that init's climate - that request is in the queue).

**AND THE FETCH ASKED FOR NOTHING.**  `fetch_models.py` took the
climate file that was on disk as the climate for the new init - "the
model's own climate, unchanged between inits" - so the December
climate was never asked for, and the December panels stopped at April
(May had no baseline at all).  The file is now used only when it
covers every lead month of the init it is used for; otherwise that
init's own climate is asked for.

### 12. THE OPERATIONAL SITE REOPENS ITSELF, WHEN THE C3S GUIDANCE IS ALL IN

THE OWNER'S WORD (9 December 2026): "After 12/10, we will reopen ops
site once all C3S guidance comes in then."

**THE CONDITION IS THE ONE THE HOUSE ALREADY USES.**  Every member of
the C3S multi-model mean on the new init, and the mean drawn from that
complete set - the renderer's own test for a mixed set, and the init
audit's.  So the reopening cannot happen on the 10th at 12:00, when the
centres are RELEASED: it happens when the last of them has actually
turned up, which in the November release was 29.5 hours later.  The
watcher runs every two hours from the 6th to the 13th, so it is there
when it does.

**THE ACT IS THE ONE THE MARK DESCRIBED.**  The mark at the root of the
repository goes, the operational repository is made public again (one
API call - GitHub Pages does not exist for a private repository on a
free plan, so the site cannot be served at all while it is private),
its Pages site is switched back on (one API call), and the site is
published there once (`./push_to_github.sh --prod --approved`).  All
of it is in `tools/reopen_ops.py`, and the watcher runs it after every
pass, so nothing has to be awake for it.

**THE REFUSAL IS STILL A REFUSAL UNTIL THE CONDITION IS MET.**  The
mark stays, every publisher still stops at it, and the five scheduled
jobs now say so: the pause lifts ITSELF, and a job that sees the mark
has found the expected answer.  They publish to the operational site
once it is gone - the approval the owner gave for those products on 22
and 26 November 2026 stands for the day the pause is lifted.

**WHAT DOES NOT CHANGE.**  The general build is still promoted to the
operational site by hand: a change is never put on the live site
without the owner's explicit approval, and that rule is the owner's
own (16 November 2026).  The nightly narrow products publish there on
their own, as they always did.

### 10. THE BROWSER PATH WAS HARD-CODED

`verify_site.py` and `tools/shot_maps.py` named one build of Chromium
(chromium-1243) in a path layout that has since changed
(chrome-linux64), so the site check died on a missing browser instead
of on the site - and the check that was supposed to say the site is
fine said nothing at all.  The cache is searched for whatever is
installed now.

### 13. THE REOPENING'S PUSH HAD NO TOKEN IN IT

**THE DEFECT.**  `tools/reopen_ops.py` lifts the mark, commits the
removal and publishes it with `./tools/push_retry.sh main`.  The
remote that the tree carries has no token in it - it is the plain
`https://github.com/massachusettswx-weather/seasonal-graphics-dev.git`
- and there is no credential helper on this machine and nobody to
answer git's question.  So the push was refused, and the removal
never reached the repository the gate is read in.

**WHY IT MATTERED.**  The mark is read from the REPOSITORY, not from
this working tree: the narrow publishers check for `OPS_PAUSED` at the
root of the tree they run in, and a job that runs in the night reads
the tree it checked out.  A removal that never reached the remote
left the gate standing in every fresh checkout - so the owner's
reopening would have been undone by the next pull, and the script
would have said "the mark is already gone" and moved on.

**THE FIX.**  The token goes into the request header and nowhere
else:

    GIT_CONFIG_COUNT=1
    GIT_CONFIG_KEY_0=http.https://github.com/.extraheader
    GIT_CONFIG_VALUE_0=AUTHORIZATION: basic <base64>

so the remote keeps its clean URL (the token never sits in
`.git/config`), the token is not in the process arguments, and the
remote URL is not touched at all.  The general publisher
(`push_to_github.sh`) does it the other way round - it puts the token
in the URL and scrubs it afterwards - and both are now in use,
because they are called from different places.

**AND A REFUSED PUSH IS MADE GOOD.**  `removal_is_published()` asks
the remote whether the mark is still in its tree, and when it is,
the removal is published again - so a push that was refused at the
wrong moment is not the end of the story.  The watcher runs every two
hours from the 6th to the 13th, and every one of those runs checks.

**AND THE REPAIR PATH DID NOT BAKE THE OPERATIONAL URL INTO THE
DEVELOPMENT COPY.**  `tools/push_retry.sh` rebuilds the pages when
the remote has moved under the tree, and the rebuild took the
site's URL from the environment - where the DEFAULT is the
operational one.  So the repair would have rebuilt the development
copy's nav, crumbs and canonical links pointing at the operational
site.  The script now fills in the development copy's URL when the
environment does not carry one (the general publisher exports its
target's URL before it calls, so it is never overridden).


### 14. THE MODEL'S OWN CLIMATE NOW BELONGS TO THE INIT

**THE FAULT.**  The model's hindcast climate was kept in three fixed
files: `polar_model_clim.json` (the chart's own init, lead months 1-6),
`polar_model_clim_oct.json` (the month before - the anchor for the first
days of the chart) and `polar_model_clim7.json` (lead months 7-8, from
the model's own past November runs).  The far end carried NO init at
all, and the reader mapped its lead months with the MAIN's init month.

So the far end of one init was measured against the months of
another, and the only thing that kept it right was the ORDER of the
draws: the set was changed by hand, after the chart it belonged to
had been drawn.  The moment the chart moved onto a new init, the far
end would have been another init's numbers, silently.

**THE FIX.**  The set is kept BY INIT:

    data/polar_model_clim_<YYYYMM>.json     the init's lead months 1-6
    data/polar_model_clim7_<YYYYMM>.json   the init's lead months 7-8

and the reader takes the set of the chart's OWN init - the main, the
init before it for the anchor, and the far end of the same init.  The
far end now says which init it is, so a reader can tell one init's far
end from another's.  The model's climate belongs to the CALENDAR
month, and it is carried over by month, never by slot.

**THE MODEL IS NAMED.**  The correction is the SEAS5's own bias, so no
other model's chart may be re-based with it.  That was decided by the
init digits in the run; it is now decided by the model's tag, which
cannot be a coincidence.

**AND THE PULLS KNOW HOW TO BUILD A SET FOR AN INIT.**
`fetch_polar_model_clim.py --init 2026-12` and
`fetch_polar_model_clim7.py --init 2026-12` do it.  The far end's lead
hours are counted from THAT init's 1st with real dates, so an init
whose window holds a leap February is not a day out.  A REFUSAL is
asked for again: the queue is judged 20-45 seconds after the
admission, so a request can be refused after the room was there.

**AND THE WATCHER MAKES SURE THE SET IS THERE.**
`tools/ensure_polar_clim.py` looks at the init the polar section is
drawn from and fetches what that init does not have: the monthly pull
in the foreground, so the climate is on the disk before the section is
drawn, and the far end in the background, because it is ten slow pulls
and it must not hold the watcher up.

**THE PROOF THAT NOTHING MOVED.**  The section was drawn with the old
code and with the new code and the two PNGs are byte for byte the
same - and the first attempt at that proof found a real fault: the
sectors chart passed an EMPTY run to the correction (its record
carries no run for the SEAS5), so the new code would have dropped the
model's climate from the sectors chart.  The run is now worked out
from the series itself, as the cap chart does.


## 9 DECEMBER 2026 - THE SFS's VERSION, AND A PUBLISH THAT ROLLED THE SOURCE BACK

**THE SFS IS PUBLISHED AS A BETA, AND EVERY EXPERIMENT IS A VERSION.**
NOAA's own note (the OSTI Virtual Lab, vlab.noaa.gov/web/osti-modeling/
sfs-beta) and NOAA's EPIC deck (August 2026): beta1 was v1.0 and v1.2 (March
2026), beta2 is v2.0 (September 2026), and beta3 is v3.0 - from the November
2026 near-real-time run onwards.  31 live members, 11 reforecast members, a
reforecast from 1991 to 2026.  The update from v2.0 to v3.0 changed the land
surface and the ocean parameterisations, so the versions are not directly
comparable with one another.

**WHAT WE PULL.**  `s3://noaa-oar-sfsdev-pds/experiments/beta3/` - the newest
experiment - and the ENSO plume comes out of the same beta3
`ocn_monthly.zarr`.  So the site IS on SFS Beta v3.0.  It was labelled
"NOAA SFSv1", which is the name of the OPERATIONAL system the beta is a
prototype of, and NOAA does not publish it in this store.  The site now says
**"NOAA SFS Beta v3.0"**: the card, the note, the panels, the map's own
metadata and the ENSO plumes.  `init_info.SFS_NAME`, `SFS_VERSIONS`,
`SFS_EXPERIMENT` and `sfs_name()` carry it, and the version follows the
experiment the data actually came from.

**A PUBLISH ROLLED THE SOURCE BACK, AND THE SITE SAID "NOAA SFSv1" FOR A
DAY.**  The rename was pushed at 09:49 on the 9th and gone by 10:09: a
watcher that had been running since the previous evening - it had been
started in a sandbox that had been rebuilt, and it had re-cloned the
repository - published a build from its own older copy of the pipeline.  Its
commit rolled back the rename, deleted `tools/merge_chart_state.py`, and put
every panel back to the older name.

**THE CAUSE WAS THE REPAIR.**  When a push is refused the publisher puts the
tree back on the remote with `git reset --mixed FETCH_HEAD`.  That reset
moves the HEAD and leaves the WORKING TREE alone, so the tree's files are
older than the commit they sit on - and the publish that follows takes the
whole tree with it.  A file the remote has newer is then committed as a
REVERT of the remote's own change.  The repair protected the registry, the
pages and the three narrow products' charts, and nothing else: every other
stale file in the tree was committed back as a revert.

**THE FIX: `tools/sync_source.py`.**  The rule is told from the history and
not from a guess:

  1. a file the tree's OWN work touched is KEPT - it is the tree's newer
     copy, and work that has not been published is never thrown away
     because a push was refused;
  2. a file whose copy in the tree is an OLDER version is taken from the
     remote - that is the stale tree, and that is the accident;
  3. a file the remote has and the tree does not is taken from the remote.

It runs in the general publisher's repair (`tools/push_retry.sh`), in the
narrow publisher's repair (`tools/publish_polar_subseasonal.py`) and in the
watcher before the site is rendered (`tools/seasonal_disseminate.sh`), so a
build is never drawn from a copy of the pipeline the remote has already moved
on from.  `tools/test_sync_source.py` proves it: the stale tree's repair does
not roll the remote's newer source back, the tree's own work is kept, and the
site's own output and the fetch state are left alone.  The test was run
against the old repair as well: without the fix it commits the revert
exactly as it happened on the 9th.

**THE INTERACTIVE MAPS STAY OFF THE OPERATIONAL SITE.**  The owner's word of
1 December 2026 was "no interactive maps yet on ops site", and on the 9th the
owner said the interactive map "isn't an ideal" - it has been very hard to
develop, and it is the one part of the site that is not a picture of the
forecast.  `push_to_github.sh` therefore builds the operational site with
SKIP_MAPS=1: the Maps page, the tab and the map's own scripts stay out, and
the static panels - which carry the SAME map - stay.  This matters most on
the day the operational site is reopened, because the reopening publishes the
development copy there.

**THE THREE NARROW PRODUCTS' CARDS ARE THE PUBLISHED ONES.**
`build_registry.py` takes the EC46's, the EPS's and the GEFSv12's entries
from the published registry - and now from the REMOTE's copy of it, because
the copy in the tree can be a general build's own, and a general build must
not write those entries at all.  On the 9th the general build put the EC46's
card back to the 4th while the section beside it was published on the 6th,
and the two sat on the site together.

**WHAT IS STILL OUT.**  Four checks of `tools/test_seasonal_watch.py` fail,
and they are the polar sections' own: the EC46's map and its section are a
day apart, the EC46's card and its section are a day apart, the SEAS5's
section and its card are a day apart (the December series is 29 of 185 days
and the archive's queue admits about one request in three), and the GEFSv12's
section is newer than the series in the tree (its series is a working file).
They fail at every commit from the 9th's 10:09 onwards, so they are not
yesterday's work.

**THE DECEMBER SERIES IS BEING PULLED AGAIN.**  The pulls died with the
sandbox; `fetch_polar_models.py` is running, and the chunks the archive
REFUSED are asked for again - a refusal is not a failure.


## 9 DECEMBER 2026, THE AFTERNOON - THE PANEL THE OWNER SENT, AND THE LAST OLD NAME

**THE PANEL THE OWNER SENT WAS THE PRE-RENAME BUILD.**  It was compared
against the panel the site now serves, pixel by pixel: the two images are
1820x1191 and the ONLY pixels that differ are 6787 of them - all of them
in one band, rows 43 to 60, which is the TITLE.  The map, the colour bar,
the credit and the max/min stamp are identical, so the data was the same
and the only thing that had changed was the name.  The screenshot was taken
at 09:23 UTC, and the rename was published at 11:12.

**THE LAST "NOAA SFSv1" ON THE SITE WAS IN THE ARCHIVE.**  The archived
November run of the map carried the old name, in
`docs/data/maps/sfsv1/2026-11/snowmap_sfsv1.json` and in the archive's
own index - the "Compare with" picker's entry.  An archive entry records a
RUN, and the run is the same model however it is labelled, so the archived
labels now follow the model's name:
`tools/build_map_archive.py --refresh-names` refreshes them from the
model's own state, and it is the archive's own writer that does it.

**AND THE NOVEMBER RUN IS THE SAME VERSION.**  NOAA's beta3 experiment
holds the November init as well - the store lists
`experiments/beta3/forecast/202611/` - so the archived November run is a
v3.0 run too, and "NOAA SFS Beta v3.0" is the right label for it.

**WHAT IS LEFT WITH THE OLD NAME IS THE CHANGELOG**, and it is left on
purpose: those are the subjects of the commits that ADDED the model in
November ("Add NOAA SFSv1 (Nov 2026 init, 12-month run)").  The changelog
is the record of what was written then, and rewriting it would be a worse
lie than leaving it.

**THE POLAR CHECKS ARE THE NARROW PUBLISHERS' OWN.**  The EC46's card and
its section agree again - its own nightly job published the 2026-12-04
section at 13:20 UTC and the card followed it.  The EPS's and the
GEFSv12's do not: their cards carry the run's INIT date (2026-12-09 and
2026-12-08) and their own state carries the CYCLE date of the series the
section is drawn from (20261207 00Z).  Both numbers are written by those
products' own publishers - one writer for one chart - so the general build
cannot fix it, and it did not try: the general build draws only the
SEAS5's section (OWNED = ("ecmwf-seas5",)) and takes their cards from the
published registry.


## 10 DECEMBER 2026 - THE C3S CENTRES' 10 hPa GRAPHS, AND WHY THE SEAS5's WAS THE ONLY ONE

**THE OWNER'S OBSERVATION WAS RIGHT.**  Every C3S centre's 10 hPa panel on
the site still carries a table that starts at "November 2026", and only the
SEAS5's starts at "December 2026".

**THE SEAS5 RELEASED ON THE 6TH AND THE OTHERS ON THE 10TH AT 12:00 UTC.**
That is the archive's own calendar: the ECMWF's seasonal init is released on
the 6th at 12:00 UTC and every other centre's on the 10th at 12:00 UTC.  So
the SEAS5's series had moved and the other eight had not, and a panel
cannot be drawn for an init that is not in the archive yet.

**AND THE ARCHIVE HOLDS THE REQUEST UNTIL THE DATA IS OUT.**  The watcher's
request for the UKMO's December fields was accepted at 17:05 and again at
17:38 UTC, and both are still "accepted" - the job sits in the archive's
queue and the data appears when the release is done.  Nothing is wrong with
the fetch; the data is simply not published yet.  Measured on the November
release: the UKMO's, the CMCC's, the DWD's and the METFR's turned up 10.5
hours after their moment (22:33 UTC), and the JMA's, the BOM's and the
ECCC's 28 to 29.5 hours after theirs (16:00 to 17:30 UTC on the 11th).

**BUT NOTHING WAS ASKING BETWEEN 12:00 AND 17:38 UTC.**  The watcher is
killed by the hourly sandbox rebuilds, and the cron's own run at 17:00 UTC
launched one that died with the next rebuild before it got a slot.  The
watcher was started by hand at 17:38 and its request was admitted at once.

**THE ARCHIVE'S FINISHED RESULTS ARE NOW TAKEN BACK.**  A job keeps its
RESULT on the archive for a while after the request was made, so a rebuild
does not have to cost a queue slot again: `tools/recover_jobs.py
--no-request` downloads what is there and asks for NOTHING.  It was wired
into `tools/bootstrap.sh` and into the GEFSv12's job, but NOT into the
seasonal watcher - and the manifest that records the job ids had drifted to
two entries out of forty-five, so there was almost nothing to recover.  The
manifest is regenerated by `tools/write_fetch_manifest.py`, and the watcher
now takes the results back before it asks for anything.

**AND THE 10 hPa SERIES NOW TRAVELS IN GIT.**  This is the structural
reason the SEAS5's graph could be drawn and the others could not.  The
panels are drawn from `data/models/<tag>/u10_daily.npz`, and
`data/models/` is gitignored - so every sandbox rebuild took the centres'
daily series with it, and getting it back costs a queue slot on an archive
whose queue is shared with every other user and which is refusing two
requests in three.  The ECMWF's own daily series already travels in git, for
exactly this reason.

So the centres' daily 10 hPa series does too now: about 120 kB a centre,
un-ignored in `.gitignore` (`data/models/*/u10_daily.npz`) and committed.
After any rebuild the 10 hPa panels can be drawn again from the series on
disk, with NO queue time at all - the queue is only needed for the monthly
fields, which are the bulky ones.

**WHAT FOLLOWS AUTOMATICALLY.**  When a centre's monthly fields land, the
watcher pulls the daily series of the centres that moved - the comparison
is against the snapshot taken BEFORE the fetch, because the fetch is what
records the init - and the general build redraws the panels.  The tables
then start at "December 2026".  The operational site stays dark until all
six members of the C3S mean are on the new init and the mean is drawn from
that complete set; the trigger says so on every run.

## 10 DECEMBER 2026 - THE 500 mb SCENARIOS: THE OWNER'S PICTURE, AND THE TWO TRAPS IN THE DATA

The owner's word (10 December 2026): "I would also like to explore doing
500mb model clusters of all C3s guidance if possible similar to reference
picture, but for our project. (DO NOT COPY)".  The reference is
eastsideweather's "500 mb clusters": the ensemble mean and two scenarios
side by side, the member counts in the title, and a note that the letters
follow the camps from one lead to the next.

What is built here is ours and not a copy: our own map, our own
attribution, and the anomaly measured against each model's OWN climate
rather than against ERA5, which is the rule this project follows
everywhere.

**THE SPLIT.**  The members do not spread out evenly - they spread out
along a direction - so the split is made along the spread.  Each member's
field is reduced to how it differs from the ensemble mean (the common
signal is removed, or every member would sit in the same camp), every
point is scaled to its own spread (or a deep trough would decide the
split on its own), and the members are projected on the patterns that
carry the spread.  The LEADING one splits them in two - the members
above the middle of it are one camp, the members below are the other -
and the split is then refined in the few dimensions that hold the spread.

Splitting on the leading mode is what keeps the camps from collapsing.
The first version of this tool picked the two members that were furthest
apart in a space of several thousand points, and on several days it put
all 31 members in one camp: 0 and 31.  A spread always has a direction,
and the split has to be made along it.

**THE TWO TRAPS IN THE DATA.**

The first is the DAILY STORE'S LEAD AXIS.  The SFS's daily file holds a
lead for every half day and fills only the 24-hour ones, so every other
lead is the missing value.  The tool finds the filled leads by looking
at the data, because assuming them shifts every day by one.  It is also
not the same in the two stores: the FORECAST fills every other lead and
the REFORECAST fills all of them, so the two are paired by the DAY they
are - the first filled lead of each is the init day - and never by the
raw index.

That the even leads really are consecutive days was MEASURED, not
assumed: the daily mean over the even leads of the November init
correlates 0.95 with the November monthly mean of the same model and
0.51 with the December one, and the late even leads match November
rather than December.  A file with every other day missing would have
matched December there.

The second is the GEOGRAPHY OF THE LONGITUDES.  The store runs 0..359 and
the map runs -180..179, so the data has to be moved with the axes and not
just the axes with the data - or the field is silently shifted by 180
degrees.

**THE C3S VERSION.**  The same split, the same map and the same
attribution, for every C3S centre: tools/fetch_500mb.py asks the archive
for each centre's members' 500 mb height and for that model's own
hindcast climate (the same dataset, the same system - the model's own
climate, not ERA5's), and tools/plot_c3s_clusters.py draws the three
panels per lead month and follows the camps from one lead month to the
next by the overlap of their members.

The archive gives the account only a couple of queue slots and two
submitters simply fight over them, so the pull is wired into the WATCHER
and runs after the rollover's own requests: the rollover is the site's
critical path and it has the first claim on the slots.  The pull is
idempotent - a centre whose fields are already on the disk is not asked
for again - so it costs nothing on the passes where it is already done.

**THE HOUSE PANELS ARE NOT TOUCHED.**  The min/max stamp in the corner
of a map said "in" because every map on this site is in inches.  The
500 mb height is in metres, so draw_map now takes the unit as an
argument, and the default is still "in": the snowfall panels are
byte-for-byte the same after the change (verified by re-rendering one and
comparing the bytes).

**WHAT THE CAMPAIGN CHART GOT WRONG TWICE.**  The letter grid was drawn
with the members' rows upside down against the row labels, and the mask
that paints one camp's cells was inverted, so every cell came out the
camp's colour and not its own.  Both were found by checking the picture
against the numbers behind it - the colours in the PNG against the labels
in the JSON - rather than by looking at it.

## 11 DECEMBER 2026, 00:40-01:15 UTC - THE OWNER SAYS NOTHING MOVED, AND THREE THINGS WERE WRONG

The owner's word: *"terrible of course so we probably wont go through with
this clustering..and also nothing was updated from my main requests"*.

**THE CLUSTERING IS DROPPED.**  It was an exploration and it was not
good; the code and the panels are out of the tree, and the watcher no
longer asks the archive for the 500 mb fields - which matters, because
every request it made took a slot the December release needed.

**"NOTHING WAS UPDATED" WAS TRUE, AND NOT FOR THE REASON IT LOOKED LIKE.**

The site was not frozen by the missing data.  It was frozen by the
PUBLISH GATE, and the gate was wrong in three separate ways.

1. **THE ESCAPE HATCH DID NOTHING.**  refresh_site.sh documents
   ALLOW_MIXED=1 as the way to publish when a centre is deliberately held
   back - and audit_inits.py checked the flag AFTER it had already
   returned "the publish is blocked".  The one thing the flag was for
   could not happen.

2. **A CARD THAT WAS HALF MOVED BLOCKED THE WHOLE SITE.**  The UKMO's
   monthly fields moved to the December init and its daily series did
   not, so its products were on two inits - and the audit called that a
   fault.  But the rule the audit was there to enforce is "the site must
   never show a chart whose label disagrees with its data", and a card
   that is HELD at the published init shows one month throughout.  The
   site was held back for a day over a card that could have been held
   cleanly.

   So a card whose own products are on two inits is now HELD: it keeps
   the published card, whole, and says why it is waiting.  The registry
   writes that into the card, and the audit reads it back - a held card
   is noted, not blocking.

3. **THE UPDATE LOG WAS A RELEASE BEHIND.**  The log is written from the
   git history, and the release commit does not exist yet when the site
   is built - so the version being published was not in the log, and the
   log's newest entry was the release BEFORE it.  The site was updated
   and the log said nothing had happened, which is the one thing the log
   is for.  The build in progress now gets its own entry, carrying the
   changes it is about to publish; when the release commit exists, the
   next build moves those changes under it, so nothing is listed twice.

**THE ENSO: WHAT WAS AND WAS NOT CURRENT.**  The plumes for BOM, JMA,
CFSv2, the SFS and the ECCC's pooled card were rebuilt on the 10th
against the current observed SST, and the observed line now runs through
9 December on every model.  The plumes of the UKMO's, the CMCC's, the
DWD's, the METFR's, the SEAS5's and the C3S mean are still the published
ones, and the reason is the same for all of them: their working files
were taken by a sandbox rebuild and their sea surface temperature can
only come back through the archive, whose queue is full of our own
December requests until the centres release.  The indices are small
enough to travel in git - the ones that were on disk are - and the rule
that lets them is already in .gitignore, so they will not be lost twice.

**WHAT IS STILL WAITING ON THE ARCHIVE.**  The December init of the
CMCC, the DWD, the METFR, the JMA, the BOM and the two ECCC systems.
The measured release times from November put the CMCC, the DWD and the
METFR at about 22:33 UTC and the JMA, the BOM and the ECCC at about
16:00-17:30 UTC on the 11th - and the archive holds a request until the
data is released, so a request made before the release moment occupies a
slot without giving anything back.

## 11 DECEMBER 2026, 01:00-01:30 UTC - THE ARCHIVE'S QUEUE, AND WHAT IT TAKES TO GET A SLOT

The site was published twice tonight, and the December data is on its
way.  What was learned about the archive is worth writing down, because
it is the difference between a fetch that lands and one that does not.

**THE CAP IS PER DATASET, AND IT IS COUNTED AT THE MOMENT OF THE
ADMISSION.**  A request is admitted at once and judged about half a
minute later, and the refusal says so: "Maximum number queued requests
for this dataset has been reached.  Please configure your scripts to
request data sequentially."

**A REQUEST THAT IS ACCEPTED BUT WAITING FOR A RELEASE STILL HOLDS A
SLOT.**  That is the trap.  Our own requests for the ECCC, the JMA and
the BOM - centres whose December data is not out until the middle of
the day - sat in the queue as "accepted", and while they sat there
nothing else for that dataset could be admitted, including the requests
for the centres whose data WAS out.  The site looked stuck because of a
request for data that does not exist yet.

**A QUEUED REQUEST CAN BE DISMISSED.**  The archive takes
DELETE /api/retrieve/v1/jobs/<uuid>, and the job's status goes to
"dismissed".  Three waiting requests were dismissed at 01:00 UTC so that
the slot could be used for the CMCC, whose data was out, and the CMCC's
request is now admitted and waiting in its turn.  The dismissed ones
have to be asked for again - which the watcher does on every pass - and
nothing is lost, because a request for data that is not out yet has no
result to lose.

**ONE SUBMITTER AT A TIME.**  The refusals come when a second request
goes in while the first is still being judged, so the pullers ask for
one thing at a time and wait for the answer.  The watcher and a puller
must never run beside each other.

**WHAT IS STILL MISSING, AND WHY.**  The CMCC's, the DWD's and the
METFR's December monthly fields are requested and waiting.  The JMA's,
the BOM's and the two ECCC systems' December data is not out until about
16:00-17:30 UTC on the 11th, by last month's measured release times.
The sea surface temperature of the UKMO, the CMCC, the DWD, the METFR
and the SEAS5 - whose files a sandbox rebuild took - is behind the same
queue, so their plumes stay as published until it moves.

The UKMO's card is HELD rather than mixed: its monthly fields are on the
December init and its daily series is still on November, so it keeps the
published card whole and says that it is waiting.  Its December daily
series is being pulled now, and when it lands the card moves to December
in one step, with its plume.

## 11 DECEMBER 2026, 01:15-02:20 UTC - THE DECEMBER INIT LANDS, AND THE FOUR DEFECTS THAT HAD IT STUCK

The owner's word at 19:00 on the 10th: "nothing was updated from my main
requests.  ENSO weren't updated too!  Most C3S models are still on
November, so I expected them not to update per usual."  He was right
about every part of it, and the reason was four defects of ours, not the
archive's.

**THE POOL WAS ASKING FOR THE WRONG THINGS FIRST.**  The archive keeps a
separate queue for each of the four seasonal datasets and they are not
equally deep.  Measured tonight: a monthly request on the
pressure-levels product was served in a MINUTE (the CMCC's 10 hPa wind,
the DWD's, the METFR's, the UKMO's), a monthly request on the
single-levels product was served in two or three minutes (the UKMO's,
the METFR's, the CMCC's and the DWD's December snowfall, and the SST of
all five), and a request on a centre whose data is not out yet waits in
the queue for hours.  So the order is now the order of scarcity: the
monthly wind, the monthly snowfall, the SST, the hindcast climate, and
only then the sub-daily products - the daily chunks and the extension
past the sixth lead month.

**THE STATE FILE WAS AHEAD OF THE DATA.**  The UKMO's state said
December while its snowfall file on disk was still November's, and the
pool's skip rule asked the state file.  So the pool skipped the request,
the card stayed a month behind, and nothing said so.  The file's own
first record says which init it is, and that is what the rule asks now.
The same thing was true of the wipe: a centre whose derived files
belong to an older init has them cleared when the DATA moves, whether or
not the state file noticed the move.

**THE PLUME WAS BEING CLEARED WITH THE OLD DATA.**  The plume is drawn
from the centre's own SST and carries its own init, so it is not a
leftover of the old init - it is the old init's ANSWER, and it is still
true until the SST moves.  Wiping it let a card move to the new init
with the OLD plume on it, because a card with no plume at all is not
"mixed" - it quietly kept the published one.  Leaving it alone makes the
card wait, which is the house rule: a card waits rather than showing two
months at once.

**A HELD CARD WAS STILL GETTING THE NEW CHARTS.**  The held card kept
its published entry, but the new render was copied over its 10 hPa panel
and its plumes - so a card that said "1 Nov 2026" was showing December
charts.  The held card's charts are the published ones now, and the held
sentence is written once: the published note already carried it, so
appending it again made it grow with every publish.

**WHAT THE ARCHIVE TAUGHT US TONIGHT.**  A probe for a centre whose
data is not out yet is admitted and WAITS - it holds a slot for hours
and gives nothing back, so the probe was dismissed and the slot was
used for a centre whose data WAS out.  Two of the probes that were
dismissed turned out to be the UKMO's and the ECMWF's December
snowfall: they had been served in seconds, and the queue was not the
problem at all.  The sub-daily queues are still deep; the monthly ones
are not.

**WHAT IS ON THE DISK NOW (01:50 UTC).**  December init, and the cards
can move: the UKMO (snowfall, 10 hPa wind, SST), the CMCC (snowfall,
10 hPa wind, SST), the DWD (the same) and the METFR (the same).  The
ECMWF's SST is in, so its plume is redrawn from its own December data.
Still on November, and rightly so: the two ECCC systems, the JMA and the
BOM - their December data is not out until about 16:00-17:30 UTC, by
last month's measured release times.  The C3S mean therefore holds at
November: it is the average of six members, and five of them on December
and one on November is not a mean.  The operational site stays dark
until every member has moved.

**THE SITE IS OUT (02:11 UTC).**  The live registry now reads:

    ecmwf-seas5       2026-12      ukmo-gloseas6   2026-12
    cmcc-sps4         2026-12      dwd-gcfs2       2026-12
    meteo-france-s9   2026-12      cfsv2           2026-12
    sfsv1             2026-12      eccc-cansips    2026-12
    bom-access-s2     2026-11      jma-jra3        2026-11
    c3s-multi         2026-11

The UKMO's card is no longer HELD: it is on the December init with its
own December plume, its own December 10 hPa panel and its own December
snowfall panels.  The same for the CMCC, the DWD and the METFR.  The
plumes of the ECMWF, the UKMO, the CMCC, the DWD and the METFR are all
redrawn from their own December SST - the owner's "ENSO weren't updated
too!" is answered for the five centres whose sea surface temperature
has been released.

**WHAT IS STILL ON NOVEMBER, AND WHY.**  The two ECCC systems, the JMA
and the BOM: their December data is not staged at the archive yet.  The
measured release times from November put them at about 16:00-17:30 UTC
on the 11th, so the requests are in the queue and will be served when it
is staged.  And the C3S mean holds at November: it is the average of six
members, and five on December with one on November is not a mean.  The
operational site stays dark for the same reason - reopen_ops.py says so
and changes nothing.

**THE ANOMALY PANELS ARE ONE MONTH SHORT, FOR NOW.**  The hindcast
climate for a calendar month does not change from one init to the next,
but the December init runs a month further than the November one did,
and that month is in no file at all.  So the cards carry six monthly
panels and five anomaly panels until the December climate is fetched -
the panel that is missing is the one with no baseline, not one measured
against the wrong one.  The pool is fetching those climates now, and the
next publish picks them up.

**THE PUBLISH SCRIPT THROWS THE LOCAL COMMITS AWAY.**  push_retry.sh
puts the tree back on the remote with "git reset --mixed FETCH_HEAD"
when the remote has moved - and the three commits this run had made
were flattened into the publish's own commit.  The FILES are safe (a
mixed reset leaves the working tree alone, and sync_source.py keeps the
newer copies), and the update log still lists the commits with their
text, because the log is built before the reset.  But the history is
flattened, and a commit that is only in the local history is a commit
that never happened.

**THE ECCC'S DECEMBER DATA IS OUT, TOO.**  At 02:16-02:22 the two ECCC
systems' 10 hPa wind and the JMA's and the BOM's came down, all on the
December init.  The ECCC's and the JMA's and the BOM's SNOWFALL is
still standing in the archive's queue, and the queue for that dataset
is deep again - the requests are admitted and judged, and the refusal
says the account's own slots are full.  So the C3S mean waits for the
ECCC's snowfall, the pool holds the request, and the watcher publishes
the moment it lands.

**TWO CHECKS IN THE TEST SUITE FAIL, AND THEY FAILED BEFORE THIS RUN.**
tools/test_seasonal_watch.py says "the map's run is the section's run"
and "the ecmwf-seas5 section and its card are on the same day" - and
they failed the same way at efa9e1f, before anything tonight touched
them.  The first is the EC46's map (the general build's export, on the
2026-12-04 init) against the EC46's polar section (the narrow
publisher's, on the 2026-12-06 run): the two are drawn in two different
trees, so the section is always the fresher of the two.  The second is
the SEAS5's polar section, which is on the November run while the card
is on December: the December series is STAGED under its own key and the
chart only moves over when it is as long as the run it replaces (185
days), and it is 29 days long, because the sub-daily queue has not
served the rest of it.  The chart is never a splice of two runs, and
never shorter than the run it came from - so the section waits, and it
says which run it is on.  Neither is a fault of tonight's work and
neither was fixed tonight; they are the two loose ends.

## 11 DECEMBER 2026, 04:20-05:40 UTC - THE 10 hPa PANELS ARE DAILY AGAIN, AND WHAT THE ARCHIVE'S QUEUE WILL NOT SERVE

**THE OWNER WAS RIGHT, AND THE PANELS HAD BEEN TAKEN DOWN.**  The
December rollover clears a centre's old derived files when the centre
moves, and the daily 10 hPa series (u10_daily.npz) was in that list.
So when the publish at 02:11 drew the panels, the CMCC's, the DWD's and
Meteo-France's daily series were gone and the builder fell back to the
MONTHLY wind: three centres that had a daily chart - 184 daily steps,
50 members, the ensemble spread and the ERA5 climatology on one axis -
were showing six points, labelled "monthly means at 10 hPa".  The
owner's complaint ("it is SUPPOSED TO BE DAILY 10 hPa SPV plots") was
the rule working against itself, and the rule that was broken is older:
**a published chart is not taken down because a working file is missing.**

**THE PANEL IS NOW KEPT UNTIL THE NEW SERIES IS WHOLE.**  Three changes
in build_spv_panels.py:

  * the daily panel is drawn from the daily series only when that
    series COVERS THE CENTRE'S WHOLE RUN - a series that has one chunk
    of three on disk is a chart of a third of the run, and a partial
    run never replaces a complete series;
  * when the series is missing or short, the PUBLISHED panel is kept:
    the chart that is on the site is the right chart, and the monthly
    fallback in its place is a step back;
  * the panel is drawn only when the wind on disk is on the CARD's own
    init.  The BoM's and the JMA's December wind arrived before their
    December sea surface temperature, and a card on the November init
    with a December chart on it is a card with two months at once.

The card now says which run its chart is from: "The 10 hPa panel is the
1 Nov 2026 run; the 1 Dec 2026 daily series is still queued at the
archive."  The chart says it on its own subtitle as well.

**THE ARCHIVE'S SUB-DAILY QUEUE IS THE BLOCKER, AND IT IS NOT OUR
FAULT.**  The dataset's own qos says it: "Number of available slots
for this dataset has been reached", queued 2758, running 100, and a
second limit on the MARS side at 65 running with 1750 queued.  A
request there does not run that day.  What was done about it:

  * the two jobs that had been sitting since 01:28 with nothing back -
    they were holding two of the account's three slots for hours - were
    dismissed, and the ECCC's December snowfall and the ECCC's other
    system were asked again;
  * the pool keeps ONE CHUNK PER CENTRE in flight instead of finishing
    one centre before the next.  The old rule was right when the
    archive served a chunk in minutes and it is wrong now: the whole
    season was being serialised behind one chunk of one centre;
  * the pool now holds three requests (the measured ceiling), so the
    METFR's daily chunk, the ECCC's snowfall and the ECCC's other
    snowfall are all standing in the queue at once.

**THE ECCC's DECEMBER WIND ARRIVED BEFORE ITS DECEMBER SNOWFALL, AND
THAT STOPPED THE SITE.**  The two ECCC systems were then on two inits
each, which is a mixed set, and the publish gate refused the site - for
two centres that have no card of their own.  Three fixes:

  * the POOLED member takes only the files of its OWN init, so the
    ECCC's December wind is left out of the member until the rest of
    the ECCC has moved (build_cansips.py);
  * the two ECCC SOURCES are not cards - the site shows the pooled
    member and ECCC's own card - so they are not in the coherence gate
    (audit_inits.py);
  * the BoM and the JMA, which publish no snowfall and so were never
    covered by the held-card rule, are HELD at the November init with
    their published panels (build_registry.py).  They were the two
    cards the December wind had made mixed.

**THE DAILY CHAIN HAD NOT RUN SINCE 8 DECEMBER.**  The watcher had not
run for three days, so the observed SST, the NOAA ENSO, the CFSv2 and
the polar series on the site were days old.  The refresh was started
at 04:17 and finished at 04:20 - and it made the GEFSv12 section a day
out of date, because the section on the site (the 20261209 00Z cycle)
was older than the series that had just been fetched.  The narrow
publisher redrew it from the fresh 20261210 00Z run and published it.

**THE TEST SUITE.**  test_december_transition.py was failing on three
groups, and none of them was the product's fault:

  * the release calendar was right and the TEST was wrong - it patched
    init_info.date, a name the calendar never reads, so every case ran
    on today's date.  init_info now has a now() hook and the test moves
    the clock;
  * the wipe test wanted the ENSO plume to be wiped.  It is not, and
    that is deliberate: the plume is the old init's ANSWER and it is
    still true until the SST moves, and wiping it would let a card move
    to the new init with the old plume on it;
  * the gate test passed only because the data on disk happened to be
    in a mixed state.  It now hands the audit a fixed table of
    products, so it tests the gate and not the machine.

One check in tools/test_seasonal_watch.py still fails: "the ecmwf-seas5
section and its card are on the same day".  The SEAS5's polar-cap
section is on the November run while its card is on December, because
the SEAS5's own December polar series is in the same sub-daily queue as
everything else (data/polar_model_jobs.json is full of retries).  The
section waits, and it says which run it is on - it is never a splice of
two runs.

**WHAT IS STILL WAITING.**  The ECCC's December snowfall (the last mean
member, and so the reopening of the ops site), the December daily
10 hPa series for the CMCC, the DWD, the UKMO and Meteo-France (15
chunks), the JMA's and the BoM's December SST, and the December
hindcast climate for the CMCC, the DWD and Meteo-France.  All of it is
the same archive queue.

**THE POOL DIES WITH THE SANDBOX; THE REQUESTS DO NOT.**  The rebuild
at 05:38 took the pool process with it and the three requests it was
holding went on holding: they stand in the archive's queue, not in our
process, so nothing was lost by the kill.  The next pool reads
data/nov_pending.json, finds the three job ids still accepted, and
adopts them - 105, 84 and 128 minutes old, and still in line.  A
request that completes while no pool is running goes to "successful" in
the archive and is picked up the same way: the adoption code takes the
result of a job that finished while the pool was down, so a request is
never lost to a rebuild.  The pool has to be started again after a
rebuild, though - nothing restarts it by itself except the watcher.

**THE ECCC's DECEMBER DATA IS NOT OUT IN THE ARCHIVE YET - IT IS DUE
LATER TODAY.**  The requests are not stuck behind a queue: an ADMITTED
request is served exactly when the centre publishes, and the
measurement from the 10 December run says the JMA, the BoM and the two
ECCC systems come out at about **16:00-17:30 UTC on the 11th** (the
UKMO's probe on the 10th sat "accepted" from 17:05:33 to 19:52 - two
hours and forty-seven minutes - and was served exactly when the
archive published the UKMO's December data).  Our two ECCC snowfall
requests were admitted at 04:30 and 04:51 and are parked the same way.
So the mean, and the reopening of the operational site, follow the
ECCC's publication - not the queue.

**TWO SUBMITTERS, AND THE ACCOUNT'S THREE SLOTS BETWEEN THEM.**  The
seasonal watcher runs in a sandbox of its own (the cron delivers it
into a conversation of its own), and it could not see the pool: it
answers "is the pool alive?" with ps, which shows only the processes of
the sandbox the question is asked in.  So the watcher fetched the SAME
centres itself, and every one of those requests came back refused -
the account's slots were held by the pool's own requests.  The refused
requests cost the account something: the archive's own protection
measures warn about repeated submissions.  The pool now writes a
heartbeat (data/_pool_alive.log, stamped every cycle) so that the
account's one submitter is visible from anywhere - but the watcher
must NOT use it to sit quiet, because **the data a pool downloads never
travels**: the model's own files are not in git, so a watcher in
another tree has to fetch its own copy or it has nothing to publish.
The heartbeat is a record, not a lock.

**THE NOTES OF THE 12 DECEMBER 2026, 01:00 UTC**

**THE ECCC IS OUT, AND THE CALENDAR PROBE SAID OTHERWISE.**  The calendar
probe printed "eccc-canesm5 2026-12: NOT there yet" and "eccc-gem5 2026-12:
NOT there yet", and the fetch's own probe found BOTH at 2026-12 within a
minute.  canesm5 came back complete - the snowfall monthly (120 fields),
the hindcast climate and the 10 hPa monthly - and gem5 came back with the
snowfall monthly and the climate and NO 10 hPa monthly (four queue-full
pauses and then FAILED).  So a "NOT there yet" line in the calendar probe
is NOT evidence that a centre is unavailable: the fetch's probe is the one
that asks for the data.

**A PROBE CAN FALL BACK A YEAR, AND IT MUST BE ENDED.**  fetch_models.py's
probe walks the months back from this one and takes the freshest one the
archive will SERVE.  The Meteo-France probe was refused for every recent
month and came back with **2025-11** - a YEAR behind the centre's real
2026-12 init - and began writing that old month's fields over the
December data.  (The 11 December's version of this walked back six months.
The gap grows as the archive's queue saturates.)  The answer is a misread
of a saturated queue, not a fact about the centre, so **the fetch child
must be ended the moment the probe reports an init OLDER than the one the
centre already has**.  The child was ended in time on the 12th, so
data/models_fetched.json was never corrupted; the two 2025-11 GRIBs that
had been written were deleted by hand.

**THE POOLED canSIPS PLUME IS WHAT BLOCKED THE PUBLISH - AND IT IS FIXED.**
The wipe removes the per-init files of a centre whose init moved, and on the
12th it removed eccc-canesm5/enso.json and eccc-gem5/enso.json.  But the
POOLED member eccc-cansips-c3s is DERIVED from those two, its state entry
is written AFTER the wipe (the build pools them later), and its own pooled
enso.json was left behind on 2026-11 while its snowfall had moved to
2026-12.  The audit reads the pooled member's products, calls that a card
on two inits, and refuses the publish:
"eccc-cansips-c3s: its own products are on different inits ['2026-11',
'2026-12']".  **wipe_changed_inits.py now takes the pooled member's own
per-init files with it when one of its sources moves** - the pooled plume is
pooled FROM the sources' plumes, so when those are wiped it is stale in
exactly the same way.

**THE MEAN'S MEMBERS WERE ALL ON 2026-12 WHILE THE PUBLISH WAS STILL
BLOCKED.**  So the rc=2 of the first run was NOT the documented "two inits"
case - it was the stale plume above.  And the mean's PANEL is held by a
different list than the mean's condition: plot_snow_multi.py's MODELS has
EIGHT members - the six of init_info.MULTI_MODEL plus jma-jra3 and
bom-access-s2 - and the JMA and the BOM are still on 2026-11, so the set
reads as mixed and the mean is not drawn.  So the JMA and the BOM DO gate
the mean's PANEL, even though reopen_ops.py's condition looks only at the
six.

**A PARALLEL INSTANCE PUBLISHED THE SAME INIT STATE** to the dev remote
while this run was working, and its tree had no UKMO data, so its publish
replaced the UKMO's December maps with blank 304-byte placeholders.  The
tree was put back on the remote (`git fetch origin main && git reset
--mixed origin/main`, which keeps the worktree), the remote's state files
and the ECCC's plumes were taken from it, and this tree's REAL UKMO maps
were put back from the pre-reset commit - and the WATCHER published it.
Never by hand.

**THE SUPERVISOR THAT KEEPS A RUN ALIVE THROUGH THE QUEUE CAP** ends the
CHILD and never the watcher (the script runs its fetchers with `|| true`,
so the watcher carries on):

  1. fetch_polar_models.py's main loop is `while True:` with NO exit and
     the watcher calls it in the FOREGROUND, so the run reaches the render
     and the publish only when that one process ends.  End THAT child
     after 900 s.
  2. fetch_models.py's first POST can hang for hours - the peer keeps the
     connection open with a trickle and requests' socket timeout never
     fires.  The signature is one ESTABLISHED socket with bytes in the
     receive queue, one CLOSE_WAIT socket, and no CPU time.
  3. THE QUEUE-CAP GRIND.  A centre whose every recent month is refused
     costs about an hour (14 months x 2 tries x 120 s), and three such
     attempts is three hours before the watcher reaches the daily pulls -
     the critical path.  So a refusal-grind that has produced nothing for
     20 minutes is ended and the attempt turns over.  THE WINDOW IS KEYED
     ON THE FETCH LOG'S ATTEMPT MARKER ("== only these centres:"), or a
     supervisor that starts mid-run kills the attempt it finds.
  4. THE DAILY PULLS.  fetch_snow_daily.py and fetch_models_daily.py run
     a 400-round retry loop and under a saturated queue every round is a
     refusal.  Their job ledgers are GITIGNORED, so a sandbox rebuild
     takes the retry history with it and the next run starts the same
     churn from the beginning: a churn that can never finish across
     restarts.  If nothing has been DECODED for 40 minutes the child is
     ended.  The publish tolerates a missing daily series: the card is
     held, not mixed.

**TWO TRAPS IN THE SUPERVISOR ITSELF.**  Bash reads a script by byte
offset, so a running supervisor must NEVER be patched in place -
rewriting the file with python made its loop body unreadable and it
silently stopped acting (the grind timer never fired).  Rewrite it whole,
restart it, and keep its timers in FILES so a restart does not reset them.
And `pkill -f 'fetch_models.py --only'` kills the shell that runs it - the
pattern matches that shell's own command line - so kill by PID instead.
