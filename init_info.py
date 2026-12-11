"""Which init a seasonal run is on, and which one it should be on.

The C3S seasonal archive publishes a new init every month: the ECMWF on
the 6th at 12:00 UTC and every other centre on the 10th at 12:00 UTC.  A
centre is therefore on this month's init from its release MOMENT, and
before that the newest init it can have is last month's.

Everything that has to know the init asks here, so that the December
release moves the whole pipeline on its own instead of waiting for a
constant in a script to be edited.
"""
import json
import os
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
STATE = os.path.join(DATA, "models_fetched.json")

# the day of the month each centre's monthly forecast is released
RELEASE_DAY = {"ecmwf": 6}
DEFAULT_RELEASE_DAY = 10

# THE RELEASE HOUR - 12 UTC, for every centre.
#
# Copernicus's own documentation for the seasonal forecast service says it
# plainly ("Summary of available data", ECMWF's knowledge base, and the
# Copernicus service catalogue for the seasonal datasets):
#
#   "Release dates: ECMWF: on the 6th of each month at 12UTC.  All other
#    forecast systems: on the 10th of each month at 12UTC."
#
# THE HOUR MATTERS.  The calendar used to know only the DAY, so a centre
# was treated as "on the new init" from midnight on the 6th - and the
# watcher asked the archive for a date it does not have yet, which the
# archive refuses ("Restricted access to current C3S seasonal forecast
# non-ECMWF contribution").  Before 12:00 UTC on the release day the
# centre is still on the old init, and that is what this now says.
RELEASE_HOUR_UTC = 12

# tag -> (centre, system) for the C3S centres
# THE C3S MULTI-MODEL MEAN'S MEMBERSHIP - the canonical list.
#
# It is a CONSTANT and not "the systems that happened to have data when
# the panel was last drawn".  That distinction matters twice:
#
#   * the audit's mixed-init gate has to watch EVERY member, and a
#     membership file written from whatever was on disk shrinks to one
#     centre after a rebuild - the gate then goes blind exactly when it
#     is needed, in the middle of a December rollover, when the ECMWF
#     moves to the new init on the 6th and the other centres on the
#     10th;
#   * the ECCC is counted ONCE, as the pooled canSIPS, and not twice as
#     the two systems it is built from.
MULTI_MODEL = ("ecmwf-seas5", "ukmo-gloseas6", "meteo-france-s9",
                "eccc-cansips-c3s", "cmcc-sps4", "dwd-gcfs2")

# THE ECCC, IN THE ARCHIVE AND ON THE SITE.
#
# The C3S archive publishes ECCC's two systems as ONE pooled canSIPS
# ensemble, and that pooled tag is the multi-model mean's ECCC member.
# It is NOT a card of its own: the site's ECCC card is `eccc-cansips`,
# which follows ECCC's OWN release - the one of the 1st of the month -
# so the canSIPS on the site is nine days ahead of the archive.
#
# The distinction is made ONCE, here, because every renderer walks the
# same fetch-state file, and a tag that is a member of the mean is
# otherwise published as a card of its own: the split put a second ECCC
# card on the site, with its own snowfall panels, its own ENSO plume and
# its own wind chart, beside the real one.
POOLED_SOURCES = ("eccc-canesm5", "eccc-gem5")
POOLED_MEMBER = "eccc-cansips-c3s"
POOLED_INTO = dict((t, POOLED_MEMBER) for t in POOLED_SOURCES)

# tags that live ONLY inside the multi-model mean's panel: published in
# the mean and nowhere else.  They are in the fetch state - the mean
# needs them there - and they are NOT cards.
MEMBER_ONLY = frozenset((POOLED_MEMBER,))

# A MODEL WHOSE 10 hPa PANEL IS DRAWN FROM ANOTHER MODEL'S DATA.
#
# ECCC's own product carries no upper-air field - the datamart's levels
# are the surface and 2 m above ground - so the card's wind panel is the
# archive's release of the same two systems, the pooled member, and it
# is published under the card's OWN tag.  One ECCC panel, on the
# archive's release, whichever release the card's snowfall is on.
WIND_SOURCE = {"eccc-cansips": POOLED_MEMBER}

