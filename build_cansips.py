"""Build the ECCC canSIPS product - the two ECCC systems pooled.

canSIPS is the Environment Canada seasonal prediction system: CanESM5.1p1bc
and GEM5.2-NEMO are run side by side, twenty members each, and the official
product is the forty-member multi-model ensemble.  Rather than show the two
systems separately, this writes their pooled product into
data/models/eccc-cansips/ in exactly the same file formats the renderers
already read, so nothing downstream has to know it is a merge:

  - the forecast and the hindcast climate are the two GRIB files
    concatenated, so the ensemble mean is over all forty members and the
    climate is the mean of the two systems' own climates;
  - the daily wind series has the two sets of member traces stacked;
  - the ENSO plume has the two sets of member values stacked, so the
    spread it shows is the whole forty-member ensemble.

Both systems run on the same 1 degree grid, the same lead months and the
same valid dates, so nothing has to be interpolated or trimmed.  The script
is idempotent and is run before every render, because the pool keeps
refreshing the two source systems.

Run:  python3 build_cansips.py
"""
import os
import json
import shutil

import numpy as np
import init_info

HERE = os.path.dirname(os.path.abspath(__file__))
MDIR = os.path.join(HERE, "data", "models")
SRC = list(init_info.POOLED_SOURCES)
# THE ARCHIVE'S PAIR IS THE MULTI-MODEL MEAN's ECCC MEMBER, not the
# card.  The card follows ECCC's OWN release, issued on the 1st of
# the month (fetch_eccc_cansips.py); the archive releases the same two
# systems on the 10th, and the mean waits for it.
DST = init_info.POOLED_MEMBER
CARD = "eccc-cansips"
NAME = "ECCC canSIPS"


def log(msg):
    print("   %s" % msg, flush=True)


def concat_grib(dst, paths):
    """Concatenate GRIB files.  Each message is self-delimiting, so the
    result is simply one file holding every member of every system."""
    with open(dst, "wb") as out:
        for p in paths:
            if not os.path.exists(p):
                return False
            with open(p, "rb") as f:
                shutil.copyfileobj(f, out, 1024 * 1024)
    return True


def merge_u10(dst, paths):
    """Stack the member traces of the two systems into one array."""
    ds = [np.load(p, allow_pickle=True) for p in paths]
    dates = ds[0]["dates"]
    for d in ds:
        if len(d["dates"]) != len(dates) or \
           not np.array_equal(d["dates"], dates):
            return False, None
    m60 = np.concatenate([d["members60"] for d in ds], axis=0)
    mnh = np.concatenate([d["members_nh"] for d in ds], axis=0)
    n = m60.shape[0]
    np.savez(dst, dates=dates, members60=m60, members_nh=mnh,
             member_numbers=np.arange(1, n + 1),
             meta=json.dumps({"tag": DST, "centre": "eccc",
                              "system": "cansips", "init": src_init(),
                              "merged_from": SRC}))
    return True, n


def src_init():
    """The init the two pooled systems are on.

    The canSIPS ensemble is whatever the ECCC's own two systems are on,
    so the label follows them and not a constant.
    """
    st = {}
    sp = os.path.join(HERE, "data", "models_fetched.json")
    if os.path.exists(sp):
        try:
            st = json.load(open(sp))
        except Exception:
            st = {}
    inits = [st.get(t, {}).get("init") for t in SRC if st.get(t, {}).get("init")]
    if not inits:
        return init_info.newest_init("ecmwf-seas5")
    return max(inits)


def merge_enso(dst, paths):
    """Stack the member values of the two systems, month by month."""
    es = [json.load(open(p)) for p in paths]
    months = es[0]["months"]
    for e in es:
        if e["months"] != months:
            # only the months both systems carry
            months = [m for m in months if m in e["months"]]
    if not months:
        return False, 0
    out = {"kind": es[0].get("kind", "c3s-sst"), "init": es[0].get("init"),
           "months": months,
           "basins": es[0].get("basins", ["Nino 3.4", "Nino 3", "Nino 4",
                                          "Nino 1+2"])}
    series = {}
    n = 0
    for b in out["basins"]:
        per_month = []
        for m in months:
            vals = []
            for e in es:
                if b not in e.get("series", {}):
                    continue
                k = e["months"].index(m)
                try:
                    vals.extend(list(e["series"][b][k]))
                except Exception:
                    pass
            n = max(n, len(vals))
            per_month.append(vals)
        series[b] = per_month
    out["series"] = series
    trop = []
    for m in months:
        vals = []
        for e in es:
            k = e["months"].index(m)
            try:
                vals.extend(list(e["tropical"][k]))
            except Exception:
                pass
        trop.append(vals)
    out["tropical"] = trop
    json.dump(out, open(dst, "w"))
    return True, n


