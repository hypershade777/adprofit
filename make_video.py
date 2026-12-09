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
MUSIC = ROOT.parent / "ad-copy-lab" / "adcraft-music.wav"  # власна синтезована музика з минулого демо
DESK = (1067, 600, 1.35)  # вікно комп'ютера: 1440x810
PHONE = (390, 795, 2)

PLAYER = r"""
const W = 1920, H = 1080, FPS = 60;
const canvas = document.createElement('canvas'); canvas.width = W; canvas.height = H;
document.body.append(canvas);
const g = canvas.getContext('2d', {alpha: false});
const images = {};
async function add(name, url) { const i = new Image(); i.src = url; await i.decode(); images[name] = await createImageBitmap(i); }
const ease = k => k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
const mix = (pair, k) => pair[0] + (pair[1] - pair[0]) * ease(k);
function lines(text, x, y, size, color) {
  g.font = `700 ${size}px "Segoe UI", sans-serif`; g.fillStyle = color; g.textAlign = 'center'; g.textBaseline = 'middle';
  const rows = text.toUpperCase().split('\n');
  rows.forEach((row, i) => g.fillText(row, x, y + (i - (rows.length - 1) / 2) * size * 1.5));
}
function draw(s, k) {
  if (s.kind === 'card') {
    g.fillStyle = '#fff'; g.fillRect(0, 0, W, H);
    g.drawImage(images.logo, W / 2 - 110, 140, 220, 220);
    lines(s.title, W / 2, 480, 80, '#2457d6');
    lines(s.text, W / 2, 740, 38, '#1c2330');
    return;
  }
  g.fillStyle = '#e8f0fd'; g.fillRect(0, 0, W, H);
  // комп'ютер ліворуч
  const x = 40, y = 70, w = 1440, h = 810;
  g.fillStyle = '#fff'; g.fillRect(x, y, w, h);
  const desk = images[s.desk];
  if (s.page) { const pw = 900; g.drawImage(desk, x + (w - pw) / 2, y + 20 - mix(s.dy, k), pw, pw * desk.height / desk.width);
    g.fillStyle = '#e8f0fd'; g.fillRect(x, 0, w, y); g.fillRect(x, y + h, w, H - y - h); }
  else g.drawImage(desk, 0, mix(s.dy, k), w, h, x, y, w, h);
  g.strokeStyle = '#93c5fd'; g.lineWidth = 3; g.strokeRect(x, y, w, h);
  g.fillStyle = '#2457d6'; g.beginPath(); g.roundRect(x, 920, w, 100, 18); g.fill();
  lines(s.text, x + w / 2, 972, 38, '#fff');
  // телефон праворуч
  const phone = images.phone, f = 980 / phone.height, left = 1430, top = 50;
  const sx = left + 121 * f, sy = top + 79 * f, sw = 698 * f, sh = 1512 * f, bar = sh * 50 / 845;
  g.drawImage(phone, 90, 40, 770, 1585, left + 90 * f, top + 40 * f, 770 * f, 1585 * f);
  g.save(); g.beginPath(); g.roundRect(sx, sy, sw, sh, 100 * f); g.clip();
  g.fillStyle = '#fff'; g.fillRect(sx, sy, sw, sh);
  g.drawImage(images[s.mob], 0, mix(s.my, k), 780, 1590, sx, sy + bar, sw, sh - bar);
  g.restore();
  g.drawImage(phone, 355, 92, 230, 72, left + 355 * f, top + 92 * f, 230 * f, 72 * f);
}
async function record(scenes, music) {
  const total = scenes.reduce((n, s) => n + s.seconds, 0);
  const audio = new AudioContext(); await audio.resume();
  const track = audio.createBufferSource();
  track.buffer = await audio.decodeAudioData(await (await fetch(music)).arrayBuffer()); track.loop = true;
  const gain = audio.createGain(), out = audio.createMediaStreamDestination();
  track.connect(gain).connect(out);
  gain.gain.setValueAtTime(.8, audio.currentTime + total - 4); gain.gain.linearRampToValueAtTime(0, audio.currentTime + total);
  const stream = canvas.captureStream(FPS);
  stream.addTrack(out.stream.getAudioTracks()[0]);
  const type = 'video/mp4;codecs=avc1.64002A,opus';
  if (!MediaRecorder.isTypeSupported(type)) throw new Error('mp4 with sound is not supported');
  const recorder = new MediaRecorder(stream, {mimeType: type, videoBitsPerSecond: 8e6, audioBitsPerSecond: 160000});
  const chunks = []; recorder.ondataavailable = e => chunks.push(e.data);
  const done = new Promise(r => recorder.onstop = r);
  draw(scenes[0], 0); recorder.start(); track.start();
  const start = performance.now(); let frames = 0;
  await new Promise(resolve => {
    const tick = () => {
      let t = (performance.now() - start) / 1000;
      for (const s of scenes) {
        if (t < s.seconds) {
          draw(s, Math.max(0, Math.min(1, s.slow ? (t - .8) / (s.seconds - 1.6) : (t - .2) / 1.6)));
          frames++;
          return setTimeout(tick, 1000 / FPS - 2);
        }
        t -= s.seconds;
      }
      resolve();
    };
    tick();
  });
  recorder.stop(); await done;
  const reader = new FileReader();
  const video = await new Promise(r => { reader.onload = () => r(reader.result.split(',')[1]);
    reader.readAsDataURL(new Blob(chunks)); });
  return {video, fps: frames / total};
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


def load_report(page, size, advice):
    page.click_text("[role=tab]", "Аналіз кампанії")
    upload(page, 0, "meta_ads_report.csv", "Куди йдуть гроші")
    upload(page, 1, "meta_ads_report_previous.csv", "Порівняння")
    if advice:
        show_advice(page, advice)
    return full(page, size)


def capture(page, advice):
    images, scenes = {}, []

    def scene(seconds, text, desk, mob, dy, my, **extra):
        scenes.append(dict(kind="both", seconds=seconds, text=text, desk=desk, mob=mob, dy=dy, my=my, **extra))

    def home(size):
        open_app(page, size)
        page.wait("(() => { const o = document.querySelector('.typed .out'), s = document.querySelector('.typed .src');"
                  " return o && o.textContent.trim() === s.textContent.trim(); })()")
        return full(page, size)[0]

    scenes.append(dict(kind="card", seconds=5, title="AdProfit", text="pet-проєкт лише для демонстрації, не бізнес\n"
                       "дані в прикладах вигадані\nключ gemini вставляється вручну"))
    images["home"] = home(DESK)
    images["mhome"] = home(PHONE)
    scene(8, "аналіз рекламного звіту: комп'ютер і телефон", "home", "mhome",
          [0, images["home"].height - 810], [0, max(0, min(1600, images["mhome"].height - 1590))], slow=True)

    open_app(page, DESK)
    images["report"], at = load_report(page, DESK, advice)
    open_app(page, PHONE)
    images["mreport"], mat = load_report(page, PHONE, advice)
    stops = [("Головні цифри", "головні цифри одразу"), ("Звіт як у кабінеті", "звіт як у рекламному кабінеті"),
             ("Порівняння", "порівняння з попереднім періодом")]
    if advice:
        stops.append(("Поради", "поради від gemini простою мовою"))
    stops += [("Що робити", "що вимкнути, а що масштабувати"), ("Куди йдуть гроші", "куди йдуть гроші"),
              ("Звіт для клієнта", "pdf-звіт для клієнта одним кліком")]
    stops.sort(key=lambda s: at(s[0]))
    before, mbefore = at(stops[0][0]), mat(stops[0][0])
    for heading, text in stops:
        scene(6, text, "report", "mreport", [before, at(heading)], [mbefore, mat(heading)])
        before, mbefore = at(heading), mat(heading)
    images["pdf"] = pdf_pages(advice["text"] if advice else "")
    scene(7, "так виглядає pdf-звіт", "pdf", "mreport", [0, 600], [mbefore, mbefore], slow=True, page=True)
    scenes.append(dict(kind="card", seconds=4, title="AdProfit",
                       text="python · streamlit · pandas · gemini\nзроблено з claude code"))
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
                viewport(page, (1920, 1080, 1))
                page.js(PLAYER)
                for name, image in images.items():
                    page.call("Runtime.evaluate", expression=f"add({name!r}, {data_url(image)!r})", awaitPromise=True)
                music = "data:audio/wav;base64," + base64.b64encode(MUSIC.read_bytes()).decode()
                total = sum(s["seconds"] for s in scenes)
                print(f"recording {total} s")
                ws.send(json.dumps({"id": 999999, "method": "Runtime.evaluate", "params": {
                    "expression": f"record({json.dumps(scenes, ensure_ascii=False)}, {music!r})",
                    "awaitPromise": True, "returnByValue": True}}))
                while True:
                    message = json.loads(ws.recv(timeout=total + 60))
                    if message.get("id") == 999999:
                        break
                video = message["result"]["result"].get("value")
                if not video:
                    raise RuntimeError(message["result"])
                print(f"drawn fps: {video['fps']:.0f}")
                OUT.write_bytes(base64.b64decode(video["video"]))
                print(OUT, f"{OUT.stat().st_size // 1024} KB")
        finally:
            browser.terminate()
            browser.wait(timeout=15)


if __name__ == "__main__":
    main()
