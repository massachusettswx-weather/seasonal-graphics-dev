"""Does the globe actually MOVE when the pointer drags it?

    python3 tools/probe_globe.py [url]

The state on `window.__maps` changing is not proof that the picture
changed: the state can move and the renderer can ignore it.  So this
probe takes a picture of the map before the drag, takes another after,
and compares them.  It also reads back the GL viewer's own state, which
is what the renderer actually draws with.
"""
import asyncio
import glob
import hashlib
import json
import os
import sys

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
        pg = await br.new_page(viewport={"width": 1400, "height": 900})
        await pg.goto(URL, wait_until="networkidle", timeout=90000)
        await pg.wait_for_timeout(3500)

        box = await pg.evaluate("""() => {
          var b = document.getElementById('mapbox').getBoundingClientRect();
          var s = document.getElementById('mapsvg').getBoundingClientRect();
          return {x: b.x, y: b.y, w: b.width, h: b.height,
                  svgx: s.x, svgy: s.y, svgw: s.width, svgh: s.height};
        }""")
        out["boxes"] = box

        async def shot(tag):
            p = os.path.join("/tmp", "globe_%s.png" % tag)
            await pg.screenshot(path=p, clip={"x": box["x"], "y": box["y"],
                                              "width": box["w"], "height": box["h"]})
            h = hashlib.md5(open(p, "rb").read()).hexdigest()
            return {"hash": h, "path": p}

        out["before_shot"] = await shot("before")
        out["gl_before"] = await pg.evaluate(
            "() => window.__maps && window.__maps.gl ? JSON.parse(JSON.stringify("
            "window.__maps.gl.p || {})) : null")
        out["state_before"] = await pg.evaluate(
            "() => JSON.parse(JSON.stringify({rot: window.__maps.rot,"
            " tilt: window.__maps.tilt, zoom: window.__maps.zoom}))")

        cx, cy = box["x"] + box["w"] / 2, box["y"] + box["h"] / 2
        await pg.mouse.move(cx, cy)
        await pg.mouse.down()
        for i in range(1, 15):
            await pg.mouse.move(cx + i * 16, cy + i * 2)
            await pg.wait_for_timeout(30)
        await pg.mouse.up()
        await pg.wait_for_timeout(900)
        out["after_shot"] = await shot("after")
        out["gl_after"] = await pg.evaluate(
            "() => window.__maps && window.__maps.gl ? JSON.parse(JSON.stringify("
            "window.__maps.gl.p || {})) : null")
        out["state_after"] = await pg.evaluate(
            "() => JSON.parse(JSON.stringify({rot: window.__maps.rot,"
            " tilt: window.__maps.tilt, zoom: window.__maps.zoom}))")
        out["changed"] = out["before_shot"]["hash"] != out["after_shot"]["hash"]

        # and the zoom: the label says 1200% - does the picture change?
        await pg.evaluate("""() => {
          var b = document.querySelector(".mapctl button[data-z='in']");
          for (var i = 0; i < 6; i++) { b.click(); }
        }""")
        await pg.wait_for_timeout(900)
        out["zoom_shot"] = await shot("zoom")
        out["zoom_changed"] = out["after_shot"]["hash"] != out["zoom_shot"]["hash"]
        out["zoom_label"] = await pg.evaluate(
            "() => { var z = document.querySelector('.mapctl .zlabel'); return z ? z.textContent : null; }")
        out["gl_zoom"] = await pg.evaluate(
            "() => window.__maps && window.__maps.gl ? JSON.parse(JSON.stringify("
            "window.__maps.gl.p || {})) : null")
        await br.close()
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
