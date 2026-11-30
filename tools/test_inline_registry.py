#!/usr/bin/env python3
"""
The pages' own registries must say what the registry says.

The pages carry a copy of the registry (the `const MODELS={...}` blob) and
the front page carries the model's card.  A narrow publisher patches that
copy instead of rebuilding the page - the tree cannot rebuild it, because
a fresh clone does not hold the build artifacts the pages were built with.

So every field the publisher's entry carries has to be brought forward,
or the page ends up saying one thing and showing another.  Two were not:

  * the EPS's entry keeps "run" and "cycle", and the patch left them
    alone.  The development copy's pages said "20261128 12Z" beside the
    29 November 12Z chart - the reader was told the run was a day old
    while the picture beside it was the new one;
  * the GEFSv12's card on the front page is static HTML and nobody
    patched it, so it kept the init the page was built with (2026-11-27)
    while the registry beside it said 2026-11-28.

Run it directly:

    python3 tools/test_inline_registry.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import publish_polar_eps as EPS
import publish_polar_subseasonal as GEFS


def page_with_entry(entry, model_id):
    """A page that carries the registry, the way the built pages do."""
    body = ('<html><body><p>text</p>\n<script>\nconst MODELS=%s;\n'
            'const POLARMODELS={"%s": {"id": "%s", "name": "x", '
            '"file": "assets/polar/old.png"}};\n</script></body></html>'
            % (json.dumps({"other": {"id": "other"}}), model_id, model_id))
    # the blob has to carry the entry
    blob = {"other": {"id": "other"}, model_id: entry}
    body = body.replace(json.dumps({"other": {"id": "other"}}),
                         json.dumps(blob), 1)
    return body


def blob_of(text, name="MODELS"):
    start = text.find("const %s=" % name)
    assert start >= 0, "no %s blob" % name
    start = text.index("{", start)
    depth, i = 0, start
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start:i + 1])
        i += 1
    raise AssertionError("the blob is not closed")


def test_eps_run_and_cycle():
    """The EPS's run and cycle must follow the entry."""
    stale = {"id": "eps", "name": "ECMWF EPS", "init": "2026-11-28",
             "cycle": ["12Z"], "run": "20261128 12Z", "members": 51,
             "note": "the note", "polar": {"file": "assets/polar/old.png"},
             "polar_sectors": {"file": "assets/polar/old.png"}}
    text = page_with_entry(stale, "eps")
    entry = dict(stale)
    entry["init"] = "2026-11-29"
    entry["cycle"] = ["12Z"]
    entry["run"] = "20261129 12Z"
    entry["members"] = 51
    out = EPS.add_inline(text, "MODELS", entry, "20261129203827")
    got = blob_of(out)["eps"]
    assert got["run"] == "20261129 12Z", \
        "the run was not brought forward: %r" % got.get("run")
    assert got["init"] == "2026-11-29", \
        "the init was not brought forward: %r" % got.get("init")
    assert got["cycle"] == ["12Z"], \
        "the cycle was not brought forward: %r" % got.get("cycle")
    assert "?v=20261129203827" in got["polar"]["file"], \
        "the chart URL did not carry the new version"
    print("ok  the EPS's run and cycle are brought forward")


def test_gefs_home_card():
    """The front page's card must follow the entry."""
    card_old = ('<a class="model" href="model.html?m=gefsv12">\n'
                '  <h3>NOAA GEFSv12</h3>\n'
                '  <div class="meta">the note</div>\n'
                '  <div class="tags"><span class="tag">31 members</span>'
                '<span class="tag">init 2026-11-27</span></div>\n'
                '</a>')
    page = ('<html><body><div class="models">\n%s\n'
            '<a class="model" href="model.html?m=ecmwf-seas5"><h3>x</h3></a>\n'
            '</div></body></html>' % card_old)
    entry = {"id": "gefsv12", "name": "NOAA GEFSv12", "members": 31,
             "init": "2026-11-28", "note": "the note"}
    card = GEFS.build_card(entry, "gefsv12")
    out = GEFS.add_model_card(page, card, "gefsv12")
    assert out is not None, "the card was not written"
    assert "init 2026-11-28" in out, \
        "the card did not follow the entry:\n%s" % out[:400]
    assert "init 2026-11-27" not in out, "the old init is still on the page"
    assert out.count('href="model.html?m=gefsv12"') == 1, \
        "the card was written twice"
    print("ok  the front page's card follows the entry")


