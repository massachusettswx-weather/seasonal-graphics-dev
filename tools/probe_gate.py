"""Open the gated development site in a browser.

    python3 tools/probe_gate.py [url]

The development copy is behind a password gate: the pages carry the
SHA-256 of the password and the browser is sent to login.html until the
hash is in localStorage.  So a probe that wants to read a page has to
put it there first - otherwise it reads the login page and says the
site is broken when it is not.

The password is read from data/.dev_gate_password (gitignored, mode
600) and is never printed.
"""
import asyncio
import glob
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PW_FILE = os.path.join(ROOT, "data", ".dev_gate_password")


def chrome():
    for p in sorted(glob.glob("/root/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")):
        return p
    return None


def gate_hash():
    if not os.path.exists(PW_FILE):
        return None
    pw = open(PW_FILE).read().strip()
    return hashlib.sha256(pw.encode()).hexdigest()


async def open_gated(pw, url, viewport=None):
    """-> a page that is past the gate."""
    from playwright.async_api import async_playwright
    br = await pw.chromium.launch(executable_path=chrome(),
                                  args=["--use-gl=swiftshader",
                                        "--enable-unsafe-swiftshader"])
    pg = await br.new_page(viewport=viewport or {"width": 1600, "height": 1000})
    h = gate_hash()
    if h:
        await pg.add_init_script(
            "try { localStorage.setItem('devgate', %s); } catch (e) {}" % repr(h))
    await pg.goto(url, wait_until="networkidle", timeout=90000)
    await pg.wait_for_timeout(2000)
    return br, pg


async def main():
    url = sys.argv[1] if len(sys.argv) > 1 else \
        "https://massachusettswx-weather.github.io/seasonal-graphics-dev/"
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        br, pg = await open_gated(pw, url)
        title = await pg.title()
        print("title: %s" % title)
        print("url  : %s" % pg.url)
        body = await pg.evaluate("() => document.body.innerText.slice(0, 300)")
        print("the page says:\n%s" % body)
        await br.close()


if __name__ == "__main__":
    asyncio.run(main())
