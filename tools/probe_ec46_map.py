"""Drive the EC46 on the maps page in a browser and report what a reader gets.

    python3 tools/probe_ec46_map.py [url]

The EC46 is the one model that is not a seasonal system: a 46-day run,
read in 5-day and 7-day windows, with its anomaly measured against
ERA5's own climate.  So the probe checks the things that are different
about it:

* the WINDOW BUTTONS: the Month and 3-month buttons go away, and the
  5-day and 7-day ones come in their place
* the TIMELINE: one button per window of the chosen length, and the
  run's total
* the LEGEND: what the anomaly is measured against, and the range the
  field on the map actually reaches
* THE MAP: does the field paint at all
* the CONSOLE: does anything throw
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
                                      args=["--use-gl=swiftshader",
                                            "--enable-unsafe-swiftshader"])
        pg = await br.new_page(viewport={"width": 1600, "height": 1000})
        errs = []
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
        await pg.goto(URL, wait_until="networkidle", timeout=90000)
        await pg.wait_for_timeout(3000)

        out["models"] = await pg.evaluate(
            "() => [].slice.call(document.querySelectorAll('#snowModel option'))"
            ".map(function (o) { return o.value; })")

        # pick the EC46
        await pg.evaluate("""() => {
          var s = document.getElementById('snowModel');
          for (var i = 0; i < s.options.length; i++) {
            if (s.options[i].value === 'ec46') { s.selectedIndex = i; break; }
          }
          s.dispatchEvent(new Event('change'));
        }""")
        await pg.wait_for_timeout(4000)

        out["windows"] = await pg.evaluate("""() => {
          return [].slice.call(document.querySelectorAll('#snowwindow button'))
            .map(function (b) {
              return {label: b.textContent, w: b.dataset.window,
                      shown: b.style.display !== 'none', on: b.classList.contains('on')};
            });
        }""")
        out["fields"] = await pg.evaluate("""() => {
          return [].slice.call(document.querySelectorAll('#snowfield button'))
            .map(function (b) { return {label: b.textContent, on: b.classList.contains('on')}; });
        }""")
        out["timeline"] = await pg.evaluate(
            "() => [].slice.call(document.querySelectorAll('#maptimeline .tlbtn'))"
            ".map(function (b) { return b.textContent; })")
        out["legend_total"] = await pg.evaluate(
            "() => document.getElementById('maplegend') ? "
            "document.getElementById('maplegend').innerText : null")

        # the first window of the timeline, and then the 7-day windows
        btns = await pg.query_selector_all("#maptimeline .tlbtn")
        if len(btns) > 1:
            await btns[1].click()
            await pg.wait_for_timeout(2500)
            out["legend_window"] = await pg.evaluate(
                "() => document.getElementById('maplegend') ? "
                "document.getElementById('maplegend').innerText : null")
        await pg.evaluate("""() => {
          var b = document.querySelector('#snowwindow button[data-window="7"]');
          if (b) { b.click(); }
        }""")
        await pg.wait_for_timeout(3000)
        out["timeline_7day"] = await pg.evaluate(
            "() => [].slice.call(document.querySelectorAll('#maptimeline .tlbtn'))"
            ".map(function (b) { return b.textContent; })")
        out["state_7day"] = await pg.evaluate("""() => {
          var s = window.__maps;
          return {win: s.win, month: s.month, tag: s.tag,
                  hasRaster: !!s.raster,
                  rasterSize: s.raster ? (s.raster.w + 'x' + s.raster.h) : null,
                  window: s.manifest ? (s.manifest.kind || 'months') : null};
        }""")
        # the anomaly, and what the legend says it is measured against
        await pg.evaluate("""() => {
          var b = document.querySelector('#snowfield button[data-field="anom"]');
          if (b) { b.click(); }
        }""")
        await pg.wait_for_timeout(2500)
        out["legend_anom"] = await pg.evaluate(
            "() => document.getElementById('maplegend') ? "
            "document.getElementById('maplegend').innerText : null")
        # does the map actually have paint on it?
        out["canvas"] = await pg.evaluate("""() => {
          var c = document.getElementById('mapcanvas');
          if (!c) { return null; }
          var g = c.getContext('2d');
          var d = g.getImageData(0, 0, c.width, c.height).data;
          var seen = {};
          var n = 0;
          for (var i = 0; i < d.length; i += 4 * 97) {
            var k = d[i] + ',' + d[i+1] + ',' + d[i+2];
            seen[k] = 1; n++;
          }
          return {colours: Object.keys(seen).length, sampled: n,
                  width: c.width, height: c.height};
        }""")
        out["console"] = errs
        await br.close()
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
