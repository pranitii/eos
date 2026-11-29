// Eos home screen: verdict, 7 nights, best 3, find-it card, places and settings.
// Places and settings are saved in this browser only (localStorage), never on a server.
const $ = (id) => document.getElementById(id);
const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESCAPES[c]);
const WORD = { go: "Go", maybe: "Maybe", stay: "Stay in" };
const GEAR = { naked_eye: "your eyes", binoculars: "your binoculars", telescope: "your telescope" };
const DEFAULTS = { places: [], current: 0, gear: "naked_eye", until: 6, h24: false, night: "auto" };

let saved = { ...DEFAULTS };
try {
  const old = JSON.parse(localStorage.getItem("eos") || "{}");
  if (Array.isArray(old.places)) saved = { ...DEFAULTS, ...old };
} catch { /* private window: start fresh */ }
if (!saved.places[saved.current]) saved.current = 0;
let canSave = true;
function save() {
  try { localStorage.setItem("eos", JSON.stringify(saved)); } catch { canSave = false; }
}

let screen = saved.places.length ? "tonight" : "welcome";
let data = null, problem = "", nightIdx = 0, target = 0, request = 0;
const emptySearch = () => ({ q: "", list: [], msg: "", picked: null, name: "", osm: false, failed: false });
let search = emptySearch();

// ---------- Words ----------
function clockText(hhmm) {
  if (saved.h24) return hhmm;
  const [h, m] = hhmm.split(":").map(Number);
  return `${h % 12 || 12}${m ? ":" + String(m).padStart(2, "0") : ""} ${h < 12 ? "am" : "pm"}`;
}
const day = (iso, opts) => new Date(iso + "T12:00").toLocaleDateString("en-IN", opts);
const shortDay = (iso) => day(iso, { weekday: "short" });
const longDay = (iso) => day(iso, { weekday: "long", day: "numeric", month: "short" });
const heightWords = (a) => a >= 55 ? "high up" : a >= 35 ? "about halfway up" : "low";
const dirWords = (t) => t.alt >= 75 ? "Almost straight up" : `${t.direction}, ${heightWords(t.alt)}`;
const color = (c) => `class="${c}"`;

function factors(n) {
  const c = n.cloud, h = n.haze, b = data.sky && data.sky.bortle;
  const clouds = c == null ? ["Unknown", "meh", "There's no cloud forecast for this night yet."]
    : c <= 20 ? ["Clear", "ok", `About ${c}% of the sky is covered.`]
    : c <= 40 ? ["Few", "ok", `About ${c}% of the sky is covered.`]
    : c <= 70 ? ["Broken", "meh", `About ${c}% of the sky is covered.`]
    : ["Cloudy", "bad", `About ${c}% of the sky is covered.`];

  let smog = ["Unknown", "meh", "The smog forecast doesn't reach this night yet."], source = "";
  if (h) {
    smog = ["clear", "slight haze"].includes(h.rating) ? ["Low", "ok", "The air is clean enough to see well."]
      : h.rating === "hazy" ? ["Medium", "meh", "A little haze. Bright things are fine, faint ones fade."]
      : ["Heavy", "bad", "Smoke and dust hide faint stars, even without clouds."];
    source = h.live
      ? `Measured at ${h.live.station}, ${h.live.distance_km} km away, at ${clockText(h.live.measured_at)}. Source: ${h.live.credit}.`
      : "Forecast from Open-Meteo, not a live reading.";
    if (h.pm2_5 != null) source = `Smoke particles (PM2.5): ${Math.round(h.pm2_5)} µg/m³. ${source}`;
  }

  const lit = Math.round(n.moon.lit * 100);
  const moon = n.moon.up < 0.05 ? ["Not up", "ok", "The Moon is below the horizon, so the sky stays darker."]
    : n.glare > 0.6 ? ["Bright", "bad", `The Moon is ${lit}% lit and up most of the time, so it hides faint things.`]
    : n.glare > 0.25 ? ["Some", "meh", `The Moon is ${lit}% lit and up for part of the time.`]
    : ["Low", "ok", `The Moon is ${lit}% lit but won't get in the way much.`];

  const city = !b ? ["Unknown", "meh", "We don't know how bright the lights are here."]
    : b <= 4 ? ["Dark", "ok", "A dark sky. Faint things can show here."]
    : b <= 6 ? ["Some", "meh", "Town lights hide the faintest things."]
    : ["Bright", "bad", "City lights hide all but bright things."];
  return [
    ["Clouds", ...clouds, "Forecast from Open-Meteo."],
    ["Smog", ...smog, source],
    ["Moon", ...moon, "Calculated from NASA JPL data."],
    ["Lights", ...city, b ? `Bortle ${b}, on a scale from 1 (darkest) to 9 (brightest). Source: ${data.sky.source}.` : ""],
  ];
}

