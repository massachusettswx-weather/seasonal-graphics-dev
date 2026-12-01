"""Check that a card's anomaly says what it is measured against.

    python3 tools/probe_anomaly.py [url]

The map's legend used to claim that every model is measured against its
own hindcast climate.  That is a lie for the cards whose baseline is
ERA5's, and the reader has to be told which one they are looking at.

So the probe picks the models that matter, switches the map to the
anomaly, and reads what the button and the legend actually say - and
takes a picture of the anomaly, because an empty field is the other way
this can be wrong.
"""
import asyncio
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
URL = sys.argv[1] if len(sys.argv) > 1 else \
    "https://massachusettswx-weather.github.io/seasonal-graphics-dev/maps.html"
OUT = os.path.join(ROOT, "output")


def chrome():
    for p in sorted(glob.glob("/root/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")):
        return p
    return None


async def main():
    from playwright.async_api import async_playwright
    os.makedirs(OUT, exist_ok=True)
    errs = []
    async with async_playwright() as pw:
        br = await pw.chromium.launch(executable_path=chrome(),
                                      args=["--use-gl=swiftshader",
                                            "--enable-unsafe-swiftshader"])
        pg = await br.new_page(viewport={"width": 1600, "height": 1000})
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
        await pg.goto(URL, wait_until="networkidle", timeout=90000)
        await pg.wait_for_timeout(3500)

        models = await pg.evaluate(
            """() => [].slice.call(document.querySelectorAll('#snowModel option'))
                        .map(o => [o.value, o.textContent])""")
        print("the map's models:")
        for v, t in models:
            print("   %-20s %s" % (v, t))

        for tag in ("eccc-cansips", "cmcc-sps4", "ec46"):
            if not [v for v, _ in models if v == tag]:
                print("\n%s: not on the map" % tag)
                continue
            await pg.select_option("#snowModel", tag)
            await pg.wait_for_timeout(2500)
            await pg.click('#snowfield button[data-field="anom"]')
            await pg.wait_for_timeout(2500)
            got = await pg.evaluate("""() => {
              var b = document.querySelector('#snowfield button[data-field="anom"]');
              var box = document.getElementById('maplegend');
              var wrap = box ? box.querySelector('div') : null;
              var cap = wrap ? wrap.querySelector('div:last-child') : null;
              var ends = box ? [].slice.call(box.querySelectorAll('.ends span'))
                                    .map(s => s.textContent) : [];
              return {button: b ? b.textContent.trim() : null,
                      title: b ? b.getAttribute('title') : null,
                      cap: cap ? cap.textContent.trim() : null,
                      keys: ends};
            }""")
            print("\n%s" % tag)
            print("   the button says : %s" % got["button"])
            print("   the legend says  : %s" % got["cap"])
            print("   the scale        : %s" % got["keys"])
            path = os.path.join(OUT, "probe_anomaly_%s.png" % tag)
            await pg.screenshot(path=path)
            print("   picture          : %s" % path)

        print("\nconsole errors: %d" % len(errs))
        for e in errs[:8]:
            print("   %s" % e[:200])
        await br.close()


if __name__ == "__main__":
    asyncio.run(main())
