"""Drive the maps page in a browser and report what the reader actually gets.

    python3 tools/probe_maps.py [url]

Three questions, one browser:

* the LEGEND: what does it say, and does the scale it draws match the
  scale the map is drawn on?
* the GLOBE: does a drag spin it, and does the tilt button tip it?
* the CONSOLE: does anything throw?

The page keeps its state on `window.__maps`, so the probe can read the
rotation and the tilt before and after the pointer has done its work -
which is the only way to tell a drag that was IGNORED from a drag that
moved the earth by a hair.
"""
import asyncio
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
URL = sys.argv[1] if len(sys.argv) > 1 else \
    "https://massachusettswx-weather.github.io/seasonal-graphics-dev/maps.html"


def chrome():
    for p in sorted(glob.glob("/root/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")):
        return p
    return None


async def main():
    from playwright.async_api import async_playwright
    out = {}
    async with async_playwright() as pw:
        br = await pw.chromium.launch(executable_path=chrome(),
                                      args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        pg = await br.new_page(viewport={"width": 1600, "height": 1000})
        errs = []
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
        await pg.goto(URL, wait_until="networkidle", timeout=90000)
        await pg.wait_for_timeout(3500)

        out["legend"] = await pg.evaluate("""() => {
          var box = document.getElementById('maplegend');
          var keys = [].slice.call(document.querySelectorAll('#maplegend .keys span'))
                       .map(function (s) { return s.textContent; });
          var ends = [].slice.call(document.querySelectorAll('#maplegend .ends span'))
                       .map(function (s) { return s.textContent; });
          var blocks = document.querySelectorAll('#maplegend .bar i').length;
          return {text: box ? box.innerText : null, keys: keys, ends: ends, blocks: blocks};
        }""")

        out["models"] = await pg.evaluate(
            "() => [].slice.call(document.querySelectorAll('#snowModel option'))"
            ".map(function (o) { return o.value + ' | ' + o.textContent; })")

        # THE GLOBE: a drag across the map, then the tilt button.
        out["before"] = await pg.evaluate("() => window.__maps ? "
                                          "JSON.parse(JSON.stringify("
                                          "{rot: window.__maps.rot, tilt: window.__maps.tilt,"
                                          " zoom: window.__maps.zoom, view: window.__maps.view,"
                                          " tiltMode: window.__maps.tiltMode})) : null")
        box = await pg.evaluate("""() => {
          var b = document.getElementById('mapbox').getBoundingClientRect();
          return {x: b.x, y: b.y, w: b.width, h: b.height};
        }""")
        cx, cy = box["x"] + box["w"] / 2, box["y"] + box["h"] / 2
        await pg.mouse.move(cx, cy)
        await pg.mouse.down()
        for i in range(1, 13):
            await pg.mouse.move(cx + i * 18, cy + i * 3)
            await pg.wait_for_timeout(30)
        await pg.mouse.up()
        await pg.wait_for_timeout(600)
        out["after_drag"] = await pg.evaluate("() => window.__maps ? "
                                              "JSON.parse(JSON.stringify("
                                              "{rot: window.__maps.rot,"
                                              " tilt: window.__maps.tilt,"
                                              " view: window.__maps.view})) : null")

        # the tilt button, then a vertical drag
        await pg.evaluate("""() => {
          var b = document.querySelector(".mapctl button[data-z='tilt']");
          if (b) { b.click(); }
        }""")
        await pg.wait_for_timeout(300)
        await pg.mouse.move(cx, cy)
        await pg.mouse.down()
        for i in range(1, 13):
            await pg.mouse.move(cx, cy + i * 12)
            await pg.wait_for_timeout(30)
        await pg.mouse.up()
        await pg.wait_for_timeout(600)
        out["after_tilt"] = await pg.evaluate("() => window.__maps ? "
                                              "JSON.parse(JSON.stringify("
                                              "{rot: window.__maps.rot,"
                                              " tilt: window.__maps.tilt,"
                                              " tiltMode: window.__maps.tiltMode})) : null")

        out["console_errors"] = errs[:10]
        out["tip"] = await pg.evaluate(
            "() => { var t = document.getElementById('maptip'); return t ? t.textContent : null; }")
        await br.close()
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
