// The moving sky behind every page: a nebula, twinkling stars and shooting stars.
// Red night mode: only dim red stars, nothing bright. "Reduce motion": a still picture.
(() => {
  const canvas = document.createElement("canvas");
  canvas.id = "cosmos";
  canvas.setAttribute("aria-hidden", "true");
  document.body.prepend(canvas);
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const root = document.documentElement;
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const night = () => root.classList.contains("night");
  let w, h, stars = [], nebula, streak = null, nextStreak = 1200, frame = 0, last = 0;

  // ---------- Nebula: layered smooth noise, painted once on a small canvas ----------
  const hash = (x, y) => { const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return s - Math.floor(s); };
  const ease = (t) => t * t * (3 - 2 * t);
  function noise(x, y) {
    const i = Math.floor(x), j = Math.floor(y), u = ease(x - i), v = ease(y - j);
    return (hash(i, j) * (1 - u) + hash(i + 1, j) * u) * (1 - v) + (hash(i, j + 1) * (1 - u) + hash(i + 1, j + 1) * u) * v;
  }
  function clouds(x, y) {
    let sum = 0, size = 0.5;
    for (let k = 0; k < 5; k++) { sum += noise(x, y) * size; x = x * 2.03 + 17; y = y * 2.03 + 9; size /= 2; }
    return sum;
  }
  const smooth = (a, b, x) => ease(Math.min(1, Math.max(0, (x - a) / (b - a))));
  function paintNebula() {
    const c = document.createElement("canvas"), W = c.width = 200, H = c.height = Math.min(440, Math.max(120, Math.round(200 * h / w)));
    const g = c.getContext("2d"), img = g.createImageData(W, H);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const nx = x / W * Math.max(1, w / h) * 2.4, ny = y / H * Math.max(1, h / w) * 2.4;
      const bend = clouds(nx + 4, ny + 8), gas = clouds(nx + bend * 2.2, ny + bend * 1.6);
      const violet = smooth(0.42, 0.78, gas), aqua = smooth(0.52, 0.82, clouds(nx * 1.3 + 30 + bend, ny * 1.3 + 11));
      const dust = 1 - 0.75 * smooth(0.5, 0.72, clouds(nx * 2 + 60, ny * 2 + 5));
      const i = 4 * (y * W + x);
      img.data[i] = (9 + 120 * violet) * dust + 6 * aqua;
      img.data[i + 1] = (6 + 42 * violet + 95 * aqua * (1 - violet * 0.5)) * dust;
      img.data[i + 2] = (28 + 165 * violet + 80 * aqua) * dust;
      img.data[i + 3] = 255;
    }
    g.putImageData(img, 0, 0);
    nebula = c;
  }

  function resize() {
    const scale = Math.min(devicePixelRatio || 1, 2);
    w = innerWidth || 1;
    h = innerHeight || 1;
    canvas.width = w * scale;
    canvas.height = h * scale;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.imageSmoothingQuality = "high";
    const tints = ["#ffffff", "#e3dcff", "#c9b8ff", "#a8f0ee"];
    stars = Array.from({ length: Math.min(320, Math.round(w * h / 2800)) }, () => ({
      x: Math.random() * w, y: Math.random() * h, r: 0.3 + Math.random() ** 4 * 1.7,
      phase: Math.random() * 7, speed: 0.4 + Math.random() * 1.6, tint: tints[Math.floor(Math.random() * 4)],
    }));
    streak = null;
    paintNebula();
  }

  function draw(ms) {
    const dark = night(), t = ms / 1000;
    ctx.globalAlpha = 1;
    ctx.fillStyle = dark ? "#050000" : "#07051A";
    ctx.fillRect(0, 0, w, h);
    if (!dark) { // the nebula drifts slowly
      ctx.globalAlpha = 0.8;
      ctx.drawImage(nebula, -w * 0.04 + Math.sin(t / 18) * w * 0.03, -h * 0.04 + Math.cos(t / 23) * h * 0.03, w * 1.08, h * 1.08);
    }
    for (const s of stars) {
      ctx.globalAlpha = (dark ? 0.35 : 1) * (0.55 + 0.4 * Math.sin(t * s.speed + s.phase));
      ctx.fillStyle = dark ? "#8a1e14" : s.tint;
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, 7);
      ctx.fill();
      if (!dark && s.r > 1.5) ctx.fillRect(s.x - s.r * 3.5, s.y - 0.3, s.r * 7, 0.6), ctx.fillRect(s.x - 0.3, s.y - s.r * 3.5, 0.6, s.r * 7);
    }
    ctx.globalAlpha = 1;
    if (dark || still.matches) { streak = null; return; }
    if (!streak && ms > nextStreak) streak = { x: w * (0.25 + Math.random() * 0.85), y: h * Math.random() * 0.4, at: ms, len: 110 + Math.random() * 120, angle: 2.35 + Math.random() * 0.35 };
    if (!streak) return;
    const p = (ms - streak.at) / 1100;
    if (p >= 1) { streak = null; nextStreak = ms + 2500 + Math.random() * 4500; return; }
    const dx = Math.cos(streak.angle), dy = Math.sin(streak.angle), x = streak.x + dx * p * 620, y = streak.y + dy * p * 620;
    const tail = ctx.createLinearGradient(x, y, x - dx * streak.len, y - dy * streak.len);
    tail.addColorStop(0, "#ffffff");
    tail.addColorStop(0.25, "rgba(125,240,235,.75)");
    tail.addColorStop(1, "rgba(167,139,250,0)");
    ctx.globalAlpha = Math.sin(Math.PI * p);
    ctx.strokeStyle = tail;
    ctx.lineWidth = 2;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x - dx * streak.len, y - dy * streak.len);
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  function tick(ms) {
    if (ms - last > 31) { last = ms; draw(ms); } // about 30 frames a second is plenty
    frame = requestAnimationFrame(tick);
  }
  function start() {
    cancelAnimationFrame(frame);
    if (still.matches) draw(0);
    else if (!document.hidden) frame = requestAnimationFrame(tick);
  }
  resize();
  draw(0);
  start();
  let timer;
  addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(() => { resize(); draw(last); }, 150); });
  document.addEventListener("visibilitychange", start);
  still.addEventListener("change", start);
  new MutationObserver(() => draw(last)).observe(root, { attributes: true, attributeFilter: ["class"] });
})();
