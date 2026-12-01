"""Write the anomaly baseline declaration into a climatology file.

The routes that fetch a model write the declaration into the
climatology file's own metadata when they write the file (see
fetch_eccc_cansips.py and fetch_cfsv2.py).  This is the repair for the
files that were written before the declaration existed, so the card does
not have to be fetched again to say what it is measuring against.

usage: python3 tools/declare_baseline.py <file.npz> [--era5|--model]
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from snow_baseline import ERA5_BASELINE      # noqa: E402

OWN_BASELINE = {
    "kind": "model",
    "label": "Anomaly vs its own hindcast",
    "note": "against the model's own 1991-2020 hindcast climate",
    "caption": None,          # the caller fills in the model's own name
}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    kind = "era5"
    if "--model" in sys.argv:
        kind = "model"
    if not args:
        print(__doc__)
        return 1
    p = args[0]
    if not os.path.exists(p):
        print("no such file: %s" % p)
        return 1
    d = np.load(p, allow_pickle=True)
    keep = {k: d[k] for k in d.files}
    try:
        meta = json.loads(str(d["meta"]))
    except Exception:
        meta = {}
    meta["baseline"] = ERA5_BASELINE if kind == "era5" else OWN_BASELINE
    keep["meta"] = np.array(json.dumps(meta))
    np.savez_compressed(p, **keep)
    print("%s: baseline declared as %s" % (p, meta["baseline"]["kind"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