// ---------- Talking to the server ----------
function forget() { data = null; problem = ""; request++; }

async function load() {
  const p = saved.places[saved.current];
  if (!p) return;
  forget();
  const id = request;
  nightIdx = target = 0;
  render();
  try {
    const r = await fetch("/api/tonight", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lat: p.lat, lon: p.lon, timezone: p.timezone || null,
        population: p.population || null, equipment: saved.gear, until: saved.until }),
    });
    if (!r.ok) throw new Error(r.status);
    const result = await r.json();
    if (id !== request) return; // the user switched place meanwhile
    data = result;
  } catch {
    if (id !== request) return;
    problem = "We couldn't get the forecast. Check your internet and try again.";
  }
  if (screen === "tonight" || screen === "week") render();
}

let searchId = 0, timer;
function typed(q) {
  search = { ...emptySearch(), q };
  clearTimeout(timer);
  searchId++;
  if (q.trim().length >= 2) {
    search.msg = "Searching…";
    timer = setTimeout(() => findPlace("/api/find"), 300);
  }
  renderResults();
}

async function findPlace(url) {
  const id = ++searchId, osm = url.includes("osm");
  Object.assign(search, { msg: "Searching…", list: [], failed: false, osm });
  renderResults();
  try {
    const r = await fetch(`${url}?q=${encodeURIComponent(search.q.trim())}`);
    if (!r.ok) throw new Error(r.status);
    const list = await r.json();
    if (id !== searchId) return;
    search.list = list;
    search.msg = list.length ? ""
      : osm ? "OpenStreetMap found nothing, or couldn't be reached. Try adding the district, or paste coordinates."
      : "No match. Check the spelling, or search OpenStreetMap.";
  } catch {
    if (id !== searchId) return;
    search.msg = "Couldn't search right now. Check your internet and try again.";
    search.failed = true;
  }
  renderResults();
}

function renderResults() {
  const box = $("results");
  if (!box) return;
  const next = $("next");
  if (next) next.disabled = !search.picked;
  if (search.picked) {
    box.innerHTML = `<label class="label" for="pname">What do you call this place?</label>
      <input type="text" id="pname" maxlength="40" value="${esc(search.name)}"><p class="small">${esc(search.picked.name)} (${search.picked.lat.toFixed(3)}, ${search.picked.lon.toFixed(3)})<br>
      ${search.picked.confirmed ? "✓ Two map sources agree on this spot. " : ""}<a target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${+search.picked.lat}&amp;mlon=${+search.picked.lon}#map=14/${+search.picked.lat}/${+search.picked.lon}">Check it on a map</a>. Wrong spot? Paste its coordinates instead.</p>`;
    return;
  }
  const rows = search.list.map((p, i) => {
    const [first, ...rest] = p.exact_spot ? [p.name] : p.name.split(",");
    return `<button class="row" data-do="pick" data-v="${i}"><span class="grow"><b>${esc(first)}</b><small>${esc(rest.join(",").trim())}${p.confirmed ? " · ✓ 2 sources" : ""}</small></span></button>`;
  }).join("");
  const canSearchMore = !search.osm && !search.failed && search.msg !== "Searching…" && search.q.trim().length >= 2;
  box.innerHTML = (rows ? `<div class="card results">${rows}</div>` : "")
    + (search.msg ? `<p class="muted">${esc(search.msg)}</p>` : "")
    + (search.failed ? `<button class="btn ghost" data-do="retry">Try again</button>` : "")
    + (canSearchMore ? `<button class="link" data-do="osm">Not here? Search OpenStreetMap</button>` : "")
    + (search.osm || search.list.some((p) => p.source === "osm") ? `<p class="small">Places © OpenStreetMap contributors</p>` : "");
}