# THE SAME FOR THE ENSO PLUME.  ECCC's own product carries no Nino
# indices either, so the card's plume is the archive's release - read
# from the pooled member, so that there is one copy of it and the card's
# own directory holds only what ECCC published.  A card that carried
# the archive's plume beside its own snowfall would show two inits on
# one card, which is the drift the audit exists to catch.
ENSO_SOURCE = {"eccc-cansips": POOLED_MEMBER}

# THE DAILY 10 hPa WIND: HOW MANY DAYS, AND HOW MANY PER REQUEST.
#
# The daily series of a centre covers its own forecast range - the days
# the system actually runs for - and the archive serves it in chunks: a
# request for more than 72 days is refused, and a centre with a big
# ensemble is served a short answer, so it is asked for fewer days at a
# time.
#
# These live here, and not in the pool that fetches them, because the
# SPV panel builder needs them too: a daily series that covers only
# part of a centre's run must not replace the complete one that is
# published.
DAILY_DAYS = {
    "ecmwf-seas5": 215, "ukmo-gloseas6": 215, "eccc-canesm5": 214,
    "eccc-gem5": 214, "cmcc-sps4": 184, "dwd-gcfs2": 184,
    "meteo-france-s9": 215, "jma-jra3": 215, "bom-access-s2": 215,
}

# The days one request may ask for, per centre.  72 days is the archive's
# limit; the UKMO's 60 members, the JMA's 155 and the BoM's 99 come back
# short of that, so they are asked for less.
DAILY_CHUNK = 72
DAILY_CHUNK_LEN = {"ukmo-gloseas6": 36, "jma-jra3": 12, "bom-access-s2": 24}

# How many days short of the full run a series may be and still count as
# the whole thing.  The archive serves the system's own run length, which
# for some systems is a few days short of the window that was asked for.
DAILY_SLACK = 5

CENTRES = {
    "ecmwf-seas5": ("ecmwf", "51"),
    "ukmo-gloseas6": ("ukmo", "610"),
    "meteo-france-s9": ("meteo-france", "9"),
    "cmcc-sps4": ("cmcc", "4"),
    "dwd-gcfs2": ("dwd", "22"),
    "eccc-canesm5": ("eccc", "4"),
    "eccc-gem5": ("eccc", "5"),
    "jma-jra3": ("jma", "4"),
    "bom-access-s2": ("bom", "2"),
}

# THE NOAA PRODUCTS HAVE THEIR OWN CLOCKS TOO.
#
# They are not in the C3S archive - they are read from NOAA and from
# NCEP's CPC - and each one is released on its own date, so they do NOT
# wait for the C3S's 6th and 10th:
#
#   the CFSv2 - the init is dated the 1st of the month, and CPC
#     replaces the seasonal file in place when the run finishes.  The
#     run has a ten-day initial period, so the arrival drifts: the
#     November 2026 init landed on 11 November 2026 at 13:33 UTC, the
#     December one on 29 November 2026 at 21:33:54 UTC (the file's own
#     Last-Modified).  It is probed, not waited for - the init comes
#     out of the data (fetch_cfsv2.py reads it from the lead months).
#
#   the SFSv1 - NOAA's own words, the SFS Beta near-real-time
#     specification: "a 31-member ensemble initialized at the start of
#     each month, delivering a 12-month forecast BY THE 6TH DAY of the
#     NRT month".  Measured: the November 2026 init was in the store
#     on 8 November 2026 at 19:25 UTC.
#
# The owner's word (30 November 2026): "ECCC CanSIPS comes out today
# (November 30th) I believe and CFS, tomorrow on the 1st.. have to also
# factor in when SFS comes in too.. so ECCC and CFS don't have to run
# on the 10th given they come out earlier."
#
# AND THE ECCC's OWN canSIPS (30 November 2026, the owner's decision):
# the card follows ECCC's own release, issued on the 1st, and the C3S
# multi-model mean keeps the archive's pooled pair, released on the 10th.
# ECCC's own product carries NO UPPER-AIR FIELD - the surface wind, the
# surface pressure and the 2 m temperature only - so the card has no
# 10 hPa wind chart, exactly like the CFSv2 and the SFSv1.
NOAA_PRODUCTS = ("cfsv2", "sfsv1")