def merge_ext(dst, paths):
    """Stack the lead-month-seven accumulations of the two systems."""
    ds = [np.load(p, allow_pickle=True) for p in paths]
    months = [str(m) for m in ds[0]["months"]]
    for d in ds:
        if [str(m) for m in d["months"]] != months:
            return False
    acc = np.concatenate([np.asarray(d["acc"], float) for d in ds], axis=0)
    nd = np.asarray(ds[0]["ndays"]) if "ndays" in ds[0].files else None
    kw = {"months": np.array(months), "lat": np.asarray(ds[0]["lat"], float),
          "lon": np.asarray(ds[0]["lon"], float), "acc": acc}
    if nd is not None:
        kw["ndays"] = nd
    np.savez(dst, **kw)
    return True


def build_into(d, srcs, wind=True):
    """The pooled product, written into one directory.

    ONLY THE FILES OF THE MEMBER'S OWN INIT ARE POOLED.

    The two ECCC systems do not move together: the archive's wind for
    them can be on the new init while their snowfall is still on the
    old one.  A pooled member that took one field from each month would
    be a mixed set, and the rule is that the mean is never drawn from a
    mixed set - so the file that is on another init is left out, and the
    member waits whole until the rest of the ECCC has moved.
    """
    os.makedirs(d, exist_ok=True)
    want = src_init()

    def on_init(path, kind):
        """-> True when the file belongs to the member's own init."""
        try:
            if kind == "grib":
                from audit_inits import grib_init
                got = grib_init(path)
            elif kind == "npz":
                from audit_inits import npz_init
                got = npz_init(path)
            elif kind == "json":
                from audit_inits import json_init
                got = json_init(path)
            else:
                return True          # the hindcast does not change
        except Exception:
            return True
        if not got:
            return True              # an unreadable file is not a fault
        if got != want:
            log("%s: %s is on %s, not on %s - left out of the pooled member"
                % (os.path.basename(path), os.path.basename(path), got, want))
            return False
        return True

    # the forecast: one file holding every member
    ps = [os.path.join(s, "snowfall_monthly.grib") for s in srcs]
    if not all(os.path.exists(p) for p in ps):
        log("snowfall_monthly: not all the source files are there")
    elif not all(on_init(p, "grib") for p in ps):
        log("snowfall_monthly: a source is on another init - not pooled")
    else:
        concat_grib(os.path.join(d, "snowfall_monthly.grib"), ps)
        log("snowfall_monthly: the two systems' members in one file")

    # the hindcast climate: it does not change between the inits, so it
    # is pooled whatever init the sources are on
    ps = [os.path.join(s, "snowfall_hindcast.grib") for s in srcs]
    if all(os.path.exists(p) for p in ps):
        concat_grib(os.path.join(d, "snowfall_hindcast.grib"), ps)
        log("snowfall_hindcast: the two systems' climate in one file")

    # the lead month past the sixth, when both systems have it
    ps = [os.path.join(s, "snowfall_ext.npz") for s in srcs]
    if all(os.path.exists(p) for p in ps) and \
            all(on_init(p, "npz") for p in ps):
        try:
            if merge_ext(os.path.join(d, "snowfall_ext.npz"), ps):
                log("snowfall_ext: the two systems' accumulations pooled")
        except Exception as e:
            log("snowfall_ext: skipped (%s)" % e)

    # the daily wind
    ps = [os.path.join(s, "u10_daily.npz") for s in srcs]
    if all(os.path.exists(p) for p in ps) and \
            all(on_init(p, "npz") for p in ps):
        ok, n = merge_u10(os.path.join(d, "u10_daily.npz"), ps)
        if ok:
            log("u10_daily: %d member traces pooled" % n)

    # THE MONTHLY WIND - the archive's upper air for the two systems.
    #
    # It goes into the POOLED member and not into the card: ECCC's own
    # product carries no upper-air field at all, so the card's 10 hPa
    # panel is this product, read from here (init_info.WIND_SOURCE).
    ps = [os.path.join(s, "u10_monthly.grib") for s in srcs]
    if wind and all(os.path.exists(p) for p in ps) and \
            all(on_init(p, "grib") for p in ps):
        concat_grib(os.path.join(d, "u10_monthly.grib"), ps)
        log("u10_monthly: the two systems' upper air in one file")

    # the ENSO plume
    ps = [os.path.join(s, "enso.json") for s in srcs]
    if all(os.path.exists(p) for p in ps) and \
            all(on_init(p, "json") for p in ps):
        ok, n = merge_enso(os.path.join(d, "enso.json"), ps)
        if ok:
            log("enso: %d members pooled over %d months"
                % (n, len(json.load(open(os.path.join(d, "enso.json")))["months"])))

    # the sea surface temperature the plume is built on
    ps = [os.path.join(s, "sst_monthly.grib") for s in srcs]
    if all(os.path.exists(p) for p in ps) and \
            all(on_init(p, "grib") for p in ps):
        concat_grib(os.path.join(d, "sst_monthly.grib"), ps)

    # the member count, for the registration
    members = 0
    up = os.path.join(d, "u10_daily.npz")
    if os.path.exists(up):
        members = int(np.load(up, allow_pickle=True)["members60"].shape[0])
    ep = os.path.join(d, "enso.json")
    if os.path.exists(ep):
        e = json.load(open(ep))
        members = max(members, len(e["series"]["Nino 3.4"][0]))
    return members