function locateMe() {
  if (!navigator.geolocation) return toast("This browser can't share a location. Search for a town instead.");
  toast("Finding you…");
  navigator.geolocation.getCurrentPosition(({ coords }) => {
    if (!$("results")) return; // the user left this screen
    clearTimeout(timer);
    searchId++;
    search.picked = { name: "Your location", lat: +coords.latitude.toFixed(4), lon: +coords.longitude.toFixed(4) };
    search.name = "Here";
    toast("");
    renderResults();
  }, () => toast("Couldn't get your location. Search for a town instead."), { timeout: 10000 });
}

// ---------- Pieces ----------
const pressed = (yes) => `aria-pressed="${Boolean(yes)}"`;
const nav = (on) => `<nav class="nav" aria-label="Main">${["tonight", "places", "settings"].map((k) =>
  `<button data-do="go" data-v="${k}" ${on === k ? 'aria-current="page"' : ""}>${k[0].toUpperCase() + k.slice(1)}</button>`).join("")}</nav>`;
const moonBtn = () => `<button class="icon" data-do="night" aria-label="Turn ${isNight() ? "off" : "on"} red night mode">${isNight() ? "☀" : "☾"}</button>`;
const backBtn = (to) => `<div class="top"><button class="link" data-do="go" data-v="${to}">‹ Back</button>${moonBtn()}</div>`;
const gearChoices = () => [
  ["naked_eye", "Just my eyes", "The Moon, planets and bright clusters"],
  ["binoculars", "Binoculars", "Star clusters, and the Andromeda Galaxy from dark places"],
  ["telescope", "Telescope", "Saturn's rings, craters and fainter things"],
].map(([k, t, s]) => `<button class="choice" data-do="gear" data-v="${k}" ${pressed(saved.gear === k)}><b>${t}</b><small>${s}</small></button>`).join("");
const placeForm = () => `<label class="label" for="q">Town, village or coordinates</label>
  <input type="text" id="q" autocomplete="off" placeholder="e.g. Patiala, or 29.36, 79.68" value="${esc(search.q)}">
  <div id="results" aria-live="polite"></div>
  <button class="btn ghost" data-do="locate">Use my location</button>
  <p class="small">Small village? Add the district after a comma.</p>`;
const seg = (key, opts) => `<div class="seg">${opts.map(([v, t]) =>
  `<button data-do="set" data-k="${key}" data-v='${JSON.stringify(v)}' ${pressed(saved[key] === v)}>${t}</button>`).join("")}</div>`;

// Wide screens (laptops) show the find-it card beside the list instead of on its own screen
const WIDE = matchMedia("(min-width: 1000px)");
function findCard(n, t, h) {
    const a = t.alt * Math.PI / 180;
    const x = 20 + 120 * Math.cos(a), y = 140 - 120 * Math.sin(a), fists = Math.max(1, Math.round(t.alt / 10));
    return `<${h}>${t.name}</${h}><p class="muted">${longDay(n.date)} · best around ${clockText(t.time)}</p>
      <div class="card find"><div class="dir">${t.alt >= 75 ? "Look almost straight up" : `Face ${t.direction.toLowerCase()}, look ${heightWords(t.alt)}`}</div>
        <svg viewBox="0 0 170 162" role="img" aria-label="${t.alt} degrees above the horizon">
          <path d="M20 20 A120 120 0 0 1 140 140" fill="none" stroke="var(--line)" stroke-width="2"/>
          <path d="M8 140H160" stroke="var(--text-2)" stroke-width="2"/>
          <path d="M20 140L${x} ${y}" stroke="var(--accent)" stroke-width="2" stroke-dasharray="4 4"/>
          <circle cx="20" cy="140" r="5" fill="var(--text)"/><circle cx="${x}" cy="${y}" r="7" fill="var(--accent)"/>
          <text x="8" y="157" fill="var(--text-2)" font-size="11">you</text><text x="112" y="157" fill="var(--text-2)" font-size="11">horizon</text></svg></div>
      <div class="label">Measure with your hand</div>
      <div class="notice">Stretch out your arm and make a fist: it covers about 10° of sky. Count <b>${fists} fists</b> up from the horizon.</div>
      <div class="label">What you'll see with ${GEAR[saved.gear]}</div><div class="notice">${esc(t.looks)}</div>`;
}

