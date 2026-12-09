"""Знімає анімації для головної з живого застосунку: python make_gifs.py (застосунок має працювати).

Керує локальним Chrome через DevTools Protocol; потрібні пакети websockets і pillow.
"""
import base64
import io
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw
from websockets.sync.client import connect

ROOT = Path(__file__).parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
APP = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8518/"
PORT = 9333
SIZE = (1000, 680)
TEXT = {"uk": ("UA", "Аналіз кампанії", "Головні цифри", "Звіт як у кабінеті", "Що робити з оголошеннями",
               "Куди йдуть гроші"),
        "en": ("EN", "Campaign analysis", "Key numbers", "The report as exported", "What to do with the ads",
               "Where the money goes")}


class Page:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    def call(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            message = json.loads(self.ws.recv(timeout=40))
            if message.get("id") == self.n:
                if "error" in message:
                    raise RuntimeError(message["error"])
                return message["result"]

    def js(self, expression):
        return self.call("Runtime.evaluate", expression=expression, returnByValue=True)["result"].get("value")

    def wait(self, expression, seconds=30):
        for _ in range(seconds * 4):
            if self.js(expression):
                return
            time.sleep(.25)
        raise TimeoutError(expression)

    def shot(self):
        data = self.call("Page.captureScreenshot", format="png")["data"]
        return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")

    def click_text(self, selector, text):
        self.js(f"[...document.querySelectorAll('{selector}')].find(e => e.innerText.trim() === '{text}').click()")
        time.sleep(1.5)

    def top_of(self, heading):
        """Позиція прокрутки, за якої заголовок опиняється вгорі."""
        return self.js(f"""(() => {{
          const box = window.__box, h = [...document.querySelectorAll('h3')]
            .find(e => e.innerText.startsWith('{heading}') && e.offsetParent);
          return h.getBoundingClientRect().top + box.scrollTop - 16; }})()""")

    def scroll(self, y):
        self.js(f"window.__box.scrollTop = {y}")
        time.sleep(.5)


def cursor(frame, x, y):
    out = frame.copy()
    shape = [(0, 0), (0, 26), (7, 20), (12, 30), (17, 28), (12, 18), (21, 18)]
    ImageDraw.Draw(out).polygon([(x + a, y + b) for a, b in shape], fill="#111827", outline="#ffffff")
    return out


def save(name, frames):
    small = [(f.resize((680, int(f.height * 680 / f.width)), Image.LANCZOS), ms) for f, ms in frames]
    path = ROOT / "static" / name
    small[0][0].save(path, save_all=True, append_images=[f for f, _ in small[1:]],
                     duration=[ms for _, ms in small], loop=0, quality=72, method=4)
    print(path.name, f"{path.stat().st_size // 1024} KB")


def pan(page, start, end, steps=9):
    frames = []
    for i in range(steps + 1):
        page.scroll(start + (end - start) * i / steps)
        frames.append((page.shot(), 160))
    return frames


def record(page, lang):
    button, tab, numbers, report, actions, money = TEXT[lang]
    page.call("Page.navigate", url=APP)
    page.wait("!!document.querySelector('[role=tab]')")
    time.sleep(2)
    page.js("document.head.insertAdjacentHTML('beforeend', "
            "'<style>#shards, header[data-testid=stHeader] {display:none !important}</style>')")
    page.click_text("button", button)
    page.click_text("[role=tab]", tab)

    empty = page.shot()
    spot = page.js("(() => { const r = document.querySelector('[data-testid=stFileUploader] button')"
                   ".getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()")
    path = [(cursor(empty, 700 + (spot[0] - 700) * i / 7, 560 + (spot[1] - 560) * i / 7), 110) for i in range(8)]
    node = page.call("Runtime.evaluate", expression="document.querySelector('input[type=file]')")["result"]
    page.call("DOM.setFileInputFiles", files=[str(ROOT / "demo" / "meta_ads_report.csv")],
              objectId=node["objectId"])
    page.wait(f"[...document.querySelectorAll('h3')].some(e => e.innerText.startsWith('{money}'))")
    time.sleep(3)
    page.js("""(() => { let e = document.querySelector('[data-testid=stFileUploader]');
      while (e && !(e.scrollHeight > e.clientHeight + 5 && /(auto|scroll)/.test(getComputedStyle(e).overflowY)))
        e = e.parentElement;
      window.__box = e || document.scrollingElement; })()""")
    page.scroll(0)
    loaded = page.shot()
    save(f"step1_{lang}.webp", path + [(path[-1][0], 500), (loaded, 2200)])

    first, second = page.top_of(numbers), page.top_of(report)
    frames = pan(page, first, second)
    frames[0], frames[-1] = (frames[0][0], 1800), (frames[-1][0], 2200)
    save(f"step2_{lang}.webp", frames)

    first, second = page.top_of(actions), page.top_of(money)
    frames = pan(page, first, second)
    frames[0], frames[-1] = (frames[0][0], 1800), (frames[-1][0], 2200)
    save(f"step3_{lang}.webp", frames)


def main():
    (ROOT / "static").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        browser = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT}",
                                    f"--user-data-dir={profile}", f"--window-size={SIZE[0]},{SIZE[1]}",
                                    "--hide-scrollbars", "--no-first-run", "about:blank"])
        try:
            for _ in range(60):
                try:
                    tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                    url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
                    break
                except (OSError, StopIteration):
                    time.sleep(.5)
            with connect(url, max_size=None) as ws:
                page = Page(ws)
                page.call("Emulation.setDeviceMetricsOverride", width=SIZE[0], height=SIZE[1],
                          deviceScaleFactor=1, mobile=False)
                for lang in ("uk", "en"):
                    record(page, lang)
        finally:
            browser.terminate()
            browser.wait(timeout=15)


if __name__ == "__main__":
    main()