# THE SFS's OWN NAME, AND ITS OWN VERSION NUMBERS.
#
# NOAA publishes the SFS as a BETA, in experiments, and every experiment
# is a version of it: beta1 was v1.0 and v1.2, beta2 is v2.0, and beta3
# is v3.0 - the update from v2.0 to v3.0 came with the November 2026
# near-real-time run (NOAA's own note, 9 December 2026).  So the name
# the site gives it is "NOAA SFS Beta v3.0" and NOT "SFSv1": that is the
# name of the OPERATIONAL system the beta is a prototype of, and NOAA
# does not publish it in this store.
#
# THE VERSION MATTERS TO A READER.  The v3.0 update changed the land
# surface and the ocean parameterisations, so its numbers are not
# directly comparable with an earlier beta's.
# THE PRODUCTS WHOSE OWN PUBLISHER WRITES THEIR REGISTRY ENTRY.
#
# The EC46's, the EPS's and the GEFSv12's polar sections are drawn and
# published by their own narrow jobs, and those jobs write their own
# registry entry.  The general build must not put its own back over
# theirs - so a repair that takes the remote's registry has to take
# THEIR entries from the remote too.
NARROW_POLAR = ("ec46", "eps", "gefsv12")

SFS_NAME = "NOAA SFS Beta"
# the experiment the current runs come from
SFS_EXPERIMENT = "beta3"
SFS_VERSIONS = {"beta1": "v1.0/v1.2", "beta2": "v2.0",
                "beta3": "v3.0"}


def sfs_version(exp="beta3"):
    """The SFS's own version for an experiment, "v3.0"."""
    return SFS_VERSIONS.get(exp, "")


def sfs_name(exp="beta3"):
    """The name the site gives the SFS: "NOAA SFS Beta v3.0"."""
    v = sfs_version(exp)
    return ("%s %s" % (SFS_NAME, v)).strip()

# EVERY PRODUCT THAT IS NOT A C3S ARCHIVE CENTRE HAS ITS OWN CLOCK.
#
#   cfsv2          - the 1st of the month, at 00:00 UTC
#   sfsv1          - the 6th of the month, at 00:00 UTC
#   eccc-cansips   - ECCC's OWN canSIPS.  The clock is the fallback and
#                    the DATA is the authority (see DATA_DRIVEN below),
#                    because the product does not arrive on the 1st: it
#                    is written on the LAST DAY of the month before the
#                    forecast starts - measured on 30 November 2026, the
#                    December product was written at 12:36:38 GMT on the
#                    30th of November, and the November one at 13:38 on
#                    the 31st of October - and it carries that day as its
#                    init (the "November 30th" the owner remembered).
#   eccc-cansips-c3s - the same two systems as the C3S archive serves
#                    them, which the archive releases on the 10th at
#                    12:00 UTC - this is the multi-model mean's ECCC
#                    member, not the card
PRODUCT_CLOCKS = {
    "cfsv2": (1, 0),
    "sfsv1": (6, 0),
    "eccc-cansips": (1, 0),
    "eccc-cansips-c3s": (10, 12),
}

# THE PRODUCTS WHOSE INIT COMES OUT OF THE DATA, NOT OUT OF A CLOCK.
# The CFSv2's init is read from its lead months and the SFSv1's from the
# store, and ECCC's own canSIPS carries its init in the file name - so
# for these the DATA is the authority and the clock is only the
# baseline the arrival is measured against.
DATA_DRIVEN = ("cfsv2", "sfsv1", "eccc-cansips")