// ---------- Screens ----------
const SCREENS = {
  welcome: () => `<div class="welcome"><p class="muted">Eos</p><h1>Is tonight worth going out?</h1>
    <p class="muted">Eos checks the clouds, smog, Moon and city lights where you are, then tells you what you can see.</p>
    <button class="btn" data-do="go" data-v="place1">Get started</button></div>`,

  place1: () => `${backBtn("welcome")}<small>Step 1 of 2</small><h1>Where do you usually look at the sky?</h1>
    ${placeForm()}<button class="btn" id="next" data-do="add" data-v="gear1" disabled>Next</button>`,

  gear1: () => `<div class="top"><small>Step 2 of 2</small>${moonBtn()}</div><h1>What will you look with?</h1>
    ${gearChoices()}<button class="btn" data-do="go" data-v="tonight">Show me tonight</button>`,

  add: () => `${backBtn("places")}<h1>Add a place</h1>${placeForm()}
    <button class="btn" id="next" data-do="add" data-v="tonight" disabled>Save place</button>`,

  tonight() {
    const p = saved.places[saved.current];
    const head = `<div class="top"><button class="place" data-do="go" data-v="places">${esc(p.label)} ▾</button>${moonBtn()}</div>`;
    if (problem) return `${head}<div class="notice" role="alert">${problem}<button class="btn" data-do="reload">Try again</button></div>${nav("tonight")}`;
    if (!data) return `${head}<div class="spin"></div><p class="muted center" role="status">Checking clouds, smog and the Moon for 7 nights…</p>${nav("tonight")}`;

    const n = data.nights[nightIdx];
    const nextGood = data.nights.findIndex((x, i) => i > nightIdx && x.verdict === "go");
    const next = n.verdict === "go" ? ""
      : nextGood > 0 ? `<button class="btn" data-do="night-pick" data-v="${nextGood}">Next good night: ${longDay(data.nights[nextGood].date)}</button>`
      : `<p class="small">No later “Go” night in this forecast yet. Check again tomorrow.</p>`;
    const list = n.targets.map((t, i) => `<button class="row target-row" data-do="target" data-v="${i}" ${WIDE.matches ? pressed(i === target) : ""}><span class="grow"><b>${t.name}</b><small>${dirWords(t)} · ${clockText(t.time)}</small></span><span aria-hidden="true">›</span></button>`).join("");
    const strip = data.nights.map((x, i) => `<button data-do="night-pick" data-v="${i}" ${pressed(i === nightIdx)} aria-label="${longDay(x.date)}: ${WORD[x.verdict]}">${shortDay(x.date)}<b ${color(x.verdict)}>${x.verdict === "stay" ? "Stay" : WORD[x.verdict]}</b></button>`).join("");
    return `${head}<div class="layout"><div class="main">
      <button class="verdict ${n.verdict}" data-do="why">
        <span class="muted">${nightIdx ? "" : "Tonight · "}${longDay(n.date)}</span>
        <span class="word">${WORD[n.verdict]}</span>
        <span class="reason">${esc(n.reason)}</span>
        <span class="foot"><span>${n.best ? `Best time: <b>${clockText(n.best[0])} to ${clockText(n.best[1])}</b>` : "No good time this night"}</span><span class="why">Why? ›</span></span>
      </button>
      <div class="factors">${factors(n).map(([k, v, c]) => `<div>${k}<b ${color(c)}>${v}</b></div>`).join("")}</div>
      ${next}
      <div class="label">Next 7 nights<button class="link" data-do="go" data-v="week">See all ›</button></div>
      <div class="strip">${strip}</div>
      </div><aside class="side"><div class="label">Best for ${GEAR[saved.gear]}</div>
      ${list ? `<div class="card">${list}</div>` : `<div class="notice">${n.verdict === "stay" ? "Nothing worth going out for this night." : "Nothing bright enough for your equipment this night."}</div>`}
      <p class="small">Want a longer, written guide? <a href="/planner">Open the AI planner</a> (adds tips from an AI).</p></aside>
      ${n.targets[target] ? `<section class="inline-find" aria-label="How to find ${n.targets[target].name}">${findCard(n, n.targets[target], "h2")}</section>` : ""}</div>${nav("tonight")}`;
  },

  week: () => `${backBtn("tonight")}<h1>Next 7 nights</h1><p class="muted">${esc(saved.places[saved.current].label)}</p>
    <div class="card">${(data ? data.nights : []).map((n, i) => `<button class="row" data-do="night-pick" data-v="${i}"><span class="grow"><b>${longDay(n.date)}</b><small>${esc(n.reason)}</small></span><b ${color(n.verdict)}>${WORD[n.verdict]}</b></button>`).join("")}</div>${nav("tonight")}`,

  find() {
    const n = data.nights[nightIdx];
    return `${backBtn("tonight")}${findCard(n, n.targets[target], "h1")}${nav("tonight")}`;
  },

  places: () => `<div class="top"><h1>Places</h1>${moonBtn()}</div>
    <div class="card places-list">${saved.places.map((p, i) => `<div class="row"><button class="grow" data-do="use" data-v="${i}"><b>${esc(p.label)}${i === saved.current ? " ✓" : ""}</b><small>${esc(p.name)}</small></button>${saved.places.length > 1 ? `<button class="link" data-do="remove" data-v="${i}" aria-label="Remove ${esc(p.label)}">Remove</button>` : ""}</div>`).join("")}</div>
    <button class="btn" data-do="go" data-v="add">Add a place</button>${nav("places")}`,

  settings: () => `<div class="top"><h1>Settings</h1>${moonBtn()}</div>
    <div class="label">My equipment</div>${gearChoices()}
    <div class="label">I can stay out until</div>${seg("until", [[4, "10 pm"], [6, "Midnight"], [8, "2 am"], [12, "All night"]])}
    <div class="label">Red night mode</div>${seg("night", [["auto", "Auto (7 pm–6 am)"], ["on", "On"], ["off", "Off"]])}
    <p class="small">Red light helps keep your eyes adjusted to the dark. A bright white screen undoes it.</p>
    <div class="label">Time format</div>${seg("h24", [[false, "12-hour"], [true, "24-hour"]])}
    <div class="label">Your data</div><p class="small">Places and settings are saved only in this browser. ${canSave ? "" : "This browser is blocking saving, so they'll be lost when you close it."}</p>
    <button class="btn ghost" data-do="reset">Erase everything and start again</button>
    <div class="label">Where the information comes from</div>
    <p class="small">Weather and smog forecast: <a href="https://open-meteo.com">Open-Meteo</a>. Live air quality, when available: <a href="https://aqicn.org">World Air Quality Index Project</a> and CPCB. Places: Open-Meteo (GeoNames), <a href="https://photon.komoot.io">Photon</a> and © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>. Sky positions: Skyfield and NASA JPL. City lights: World Atlas of artificial night sky brightness (non-commercial use).</p>${nav("settings")}`,
};