def main():
    srcs = [os.path.join(MDIR, s) for s in SRC]
    for s in srcs:
        if not os.path.isdir(s):
            print("   the canSIPS sources are not all there - skipped")
            return

    # THE ARCHIVE'S POOLED PAIR - the multi-model mean's ECCC member.
    d = os.path.join(MDIR, DST)
    members = build_into(d, srcs, wind=True)
    log("%s: the two systems' members in one file" % DST)

    # THE CARD.  Until ECCC's own release can be fetched, the card keeps
    # showing the archive's pooled product, so the site behaves exactly
    # as it did.  When the ECCC's own data is on the card, this leaves it
    # alone - the card then follows the 1st and the mean the 10th.
    card = os.path.join(MDIR, CARD)
    own = os.path.join(card, "snowfall_monthly.npz")
    if os.path.exists(own):
        log("the card carries ECCC's own release - its snowfall is left alone")
        # THE ARCHIVE'S GRIB GOES.  The renderer reads the GRIB in
        # preference to the card's own npz, so a card still holding the
        # pooled GRIB would draw the ARCHIVE's snowfall while claiming
        # ECCC's own init - the drift this site keeps fixing.
        for stale in ("snowfall_monthly.grib", "snowfall_hindcast.grib"):
            p = os.path.join(card, stale)
            if os.path.exists(p):
                os.remove(p)
                log("removed the card's stale %s - the archive's copy" % stale)
    else:
        build_into(card, srcs, wind=False)
        log("the card keeps the archive's pooled product until ECCC's own "
            "release can be fetched")

    # THE CARD'S PLUME.  ECCC's own product carries no Nino indices of
    # its own, so the card's plume is the ARCHIVE's release - and it is
    # read from the pooled member (init_info.ENSO_SOURCE), so there is
    # one copy of it.  A copy left in the card's own directory would be
    # the archive's data sitting beside the card's own snowfall, and the
    # audit reads two inits on one card as a fault.
    stale_enso = os.path.join(card, "enso.json")
    if os.path.exists(stale_enso):
        os.remove(stale_enso)
        log("removed the card's copy of the plume - it is the archive's, and "
            "it is read from the pooled member")

    # register it
    sp = os.path.join(HERE, "data", "models_fetched.json")
    st = json.load(open(sp))
    st[DST] = {
        "name": NAME,
        "centre": "eccc",
        "system": "cansips",
        "init": src_init(),
        "members": members,
        "leads": 7,
        "merged_from": SRC,
        "note": "the archive's two ECCC systems, pooled - the multi-model "
                "mean's ECCC member. The card itself follows ECCC's own "
                "release, issued on the 1st of the month.",
    }
    if not os.path.exists(own):
        st[CARD] = dict(st[DST])
        st[CARD]["note"] = ("until ECCC's own release can be fetched the card "
                            "carries the archive's pooled product - the two "
                            "systems as the C3S serves them. ECCC's own "
                            "release is issued on the 1st of the month, and "
                            "its 10 hPa panel and its ENSO plume are the "
                            "archive's release either way.")
    json.dump(st, open(sp, "w"), indent=1, sort_keys=True)
    log("registered %s with %d members" % (DST, members))


if __name__ == "__main__":
    main()