def clock_of(tag):
    """The nominal release moment of a tag's monthly init.

    -> (day of the month, hour UTC)

    The C3S centres are on the archive's calendar (the ECMWF on the 6th
    at 12:00 UTC, every other centre on the 10th at 12:00 UTC) and the
    NOAA products are on their own.
    """
    if tag in PRODUCT_CLOCKS:
        return PRODUCT_CLOCKS[tag]
    return (release_day(tag), RELEASE_HOUR_UTC)


def centre_of(tag):
    """The C3S centre a model tag belongs to."""
    if tag in CENTRES:
        return CENTRES[tag][0]
    return CENTRES.get(tag, (tag, ""))[0]


def release_day(tag):
    """The day of the month a centre's new init is released on."""
    return RELEASE_DAY.get(centre_of(tag), DEFAULT_RELEASE_DAY)


def release_when(tag, when=None):
    """The UTC moment the centre's CURRENT init was released.

    The release calendar is a DAY and an HOUR: the ECMWF on the 6th at
    12:00 UTC, every other centre on the 10th at 12:00 UTC.  This is
    what the watcher is timed off, and it is also the baseline the
    measured arrival times are compared against.
    """
    import datetime
    when = when or datetime.datetime.now(datetime.timezone.utc)
    day, hour = clock_of(tag)
    y, m = when.year, when.month
    if when.day < day or (when.day == day and when.hour < hour):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return datetime.datetime(y, m, day, hour,
                             tzinfo=datetime.timezone.utc)


def next_release(tag, when=None):
    """The UTC moment the centre's NEXT init is expected to be released.

    For the ECMWF at 05:00 UTC on the 6th this is the 6th at 12:00 UTC;
    at 13:00 UTC on the 6th it is the 6th of NEXT month at 12:00 UTC.
    The watcher runs on its own clock, so it needs to know which release
    it is waiting for.
    """
    import datetime
    when = when or datetime.datetime.now(datetime.timezone.utc)
    moment = release_when(tag, when)
    day, hour = clock_of(tag)
    nxt = datetime.datetime(moment.year, moment.month, day, hour,
                            tzinfo=datetime.timezone.utc)
    if when < nxt:
        return nxt
    y, m = nxt.year, nxt.month + 1
    if m == 13:
        y, m = y + 1, 1
    return datetime.datetime(y, m, day, hour,
                             tzinfo=datetime.timezone.utc)


def due(tag, when=None):
    """Has THIS cycle's release moment passed for this centre?

    Before it, the centre is not behind at all - it simply has not been
    released, and the archive will refuse the date.  Nothing is asked of
    it until its own moment.
    """
    import datetime
    when = when or datetime.datetime.now(datetime.timezone.utc)
    day, hour = clock_of(tag)
    moment = datetime.datetime(when.year, when.month, day, hour,
                               tzinfo=datetime.timezone.utc)
    return when >= moment


def now():
    """The current UTC time.

    A hook, so that the tests can move the clock.  The release calendar
    is a function of the HOUR - a centre is on the new init from its
    release moment, not from midnight - and a test that cannot move the
    hour cannot test the calendar at all.
    """
    import datetime
    return datetime.datetime.now(datetime.timezone.utc)


def newest_init(tag, when=None):
    """The newest init a centre could be serving now.

    Before its release MOMENT a centre is still on last month's init, so
    a request is not made for a date the archive does not have yet and
    the queue is not spent on it.
    """
    when = when or now()
    day, hour = clock_of(tag)
    y, m = when.year, when.month
    if (when.day < day or
            (when.day == day and when.hour < hour)):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return "%04d-%02d" % (y, m)


def recorded_init(tag, default=None):
    """The init a model is recorded on in the state file."""
    st = {}
    if os.path.exists(STATE):
        try:
            st = json.load(open(STATE))
        except Exception:
            st = {}
    return st.get(tag, {}).get("init") or (default or newest_init(tag))


def state():
    """The whole state file, or an empty dict."""
    if os.path.exists(STATE):
        try:
            return json.load(open(STATE))
        except Exception:
            pass
    return {}
