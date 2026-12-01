"""WHAT A CARD'S SNOWFALL ANOMALY IS MEASURED AGAINST.

THE HOUSE RULE: the climatology must come from the same product as the
data it normalises.  The C3S archive's hindcast_climate_mean IS the
model's own climate, so those cards need no declaration and this says
nothing about them.

Two cards have no hindcast of their own - ECCC's canSIPS and NOAA's
CFSv2 - and their baseline is ERA5's 1991-2020 climatology, which is a
DECLARED APPROXIMATION.  The map's legend, the panel's descriptor and
the card's caption all have to say so, and they all read the same
sentence out of the climatology file's own metadata, so the three of them
can never drift apart.

The declaration lives here so that the route which fetches a model, the
exporter which draws its map, the renderer which draws its panels and
the registry which writes its captions all read one definition - and not
four copies of it.
"""
import json

import numpy as np

# THE ERA5 APPROXIMATION, in the three forms the site needs:
#   label  - the map's field button
#   note   - the map's legend sentence, which reads
#            "Snowfall anomaly <note> (<model>), inches"
#   caption - the panel descriptor and the card's caption
ERA5_BASELINE = {
    "kind": "era5",
    "label": "Anomaly vs the ERA5 climate",
    "note": ("against ERA5's 1991-2020 snowfall climatology - a declared "
             "approximation, because this model has no hindcast of its "
             "own to measure against"),
    "caption": ("anomaly vs ERA5's 1991-2020 snowfall climatology "
                "(a declared approximation)"),
}


def clim_baseline(path):
    """-> the baseline declaration of a climatology file, or None.

    The declaration lives in the file's own metadata, so the route that
    fetched the data is the one that says what it is measuring against.
    A GRIB from the C3S archive carries no metadata: it is the model's
    own hindcast climate, and None means exactly that - the default
    wording is right for it.
    """
    if not path or not path.endswith(".npz"):
        return None
    try:
        d = np.load(path, allow_pickle=True)
        m = json.loads(str(d["meta"]))
    except Exception:
        return None
    b = m.get("baseline")
    return b if isinstance(b, dict) and b.get("kind") else None
