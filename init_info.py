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
                "eccc-cansips", "cmcc-sps4", "dwd-gcfs2")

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
    day = release_day(tag)
    y, m = when.year, when.month
    if when.day < day or (when.day == day and when.hour < RELEASE_HOUR_UTC):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return datetime.datetime(y, m, day, RELEASE_HOUR_UTC,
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
    nxt = datetime.datetime(moment.year, moment.month,
                            release_day(tag), RELEASE_HOUR_UTC,
                            tzinfo=datetime.timezone.utc)
    if when < nxt:
        return nxt
    y, m = nxt.year, nxt.month + 1
    if m == 13:
        y, m = y + 1, 1
    return datetime.datetime(y, m, release_day(tag), RELEASE_HOUR_UTC,
                             tzinfo=datetime.timezone.utc)


def due(tag, when=None):
    """Has THIS cycle's release moment passed for this centre?

    Before it, the centre is not behind at all - it simply has not been
    released, and the archive will refuse the date.  Nothing is asked of
    it until its own moment.
    """
    import datetime
    when = when or datetime.datetime.now(datetime.timezone.utc)
    day = release_day(tag)
    moment = datetime.datetime(when.year, when.month, day,
                               RELEASE_HOUR_UTC,
                               tzinfo=datetime.timezone.utc)
    return when >= moment


def newest_init(tag, when=None):
    """The newest init a centre could be serving now.

    Before its release MOMENT a centre is still on last month's init, so
    a request is not made for a date the archive does not have yet and
    the queue is not spent on it.
    """
    import datetime
    when = when or datetime.datetime.now(datetime.timezone.utc)
    day = release_day(tag)
    y, m = when.year, when.month
    if (when.day < day or
            (when.day == day and when.hour < RELEASE_HOUR_UTC)):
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
