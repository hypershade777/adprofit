"""Фон: потоки синіх скляних осколків на білому. Власна canvas-версія за мотивами Aero Shards (React Bits)."""

HTML = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Science+Gothic:wght@500;600;700&display=swap');
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp .brand, .stApp [role="tab"] p, .stApp button p,
.stApp [data-testid="stMetricValue"], .stApp .pill, .stApp .vrow b, .stApp .vnum strong, .stApp .step b,
.stApp .grid b, .stApp .step em {font-family: 'Science Gothic', sans-serif !important;}
html, body {background: #fff;}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], header[data-testid="stHeader"]
  {background: transparent !important;}
[data-testid="stAppViewContainer"] {position: relative; z-index: 1;}
.block-container {background: rgba(255,255,255,.74); border-radius: 18px;}
.typed {min-height: 2.6em;}
.typed .src {position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0);}
.typed .out i {font-style: normal; animation: charIn .36s ease-out;}
.typed .out::after {content: ""; display: inline-block; width: 3px; height: 1em; margin-left: .08em;
  vertical-align: -.12em; background: #2457d6; animation: caret 1s ease-in-out infinite;}
@keyframes charIn {from {opacity: 0;} to {opacity: 1;}}
@keyframes caret {0%, 45% {opacity: 1;} 60%, 90% {opacity: 0;}}
@media (max-width: 640px) {.typed {min-height: 3.9em;}}
#shards {position: fixed; inset: 0; width: 100vw; height: 100vh; z-index: 0; pointer-events: none;}
</style>
<script>
(() => {
  if (document.getElementById('shards')) return;

  // Друкарський ефект за мотивами TextType (React Bits): друк, зрідка одрук і виправлення, стирання.
  const sleep = ms => new Promise(done => setTimeout(done, ms));
  const KEYS = ['йцукенгшщзхї', 'фівапролджє', 'ячсмитьбю', 'qwertyuiop', 'asdfghjkl', 'zxcvbnm'];
  const typo = ch => {
    const row = KEYS.find(r => r.includes(ch));
    if (!row) return null;
    const i = row.indexOf(ch);
    return row[i ? i - 1 : 1];
  };
  async function type(title) {
    const add = (out, ch) => { const c = document.createElement('i'); c.textContent = ch; out.append(c); };
    for (let n = 0; title.isConnected; n++) {
      const sources = title.querySelectorAll('.src'), out = title.querySelector('.out');
      if (!sources.length || !out) return;
      const text = sources[n % sources.length].textContent;
      out.replaceChildren();
      for (const ch of text) {
        const wrong = typo(ch);
        if (wrong && Math.random() < .03) {
          add(out, wrong); await sleep(320); out.lastChild.remove(); await sleep(140);
        }
        add(out, ch); await sleep(65);
      }
      await sleep(2200);
      while (out.lastChild) { out.lastChild.remove(); await sleep(25); }
      await sleep(250);
    }
  }
  const started = new WeakSet();
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  setInterval(() => document.querySelectorAll('.typed').forEach(title => {
    if (started.has(title)) return;
    started.add(title);
    if (reduced) title.querySelector('.out').textContent = title.querySelector('.src').textContent;
    else type(title);
  }), 300);
  const canvas = document.createElement('canvas');
  canvas.id = 'shards';
  document.body.prepend(canvas);
  const ctx = canvas.getContext('2d');
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const COLORS = ['#2457d6', '#3b82f6', '#60a5fa', '#93c5fd', '#1d4ed8'];
  // висота стрічки (частка екрана), розмах хвилі, фаза, розмір, прозорість, швидкість
  const RIBBONS = [
    {y: .20, amp: .05, phase: 0.0, size: .7, alpha: .45, speed: .012, blur: 2.5},
    {y: .55, amp: .10, phase: 2.1, size: 1.2, alpha: .9, speed: .022, blur: 0},
    {y: .82, amp: .08, phase: 4.0, size: 1.0, alpha: .75, speed: .017, blur: 0},
  ];
  let W = 0, H = 0, shards = [], mouse = {x: -999, y: -999};

  // кожен осколок малюється один раз у спрайт, далі лише копіюється
  function sprite(color, size, blur) {
    const s = document.createElement('canvas'), box = Math.ceil(size * 3 + blur * 4);
    s.width = s.height = box;
    const g = s.getContext('2d'), c = box / 2, n = 3 + (Math.random() * 3 | 0);
    if (blur) g.filter = 'blur(' + blur + 'px)';
    g.beginPath();
    for (let i = 0; i < n; i++) {
      const a = i / n * Math.PI * 2 + Math.random() * .7, r = size * (.55 + Math.random() * .75);
      g[i ? 'lineTo' : 'moveTo'](c + Math.cos(a) * r * 1.4, c + Math.sin(a) * r * .55);
    }
    g.closePath();
    const fill = g.createLinearGradient(c - size, c - size / 2, c + size, c + size / 2);
    fill.addColorStop(0, color + 'cc');
    fill.addColorStop(1, color + '33');
    g.fillStyle = fill;
    g.fill();
    g.strokeStyle = color;
    g.lineWidth = 1;
    g.stroke();
    return s;
  }

  function build() {
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    W = innerWidth; H = innerHeight;
    canvas.width = W * dpr; canvas.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const count = Math.min(520, Math.max(160, W / 2.8 | 0));
    shards = [];
    RIBBONS.forEach(r => {
      for (let i = 0; i < count / RIBBONS.length; i++) {
        const spread = (Math.random() + Math.random() + Math.random() - 1.5) * .085;
        shards.push({r, t: Math.random(), off: spread, angle: Math.random() * .8 - .4,
                     spin: (Math.random() - .5) * .5,
                     img: sprite(COLORS[Math.random() * COLORS.length | 0], (4 + Math.random() ** 2 * 15) * r.size, r.blur)});
      }
    });
  }

  function draw(ms) {
    const time = ms / 1000;
    ctx.clearRect(0, 0, W, H);
    ctx.strokeStyle = 'rgba(36,87,214,.22)';
    ctx.lineWidth = 1;
    for (let x = 60; x < W; x += 120) for (let y = 60; y < H; y += 120) {
      ctx.beginPath(); ctx.moveTo(x - 3, y); ctx.lineTo(x + 3, y); ctx.moveTo(x, y - 3); ctx.lineTo(x, y + 3); ctx.stroke();
    }
    for (const s of shards) {
      const r = s.r, t = (s.t + time * r.speed) % 1;
      const wave = Math.sin(t * 5 + r.phase + time * .25);
      let x = t * (W + 120) - 60;
      let y = H * (r.y + wave * r.amp + s.off * (1 + .6 * Math.sin(t * 9 + r.phase)));
      const dx = x - mouse.x, dy = y - mouse.y, d = Math.hypot(dx, dy);
      if (d < 110 && d > 0) { x += dx / d * (110 - d) * .45; y += dy / d * (110 - d) * .45; }
      ctx.save();
      ctx.globalAlpha = r.alpha;
      ctx.translate(x, y);
      ctx.rotate(s.angle + wave * .25 + time * s.spin);
      ctx.drawImage(s.img, -s.img.width / 2, -s.img.height / 2);
      ctx.restore();
    }
  }

  function loop(ms) {
    if (!document.hidden) draw(ms);
    requestAnimationFrame(loop);
  }

  build();
  addEventListener('resize', () => { build(); if (still) draw(0); });
  addEventListener('pointermove', e => { mouse = {x: e.clientX, y: e.clientY}; });
  if (still) draw(0); else requestAnimationFrame(loop);
})();
</script>
"""
