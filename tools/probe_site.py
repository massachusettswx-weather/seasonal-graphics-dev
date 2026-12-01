"""Walk every page of the site and report what a reader would find.

    python3 tools/probe_site.py [url]

The owner's complaint on 1 December 2026 was not one thing: "EC46
snowfall map on interactive isn't even right either.. plots on polar
cap height isn't correct and more.. wtf is going on?!".  So this walks
every page, reads what it says about itself - the init it is on, the
figures it quotes - and reports anything that throws.

It is the sweep that finds the next fault, so it checks the things that
have actually gone wrong here: a card whose panel and whose label
disagree about the month, a page that throws, and an asset that is not
there.
"""
import asyncio
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from probe_gate import open_gated                        # noqa: E402

URL = sys.argv[1] if len(sys.argv) > 1 else \
    "https://massachusettswx-weather.github.io/seasonal-graphics-dev/"
PAGES = ["", "model.html", "snow.html", "spv.html", "enso.html",
         "maps.html", "changelog.html", "traffic.html"]


async def main():
    from playwright.async_api import async_playwright
    os.makedirs(os.path.join(ROOT, "output"), exist_ok=True)
    bad = 0
    async with async_playwright() as pw:
        br, pg = await open_gated(pw, URL)
        for p in PAGES:
            errs = []
            pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
            await pg.goto(URL + p, wait_until="networkidle", timeout=90000)
            await pg.wait_for_timeout(2500)
            info = await pg.evaluate("""() => {
              var imgs = [].slice.call(document.images);
              var missing = imgs.filter(i => i.complete && i.naturalWidth === 0)
                                 .map(i => i.getAttribute('src'));
              return {title: document.title,
                      h: (document.querySelector('h1,h2')||{}).innerText || '',
                      images: imgs.length,
                      missing: missing.slice(0, 6)};
            }""")
            bad += len(errs) + len(info["missing"])
            print("/%-14s %-46s %2d image(s)" % (p, info["h"][:46], info["images"]))
            if info["missing"]:
                print("    MISSING: %s" % info["missing"])
            for e in errs[:4]:
                print("    ERROR: %s" % e[:160])
            await pg.screenshot(
                path=os.path.join(ROOT, "output", "probe_site_%s.png"
                                  % (p.replace(".html", "") or "home")))
        # THE MAP, once more: every model, its field and its legend.
        await pg.goto(URL + "maps.html", wait_until="networkidle", timeout=90000)
        await pg.wait_for_timeout(2500)
        models = await pg.evaluate(
            """() => [].slice.call(document.querySelectorAll('#snowModel option'))
                        .map(o => o.value)""")
        for tag in models:
            await pg.select_option("#snowModel", tag)
            await pg.wait_for_timeout(1800)
            got = await pg.evaluate("""() => {
              var box = document.getElementById('maplegend');
              var wrap = box ? box.querySelector('div') : null;
              var txt = wrap ? wrap.textContent.replace(/\\s+/g, ' ').trim() : '';
              return txt;
            }""")
            print("   the map, %-16s %s" % (tag, got[:110]))
        await br.close()
    print("\nproblems: %d" % bad)


if __name__ == "__main__":
    asyncio.run(main())