// ---------- Drawing ----------
function isNight() {
  if (saved.night !== "auto") return saved.night === "on";
  const h = new Date().getHours();
  return h >= 19 || h < 6;
}
function paintMode() {
  document.documentElement.classList.toggle("night", isNight());
  document.querySelector("meta[name=theme-color]").content = isNight() ? "#050000" : "#07051A";
}
function render() {
  paintMode();
  $("app").innerHTML = SCREENS[screen]();
  $("app").dataset.screen = screen;
  if (screen === "settings") groupSettings();
  renderResults();
}
function groupSettings() { // each heading and what follows it stay together in one column
  let box = null;
  const all = document.createElement("div");
  all.className = "groups";
  for (const el of [...$("app").children]) {
    if (el.classList.contains("nav")) continue;
    if (el.classList.contains("label")) {
      box = document.createElement("section");
      all.append(box);
    }
    if (box) box.append(el);
  }
  $("app").querySelector(".top").after(all);
}
function renderInPlace() { // keep the scroll position and keyboard focus
  const at = document.activeElement?.dataset, y = scrollY;
  const same = at?.do ? [...document.querySelectorAll("[data-do]")].indexOf(document.activeElement) : -1;
  $("app").classList.add("calm"); // same screen: don't replay the arrival animation
  render();
  scrollTo(0, y);
  document.querySelectorAll("[data-do]")[same]?.focus({ preventScroll: true });
}
function go(to) {
  if (to === "place1" || to === "add") search = emptySearch();
  closeSheet();
  $("app").classList.toggle("calm", screen === to);
  screen = to;
  render();
  scrollTo(0, 0);
  if (to === "tonight" && !data && !problem) load();
}

