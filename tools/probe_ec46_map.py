"""Drive the EC46 on the interactive map and report what the reader gets.

    python3 tools/probe_ec46_map.py [url]

The EC46 is a 46-day run, so the map reads it in 5-day and 7-day
windows.  This picks it, walks the windows, reads the legend and the
controls, and takes a picture of each - an EC46 that is drawn on the
wrong grid, with the wrong window or with an empty anomaly looks fine
in the manifest and wrong on the page.
"""
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from probe_gate import open_gated                        # noqa: E402

URL = sys.argv[1] if len(sys.argv) > 1 else \
    "https://massachusettswx-weather.github.io/seasonal-graphics-dev/maps.html"
OUT = os.path.join(ROOT, "output")


async def main():
    from playwright.async_api import async_playwright
    os.makedirs(OUT, exist_ok=True)
    errs = []
    async with async_playwright() as pw:
        br, pg = await open_gated(pw, URL)
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
        await pg.wait_for_timeout(2500)

        await pg.select_option("#snowModel", "ec46")
        await pg.wait_for_timeout(3000)

        ctl = await pg.evaluate("""() => {
          var wins = [].slice.call(document.querySelectorAll('#snowwindow button'))
                        .map(b => [b.dataset.window, b.textContent.trim(),
                                   b.style.display !== 'none']);
          var tl = [].slice.call(document.querySelectorAll('#maptimeline button, #maptimeline .tl'))
                      .map(b => b.textContent.trim()).slice(0, 14);
          var b = document.querySelector('#snowfield button[data-field="anom"]');
          return {windows: wins, timeline: tl,
                  anomButton: b ? b.textContent.trim() : null,
                  anomTitle: b ? b.getAttribute('title') : null};
        }""")
        print("the window buttons:")
        for w, t, shown in ctl["windows"]:
            print("   %s-day  %-10s %s" % (w, t, "shown" if shown else "hidden"))
        print("the timeline: %s" % ctl["timeline"])
        print("the anomaly button: %s" % ctl["anomButton"])

        # THE FIELDS, one window at a time.
        for length in ("5", "7"):
            await pg.click('#snowwindow button[data-window="%s"]' % length)
            await pg.wait_for_timeout(2500)
            for field in ("total", "anom"):
                await pg.click('#snowfield button[data-field="%s"]' % field)
                await pg.wait_for_timeout(2500)
                got = await pg.evaluate("""() => {
                  var box = document.getElementById('maplegend');
                  var wrap = box ? box.querySelector('div') : null;
                  var cap = wrap ? wrap.querySelector('div:last-child') : null;
                  var ends = box ? [].slice.call(box.querySelectorAll('.ends span'))
                                    .map(s => s.textContent) : [];
                  var on = document.querySelector('#snowfield button.on');
                  return {cap: cap ? cap.textContent.trim() : null,
                          ends: ends,
                          field: on ? on.textContent.trim() : null,
                          note: (document.getElementById('mapnote')||{}).innerText};
                }""")
                path = os.path.join(OUT, "probe_ec46_w%s_%s.png" % (length, field))
                await pg.screenshot(path=path)
                print("\n%s-day %s" % (length, field))
                print("   the legend: %s" % (got["cap"] or "")[:200])
                print("   the scale : %s" % got["ends"])
                if got["note"]:
                    print("   the note  : %s" % got["note"][:160])

        print("\nconsole errors: %d" % len(errs))
        for e in errs[:8]:
            print("   %s" % e[:200])
        await br.close()


if __name__ == "__main__":
    asyncio.run(main())