def test_gefs_inline_init():
    """The pages' own registry must follow the GEFSv12's init."""
    stale = {"id": "gefsv12", "name": "NOAA GEFSv12", "init": "2026-11-27",
             "members": 31, "note": "the note",
             "polar": {"file": "assets/polar/old.png"},
             "polar_sectors": {"file": "assets/polar/old.png"}}
    text = page_with_entry(stale, "gefsv12")
    out = GEFS.patch_inline(text, "2026-11-28", "20261130041214")
    got = blob_of(out)["gefsv12"]
    assert got["init"] == "2026-11-28", \
        "the init was not brought forward: %r" % got.get("init")
    assert "?v=20261130041214" in got["polar"]["file"], \
        "the chart URL did not carry the new version"
    print("ok  the GEFSv12's init is brought forward")


def test_ec46_note():
    """The EC46's status line must not contradict itself."""
    sys.path.insert(0, os.path.dirname(HERE))
    import build_polar_page as B
    reg = {"models": [{"id": "ec46", "init": "2026-11-27"}]}
    # the probe is BEHIND the run the page carries - the case of 30
    # November 2026, and the one that produced the contradiction
    status = {"newest_in_store": "2026-11-26", "checked": "2026-11-28 21:45 UTC"}
    note = B.ec46_note(reg=reg, status=status)
    assert "is not there yet" not in note, \
        "the note claims a run is missing while the page carries it:\n%s" % note
    assert "which is the newest in ECMWF" not in note, \
        "the note claims the newest while the probe is behind:\n%s" % note
    assert "27 November 2026" in note, "the note lost the carried run:\n%s" % note
    print("ok  the EC46's status line does not contradict itself")

    # a fresh probe, and the archive ahead of the page: both are said
    status = {"newest_in_store": "2026-11-28", "checked": "2026-11-29 21:45 UTC"}
    note = B.ec46_note(reg=reg, status=status)
    assert "already has the run of 28 November 2026" in note, \
        "the note does not say what the archive holds:\n%s" % note
    print("ok  the EC46's status line says what the archive holds")


def test_refresh_note():
    """The publisher must bring the status line up to date."""
    import publish_polar_ec46 as EC46
    page = ('<html><body><p class="note" id="polarNote" data-model="ec46" '
            'hidden>The chart carries the run of 27 November 2026 (00Z), '
            'which is the newest in ECMWF&#x27;s archive. The run of 27 '
            'November 2026 is not there yet - it is pulled the moment it '
            'lands. (Checked 28 November 2026, 21:45 UTC.)</p>'
            '</body></html>')
    src = os.path.join(HERE, "..", "_note_test_src")
    os.makedirs(os.path.join(src, "data"), exist_ok=True)
    with open(os.path.join(src, "data", "polar_ec46_status.json"), "w") as fh:
        json.dump({"newest_in_store": "2026-11-26",
                   "checked": "2026-11-28 21:45 UTC"}, fh)
    reg = {"models": [{"id": "ec46", "init": "2026-11-27"}]}
    out = EC46.refresh_note(page, src, reg)
    assert out is not None, "the note was not refreshed"
    assert "is not there yet" not in out, \
        "the contradictory sentence is still there:\n%s" % out
    assert "27 November 2026" in out, "the carried run was lost:\n%s" % out
    import shutil
    shutil.rmtree(src, ignore_errors=True)
    print("ok  the publisher brings the status line up to date")


def main():
    test_eps_run_and_cycle()
    test_gefs_home_card()
    test_gefs_inline_init()
    test_ec46_note()
    test_refresh_note()
    print("\nok  the pages' registries follow the registry")
    return 0


if __name__ == "__main__":
    sys.exit(main())