function openWhy() {
  const n = data.nights[nightIdx];
  $("sheet-root").innerHTML = `<div class="scrim" data-do="close"></div>
    <div class="sheet" role="dialog" aria-modal="true" aria-label="Why ${WORD[n.verdict]}"><h2>Why “${WORD[n.verdict]}”?</h2><p>${esc(n.reason)}</p>
    ${factors(n).map(([k, v, c, text, source]) => `<div class="fac"><div class="h"><span>${k === "Lights" ? "City lights" : k}</span><span ${color(c)}>${v}</span></div><p>${text}</p><small>${esc(source)}</small></div>`).join("")}
    <button class="btn" id="close" data-do="close">Close</button></div>`;
  $("app").inert = true;
  $("close").focus({ preventScroll: true });
}
function closeSheet() {
  if (!$("sheet-root").innerHTML) return;
  $("sheet-root").innerHTML = "";
  $("app").inert = false;
  document.querySelector("[data-do=why]")?.focus();
}
let toastTimer;
function toast(msg) {
  $("toast").textContent = msg;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("toast").textContent = ""; }, 4000);
}

// ---------- What each button does (data-do="...") ----------
const DO = {
  go, reload: load, why: openWhy, close: closeSheet, locate: locateMe,
  osm: () => findPlace("/api/places/osm"),
  retry: () => findPlace(search.osm ? "/api/places/osm" : "/api/find"),
  pick(i) {
    searchId++;
    search.picked = search.list[i];
    search.name = search.picked.exact_spot ? "My spot" : search.picked.name.split(",")[0];
    renderResults();
    $("pname").focus();
  },
  add(next) {
    const p = search.picked;
    if (!p) return;
    saved.places.push({ label: $("pname").value.trim() || "My place", name: p.name, lat: p.lat, lon: p.lon,
      timezone: p.timezone, population: p.population });
    saved.current = saved.places.length - 1;
    forget();
    save();
    go(next);
  },
  gear(k) { saved.gear = k; forget(); save(); renderInPlace(); },
  night() {
    saved.night = isNight() ? "off" : "on";
    save();
    renderInPlace();
    toast(isNight() ? "Red light helps keep your eyes adjusted to the dark." : "Night mode is off.");
  },
  "night-pick"(i) { nightIdx = +i; target = 0; if (screen === "tonight" && WIDE.matches) renderInPlace(); else go("tonight"); },
  target(i) { target = +i; if (WIDE.matches) renderInPlace(); else go("find"); },
  use(i) { saved.current = +i; forget(); save(); go("tonight"); },
  remove(i) {
    i = +i;
    if (!confirm(`Remove ${saved.places[i].label}?`)) return;
    saved.places.splice(i, 1);
    if (i === saved.current) { saved.current = 0; forget(); } else if (i < saved.current) saved.current--;
    save();
    render();
  },
  set(v, el) {
    saved[el.dataset.k] = JSON.parse(v);
    if (el.dataset.k === "until") forget();
    save();
    renderInPlace();
  },
  reset() {
    if (!confirm("Erase your places and settings?")) return;
    saved = { ...DEFAULTS, places: [] };
    forget();
    save();
    go("welcome");
  },
};
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-do]");
  if (el && !el.disabled) DO[el.dataset.do](el.dataset.v, el);
});
document.addEventListener("input", (e) => {
  if (e.target.id === "q") typed(e.target.value);
  if (e.target.id === "pname") search.name = e.target.value;
});
document.addEventListener("keydown", (e) => {
  if (!$("sheet-root").innerHTML) return;
  if (e.key === "Escape") closeSheet();
  if (e.key === "Tab") { e.preventDefault(); $("close").focus(); }
});
WIDE.addEventListener("change", () => {
  if (screen === "find") { if (WIDE.matches) go("tonight"); }
  else if (screen === "tonight" && !$("sheet-root").innerHTML) renderInPlace();
});
setInterval(paintMode, 60000); // auto night mode switches on by itself at 7 pm

render();
if (screen === "tonight") load();
