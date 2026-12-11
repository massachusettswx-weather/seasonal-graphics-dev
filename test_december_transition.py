"""A dry run of the December rollover, with no network and no real data.

The December release must move the whole site in one step: every model
picks up the new init, every label follows the data, and nothing is
published while the centres are on two different inits.

This test checks the three things that can break that:

  1. the release calendar - which init a centre can be on on a given day;
  2. the wipe - that a centre whose init moves loses its old derived
     files, so a stale panel cannot survive the switch;
  3. the gate - that a mixed state is refused and a coherent one is let
     through.

Run:  python3 test_december_transition.py
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import init_info                                            # noqa: E402

ok = True


def check(name, got, want):
    global ok
    good = got == want
    ok = ok and good
    print("   %-52s %-22s %s" % (name, got, "ok" if good else "WRONG (want %s)" % want))


def calendar():
    print("1. the release calendar")
    # the ECMWF publishes on the 6th, every other centre on the 10th
    #
    # The calendar is a function of the HOUR, so the test moves the
    # clock and not the day: init_info.now() is the hook.
    real_now = init_info.now

    def at(y, m, d):
        init_info.now = lambda: real_now.__call__().replace(
            year=y, month=m, day=d)

    try:
        at(2026, 12, 5)
        check("the ECMWF on 5 December", init_info.newest_init("ecmwf-seas5"),
              "2026-11")
        check("the UKMO on 5 December", init_info.newest_init("ukmo-gloseas6"),
              "2026-11")
        at(2026, 12, 7)
        check("the ECMWF on 7 December", init_info.newest_init("ecmwf-seas5"),
              "2026-12")
        check("the UKMO on 7 December", init_info.newest_init("ukmo-gloseas6"),
              "2026-11")
        at(2026, 12, 11)
        check("the UKMO on 11 December", init_info.newest_init("ukmo-gloseas6"),
              "2026-12")
        at(2027, 1, 3)
        check("the ECMWF on 3 January", init_info.newest_init("ecmwf-seas5"),
              "2026-12")
        check("the UKMO on 3 January", init_info.newest_init("ukmo-gloseas6"),
              "2026-12")
    finally:
        init_info.now = real_now


def wipe():
    print("2. the wipe when a centre's init moves")
    import run_nov_queue
    tmp = tempfile.mkdtemp(prefix="wipe-test-")
    try:
        d = os.path.join(tmp, "models", "ukmo-gloseas6")
        os.makedirs(d)
        names = ["u10_daily.npz", "snowfall_ext.npz", "enso.json",
                 "sst_extended.npz", "u10_daily_c0.grib", "u10_daily_c1.grib",
                 "u10_daily_c2.grib", "snowfall_ext.grib"]
        for n in names:
            open(os.path.join(d, n), "w").write("x")
        # a file that must survive: the monthly wind is re-fetched, not wiped
        keep = "u10_monthly.grib"
        open(os.path.join(d, keep), "w").write("x")
        old = run_nov_queue.MDIR
        run_nov_queue.MDIR = os.path.join(tmp, "models")
        try:
            run_nov_queue.wipe_centre("ukmo-gloseas6")
        finally:
            run_nov_queue.MDIR = old
        left = sorted(os.listdir(d))
        # THE PLUME STAYS.  It is drawn from the centre's own SST and it
        # carries its own init, so it is not a leftover of the old init -
        # it is the old init's ANSWER, and the answer is still true
        # until the SST moves.  Wiping it would let the card move to the
        # new init with the old plume on it, which is the two months at
        # once that the house rules are against.  Leaving it alone makes
        # the card wait until the new SST is in.
        check("the derived files are gone", left, sorted([keep, "enso.json"]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_gate():
    """Run the audit's gate in this process and return (code, output)."""
    import io
    import contextlib
    import audit_inits
    argv = sys.argv
    sys.argv = ["audit_inits.py", "--gate"]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = audit_inits.main()
    finally:
        sys.argv = argv
    return rc, buf.getvalue()


def gate():
    print("3. the publish gate")
    import audit_inits
    real_products = audit_inits.products
    try:
        # A MIXED STATE: one model's own products are on two inits.
        #
        # The audit reads the products from the data on disk, so the test
        # hands it a fixed table instead.  The point of the check is the
        # GATE, not whatever happens to be on the machine this runs on -
        # and the check used to pass only because the disk happened to be
        # in a mixed state, which is a test that stops testing the thing
        # it was written for the moment the site is coherent again.
        audit_inits.products = lambda tag: (
            {"snowfall": "2026-12", "u10": "2026-11"}
            if tag == "ecmwf-seas5" else {})
        rc, out = run_gate()
        check("a mixed state is refused", rc, 1)
        check("the refusal says why", "MIXED PRODUCTS" in out, True)

        # A REGISTRY THAT DISAGREES WITH THE DATA IS REFUSED.  The
        # ECMWF's card says December and its own products say November.
        audit_inits.products = lambda tag: (
            {"snowfall": "2026-11"} if tag == "ecmwf-seas5" else {})
        rc, out = run_gate()
        check("a registry that disagrees with the data is refused", rc, 1)

        # A COHERENT STATE IS LET THROUGH: every model on one init, and
        # the registry saying the same thing.
        audit_inits.products = lambda tag: (
            {"snowfall": "2026-12"} if tag in ("ecmwf-seas5", "ukmo-gloseas6")
            else {})
        rc, out = run_gate()
        check("a coherent state is let through", rc, 0)
    finally:
        audit_inits.products = real_products


if __name__ == "__main__":
    calendar()
    wipe()
    gate()
    print()
    print("the transition is sound" if ok else "SOMETHING IS WRONG")
    sys.exit(0 if ok else 1)
