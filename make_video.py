"""Демо-відео (комп'ютер і телефон): python make_video.py phone.png (застосунок має працювати).

Кадри знімає локальний Chrome, він же кодує MP4. Другий аргумент (необов'язковий) — JSON
{"html": ..., "text": ...} з відповіддю Gemini із застосунку: ключ скрипту не потрібен.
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

from PIL import Image
from websockets.sync.client import connect

import core
import pdf_report
from make_gifs import CHROME, Page

ROOT = Path(__file__).parent
APP = "http://localhost:8518/"
PORT = 9334
OUT = ROOT / "adprofit-demo.mp4"
DESK = (1067, 540, 1.2)  # дає кадр 1280x648, нижче смуга підпису
PHONE = (390, 795, 2)

PLAYER = r"""
const W = 1280, H = 720;
const canvas = document.createElement('canvas'); canvas.width = W; canvas.height = H;
document.body.append(canvas);
const g = canvas.getContext('2d');
const images = {};
async function add(name, url) { const i = new Image(); i.src = url; await i.decode(); images[name] = i; }
const ease = k => k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
function lines(text, x, y, size, color, align = 'center') {
  g.font = `700 ${size}px "Segoe UI", sans-serif`; g.fillStyle = color; g.textAlign = align; g.textBaseline = 'middle';
  const rows = text.toUpperCase().split('\n');
  rows.forEach((row, i) => g.fillText(row, x, y + (i - (rows.length - 1) / 2) * size * 1.5));
}
function cursor(x, y) {
  g.beginPath();
  [[0,0],[0,26],[7,20],[12,30],[17,28],[12,18],[21,18]].forEach(([a,b], i) => g[i ? 'lineTo' : 'moveTo'](x+a, y+b));
  g.closePath(); g.fillStyle = '#111827'; g.fill(); g.strokeStyle = '#fff'; g.lineWidth = 2; g.stroke();
}
function draw(s, k) {
  g.fillStyle = '#fff'; g.fillRect(0, 0, W, H);
  const y = s.from + (s.to - s.from) * ease(k);
  if (s.kind === 'card') {
    if (images.logo) g.drawImage(images.logo, W / 2 - 75, 90, 150, 150);
    lines(s.title, W / 2, 330, 54, '#2457d6');
    lines(s.text, W / 2, 500, 26, '#1c2330');
  } else if (s.kind === 'desk') {
    g.drawImage(images[s.image], 0, y, W, 648, 0, 0, W, 648);
    g.fillStyle = '#2457d6'; g.fillRect(0, 648, W, 72);
    lines(s.text, W / 2, 685, 24, '#fff');
    if (s.cursor) { const c = ease(Math.min(1, k * 1.4));
      cursor(900 + (s.cursor[0] - 900) * c, 560 + (s.cursor[1] - 560) * c); }
  } else if (s.kind === 'pdf') {
    g.fillStyle = '#eef3fd'; g.fillRect(0, 0, W, 648);
    const p = images[s.image], w = 700, h = w * p.height / p.width;
    g.drawImage(p, (W - w) / 2, 30 - y, w, h);
    g.fillStyle = '#2457d6'; g.fillRect(0, 648, W, 72);
    lines(s.text, W / 2, 685, 24, '#fff');
  } else {
    g.fillStyle = '#eef3fd'; g.fillRect(0, 0, W, H);
    const phone = images.phone, f = 700 / phone.height, left = 250, top = 10;
    const sx = left + 121 * f, sy = top + 79 * f, sw = 698 * f, sh = 1512 * f, bar = sh * 50 / 845;
    g.drawImage(phone, left, top, phone.width * f, 700);
    g.save(); g.beginPath(); g.roundRect(sx, sy, sw, sh, 100 * f); g.clip();
    g.fillStyle = '#fff'; g.fillRect(sx, sy, sw, sh);
    const img = images[s.image];
    g.drawImage(img, 0, y, 780, 1590, sx, sy + bar, sw, sh - bar);
    g.restore();
    g.drawImage(phone, 355, 92, 230, 72, left + 355 * f, top + 92 * f, 230 * f, 72 * f);
    lines(s.text, 900, 360, 32, '#1c2330');
  }
}
async function record(scenes) {
  const stream = canvas.captureStream(30);
  const type = 'video/mp4;codecs=avc1.640028';
  if (!MediaRecorder.isTypeSupported(type)) throw new Error('mp4 is not supported');
  const recorder = new MediaRecorder(stream, {mimeType: type, videoBitsPerSecond: 6e6});
  const chunks = []; recorder.ondataavailable = e => chunks.push(e.data);
  const done = new Promise(r => recorder.onstop = r);
  draw(scenes[0], 0); recorder.start();
  const start = performance.now();
  await new Promise(resolve => {
    const tick = () => {
      let t = (performance.now() - start) / 1000;
      for (const s of scenes) {
        if (t < s.seconds) {
          const hold = s.hold ?? .9, span = s.seconds - 2 * hold;
          const quick = s.seconds === 5;  // спершу доїхати, потім читати
          draw(s, Math.max(0, Math.min(1, quick ? (t - .2) / 1.6 : (t - hold) / span)));
          return setTimeout(tick, 1000 / 30);
        }
        t -= s.seconds;
      }
      resolve();
    };
    tick();
  });
  recorder.stop(); await done;
  const reader = new FileReader();
  return await new Promise(r => { reader.onload = () => r(reader.result.split(',')[1]);
    reader.readAsDataURL(new Blob(chunks)); });
}
"""


def data_url(image: Image.Image) -> str:
    out = io.BytesIO()
    image.save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def viewport(page, size, height=None):
    page.call("Emulation.setDeviceMetricsOverride", width=size[0], height=int(height or size[1]),
              deviceScaleFactor=size[2], mobile=size[0] < 600)
    time.sleep(1.5)


def full(page, size):
    """Знімок усієї сторінки та позиції заголовків у пікселях знімка."""
    viewport(page, size)
    height = page.js("Math.max(...[...document.querySelectorAll('*')].map(e => "
                     "/(auto|scroll)/.test(getComputedStyle(e).overflowY) ? e.scrollHeight : 0), innerHeight)")
    viewport(page, size, max(height, size[1]))
    time.sleep(2)
    marks = page.js("Object.fromEntries([...document.querySelectorAll('h3')].filter(e => e.offsetParent)"
                    ".map(e => [e.innerText.trim(), e.getBoundingClientRect().top]))")
    image = page.shot()
    viewport(page, size)

    def at(prefix):
        top = next((v for k, v in marks.items() if k.startswith(prefix)), None)
        if top is None:
            raise RuntimeError(f"heading not found: {prefix}")
        return max(0, min(image.height - size[1] * size[2], (top - 16) * size[2]))

    return image, at


def upload(page, index, name, heading):
    node = page.call("Runtime.evaluate",
                     expression=f"document.querySelectorAll('input[type=file]')[{index}]")["result"]
    page.call("DOM.setFileInputFiles", files=[str(ROOT / "demo" / name)], objectId=node["objectId"])
    page.wait(f"[...document.querySelectorAll('h3')].some(e => e.innerText.startsWith('{heading}'))", 60)
    time.sleep(4)


def open_app(page, size):
    viewport(page, size)
    page.call("Page.navigate", url=APP)
    page.wait("!!document.querySelector('[role=tab]')")
    page.js("document.head.insertAdjacentHTML('beforeend', "
            "'<style>#shards, header[data-testid=stHeader] {display:none !important}</style>')")
    time.sleep(2)


def show_advice(page, advice):
    """Ставить на місце підказки про ключ справжню відповідь Gemini, збережену з застосунку."""
    page.js("(() => { const h = [...document.querySelectorAll('h3')].find(e => e.innerText.startsWith('Поради'));"
            "const box = h.closest('[data-testid=stElementContainer]').nextElementSibling;"
            f"box.innerHTML = {json.dumps(advice['html'])};"
            "box.style.cssText = 'border:1px solid #93c5fd;border-radius:12px;padding:16px 20px;background:#fff'; })()")


def pdf_pages(advice_text: str) -> Image.Image:
    """Сторінки PDF-звіту прикладу, складені стовпчиком."""
    raw = core.read_report((ROOT / "demo" / "meta_ads_report.csv").read_bytes())
    mapping = core.guess_mapping(raw.columns)
    result = core.analyze(core.prepare(raw, mapping), "USD")
    total = core.totals(result)
    colors = {core.STOP: "#c93636", core.OPTIMIZE: "#a86a00", core.SCALE: "#157a4c", core.WAIT: "#6b7385"}
    groups = [(core.verdict_name(v), c, [(f"{r['campaign']} / {r['ad']}", r["why"])
               for r in result[result["verdict"] == v].to_dict("records")])
              for v, c in colors.items() if (result["verdict"] == v).any()]
    kept = []
    original = pdf_report.Pages.save

    def keep(doc):
        kept.extend(doc.pages)
        return original(doc)

    pdf_report.Pages.save = keep
    pdf_report.build("Meta Ads", [("Витрати", f"{total['spend']:,.0f}"), ("Конверсії", f"{total['leads']:,.0f}"),
                                  ("Ціна конверсії", f"{total['cpl']:,.2f}"), ("CTR", f"{total['ctr']:.2f}%")], groups, advice=advice_text)
    pdf_report.Pages.save = original
    sheet = Image.new("RGB", (kept[0].width, len(kept) * (kept[0].height + 30)), "#eef3fd")
    for i, one in enumerate(kept):
        sheet.paste(one, (0, i * (one.height + 30)))
    return sheet


def capture(page, advice):
    images, scenes = {}, []

    def scene(kind, seconds, text, image=None, start=0, end=None, **extra):
        scenes.append(dict(kind=kind, seconds=seconds, text=text, image=image, to=start if end is None else end,
                           **{"from": start}, **extra))

    scene("card", 5, "pet-проєкт лише для демонстрації, не бізнес\nдані в прикладах вигадані\n"
          "ключ gemini вставляється вручну", title="AdProfit")

    open_app(page, DESK)
    page.wait("(() => { const o = document.querySelector('.typed .out'), s = document.querySelector('.typed .src');"
              " return o && o.textContent.trim() === s.textContent.trim(); })()")
    images["home"], _ = full(page, DESK)
    scene("desk", 8, "аналіз рекламного звіту простою мовою", "home", 0, images["home"].height - 648)

    page.click_text("[role=tab]", "Аналіз кампанії")
    images["empty"] = page.shot()
    spot = page.js("(() => { const r = document.querySelector('[data-testid=stFileUploader] button')"
                   ".getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()")
    scene("desk", 4, "завантажуємо звіт із meta, google, tiktok або dv360", "empty",
          cursor=[spot[0] * DESK[2], spot[1] * DESK[2]])
    upload(page, 0, "meta_ads_report.csv", "Куди йдуть гроші")
    upload(page, 1, "meta_ads_report_previous.csv", "Порівняння")
    if advice:
        show_advice(page, advice)

    image, at = full(page, DESK)
    images["report"] = image
    stops = [("Головні цифри", "головні цифри одразу"), ("Звіт як у кабінеті", "звіт як у рекламному кабінеті"),
             ("Порівняння", "порівняння з попереднім періодом")]
    if advice:
        stops.append(("Поради", "поради від gemini простою мовою"))
    stops += [("Що робити", "що вимкнути, а що масштабувати"), ("Куди йдуть гроші", "куди йдуть гроші"),
              ("Звіт для клієнта", "pdf-звіт для клієнта одним кліком")]
    stops.sort(key=lambda s: at(s[0]))
    previous = at(stops[0][0])
    for heading, text in stops:
        scene("desk", 5, text, "report", previous, at(heading))
        previous = at(heading)
    images["pdf"] = pdf_pages(advice["text"] if advice else "")
    scene("pdf", 6, "так виглядає pdf-звіт", "pdf", 0, 560)

    open_app(page, PHONE)
    images["mhome"], _ = full(page, PHONE)
    scene("phone", 7, "працює\nі на телефоні", "mhome", 0, min(1500, images["mhome"].height - 1590))
    page.click_text("[role=tab]", "Аналіз кампанії")
    upload(page, 0, "meta_ads_report.csv", "Куди йдуть гроші")
    image, at = full(page, PHONE)
    images["mreport"] = image
    previous = at("Головні цифри")
    for heading, text in (("Головні цифри", "цифри\nпід рукою"), ("Звіт як у кабінеті", "таблиця\nгортається"),
                          ("Що робити", "зрозуміло,\nщо робити"), ("Куди йдуть гроші", "і куди\nйдуть гроші")):
        scene("phone", 5, text, "mreport", previous, at(heading))
        previous = at(heading)
    scene("card", 4, "python · streamlit · pandas · gemini\nзроблено з claude code", title="AdProfit")
    return images, scenes


def main():
    mockup = Image.open(sys.argv[1]).convert("RGBA")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        browser = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT}",
                                    f"--user-data-dir={profile}", "--hide-scrollbars", "--no-first-run",
                                    "--autoplay-policy=no-user-gesture-required", "about:blank"])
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
                images, scenes = capture(page, json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")) if len(sys.argv) > 2 else None)
                images["phone"] = mockup
                logo = ROOT / "assets" / "logo.png"
                images["logo"] = Image.open(logo).convert("RGB")

                page.call("Page.navigate", url="about:blank")
                viewport(page, (1280, 720, 1))
                page.js(PLAYER)
                for name, image in images.items():
                    page.call("Runtime.evaluate", expression=f"add({name!r}, {data_url(image)!r})", awaitPromise=True)
                total = sum(s["seconds"] for s in scenes)
                print(f"recording {total} s")
                ws.send(json.dumps({"id": 999999, "method": "Runtime.evaluate", "params": {
                    "expression": f"record({json.dumps(scenes, ensure_ascii=False)})",
                    "awaitPromise": True, "returnByValue": True}}))
                while True:
                    message = json.loads(ws.recv(timeout=total + 60))
                    if message.get("id") == 999999:
                        break
                video = message["result"]["result"].get("value")
                if not video:
                    raise RuntimeError(message["result"])
                OUT.write_bytes(base64.b64decode(video))
                print(OUT, f"{OUT.stat().st_size // 1024} KB")
        finally:
            browser.terminate()
            browser.wait(timeout=15)


if __name__ == "__main__":
    main()
