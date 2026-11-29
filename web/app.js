// Eos: the code that makes the page work.
//
// 1. You fill in the form (or type a question) and press "Plan my night".
// 2. We send it to the Python server (POST /api/plan).
// 3. The server replies with one line of JSON per step, as each step finishes:
//      {"type": "step", ...}      -> add a line to the progress list
//      {"type": "question", ...}  -> show the "which place?" dropdown
//      {"type": "done", ...}      -> draw the results

const $ = (id) => document.getElementById(id);

const EQUIPMENT = { naked_eye: "Naked eye", binoculars: "Binoculars", telescope: "Telescope" };

let busy = false;
let liveText = ""; // the plan so far, while the AI is still writing it
let pausedThread = null; // the thread_id of a graph waiting for "which place?"
let myCoords = null;     // {lat, lon} once the user shares their location

// ---------- Two ways to plan: the form, or a typed question ----------

let mode = "form";          // "form" or "ask"
let selectedPlace = null;   // the place picked from the suggestions

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => setMode(tab.id === "tab-ask" ? "ask" : "form"));
});

function setMode(newMode) {
  mode = newMode;
  $("tab-form").setAttribute("aria-selected", String(mode === "form"));
  $("tab-ask").setAttribute("aria-selected", String(mode === "ask"));
  $("panel-form").hidden = mode !== "form";
  $("panel-ask").hidden = mode !== "ask";
  formMessage("");
}

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    $("query").value = chip.dataset.q;
    $("query").focus();
  });
});

// ---------- Night: tonight plus the next 6 nights ----------
// (Weather forecasts only go about a week ahead, so there's no point offering more.)

(function fillNights() {
  const today = new Date();
  for (let i = 0; i < 7; i++) {
    const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() + i);
    const label = i === 0 ? "Tonight" : i === 1 ? "Tomorrow night"
      : d.toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" });
    $("night").add(new Option(label, localISODate(d)));
  }
})();

// Today's date in YOUR time zone as YYYY-MM-DD. (toISOString() would use UTC,
// which is the wrong day in India late at night.)
function localISODate(d) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

// ---------- Object: the catalog, grouped by type ----------

const GROUPS = { galaxy: "Galaxies", nebula: "Nebulae", "planetary nebula": "Nebulae",
                 "supernova remnant": "Nebulae", "open cluster": "Star clusters",
                 "globular cluster": "Star clusters", "star cloud": "Star clusters",
                 star: "Bright stars", "double star": "Double stars" };

fetch("/api/catalog").then((r) => r.json()).then((objects) => {
  const groups = {};
  for (const o of objects) {
    const name = GROUPS[o.kind] || "Other";
    if (!groups[name]) {
      groups[name] = document.createElement("optgroup");
      groups[name].label = name;
    }
    groups[name].appendChild(new Option(`${o.name} (${o.id})`, o.id));
  }
  ["Bright stars", "Double stars", "Star clusters", "Nebulae", "Galaxies", "Other"].forEach((g) => groups[g] && $("target").appendChild(groups[g]));
}).catch(() => {}); // if it fails, "best targets" still works

// ---------- Place: suggestions as you type ----------

let suggestions = [];
let activeIndex = -1;
let lookupTimer = null;
let lookupCount = 0; // so a slow, older answer can't replace a newer one
let searchFailed = false; // a failed search must not look like "no such place"
let osmOffer = "";   // the text the "Search OpenStreetMap" line would search for ("" = no such line)

$("place").addEventListener("input", () => {
  selectedPlace = null;
  clearTimeout(lookupTimer);
  const text = $("place").value.trim();
  if (text.length < 2) return showSuggestions([]);
  lookupTimer = setTimeout(async () => {
    const list = await findPlaces(text);
    // Offer the second search underneath, unless the text was coordinates
    const offer = text.length >= 3 && !list.some((p) => p.exact_spot) ? text : "";
    showSuggestions(list, searchFailed ? { note: SEARCH_FAILED } : { osmOffer: offer });
  }, 250); // wait for a pause in typing
});

// OpenStreetMap search: only when the user asks for it (one of OpenStreetMap's rules)
async function searchOpenStreetMap(text) {
  const mine = ++lookupCount;
  showSuggestions([], { note: `Searching OpenStreetMap for “${text}”…` });
  let list = [];
  try {
    const r = await fetch(`/api/places/osm?q=${encodeURIComponent(text)}`);
    list = r.ok ? await r.json() : [];
  } catch { /* shown as "nothing found" below */ }
  if (mine !== lookupCount) return; // the user typed something else meanwhile
  showSuggestions(list, {
    osm: true,
    note: list.length ? "" : "Not on OpenStreetMap either. Paste its coordinates from Google Maps instead.",
  });
  $("place").focus();
}

async function findPlaces(text) {
  const mine = ++lookupCount;
  try {
    const r = await fetch(`/api/find?q=${encodeURIComponent(text)}`);
    if (!r.ok) throw new Error(r.status);
    const list = await r.json();
    searchFailed = false;
    return mine === lookupCount ? list : suggestions; // ignore out-of-date answers
  } catch {
    searchFailed = true;
    return [];
  }
}
const SEARCH_FAILED = "Couldn't search right now. Check your internet and try again.";

// The list shows: the places, then (maybe) a "Search OpenStreetMap" line you can
// pick like a place, then (maybe) a grey note or the OpenStreetMap credit.
function showSuggestions(list, { osmOffer: offer = "", osm = false, note = "" } = {}) {
  suggestions = list;
  osmOffer = offer;
  activeIndex = -1;
  const ul = $("place-list");
  let html = list.map((p, i) => `
    <li role="option" id="place-opt-${i}" data-i="${i}" aria-selected="false">
      <span>${p.exact_spot ? "📍 " : ""}${escapeHtml(p.name)}</span>
      ${p.exact_spot ? `<small>Exact spot</small>`
        : p.population ? `<small>${formatPopulation(p.population)}</small>` : ""}
    </li>`).join("");
  if (offer) {
    const i = list.length;
    html += `<li role="option" id="place-opt-${i}" data-i="${i}" aria-selected="false" class="search-more">
      <span>🔎 Not here? Search OpenStreetMap for “${escapeHtml(offer)}”</span></li>`;
  }
  if (note) html += `<li class="list-note" aria-disabled="true">${escapeHtml(note)}</li>`;
  if (list.some((p) => p.source === "osm")) html += `<li class="list-note credit" aria-disabled="true">Places © OpenStreetMap contributors</li>`;
  ul.innerHTML = html;
  const open = html !== "";
  ul.hidden = !open;
  $("place").setAttribute("aria-expanded", String(open));
}

function optionCount() {
  return suggestions.length + (osmOffer ? 1 : 0);
}

function choosePlace(i) {
  if (i === suggestions.length && osmOffer) return searchOpenStreetMap(osmOffer);
  selectedPlace = suggestions[i];
  $("place").value = selectedPlace.name;
  showSuggestions([]);
  formMessage("");
}

// mousedown (not click) so it fires before the box loses focus and the list closes
$("place-list").addEventListener("mousedown", (e) => {
  e.preventDefault(); // keep the box focused, even when clicking a note
  const li = e.target.closest("li[data-i]");
  if (li) choosePlace(Number(li.dataset.i));
});

// Keyboard: arrows move through the list, Enter picks, Escape closes
$("place").addEventListener("keydown", (e) => {
  if ($("place-list").hidden) return;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const n = optionCount();
    if (n === 0) return;
    activeIndex = (activeIndex + (e.key === "ArrowDown" ? 1 : n - 1)) % n;
    document.querySelectorAll("#place-list li[data-i]").forEach((li, i) =>
      li.setAttribute("aria-selected", String(i === activeIndex)));
    $("place").setAttribute("aria-activedescendant", `place-opt-${activeIndex}`);
  } else if (e.key === "Enter" && activeIndex >= 0) {
    e.preventDefault(); // pick the place instead of submitting the form
    choosePlace(activeIndex);
  } else if (e.key === "Escape") {
    showSuggestions([]);
  }
});

$("place").addEventListener("blur", () => setTimeout(() => showSuggestions([]), 150));

function formatPopulation(n) {
  return n >= 1e6 ? `${(n / 1e6).toFixed(1)}M people` : n >= 1e3 ? `${Math.round(n / 1e3)}k people` : `${n} people`;
}

// ---------- Plan my night ----------

$("ask").addEventListener("submit", async (event) => {
  event.preventDefault(); // stop the browser from reloading the page
  if (busy) return;
  const body = mode === "form" ? await formRequest() : askRequest();
  if (!body) return; // something was missing; formMessage() already said what
  body.sky = $("sky").value;
  if (myCoords) Object.assign(body, myCoords); // adds lat and lon
  formMessage("");

  $("steps").innerHTML = "";
  resetLive();
  $("progress-title").textContent = "Working on it";
  $("progress").hidden = false;
  $("chooser").hidden = true;
  $("result").hidden = true;
  runPlanner(body);
});

async function formRequest() {
  if (!myCoords && !selectedPlace) {
    const text = $("place").value.trim();
    if (text.length < 2) {
      formMessage("Pick a place, or press “Use my location”.");
      return null;
    }
    // Typed a place but didn't pick a suggestion: use the best match.
    // Pressing "Plan" counts as asking, so OpenStreetMap is the backup here.
    let found = await findPlaces(text);
    if (!found.length && text.length >= 3) {
      try {
        const r = await fetch(`/api/places/osm?q=${encodeURIComponent(text)}`);
        found = r.ok ? await r.json() : [];
      } catch { found = []; }
    }
    if (!found.length && searchFailed) {
      formMessage(SEARCH_FAILED);
      return null;
    }
    if (!found.length) {
      formMessage(`I couldn't find a place called “${text}”. Check the spelling, ` +
        `or paste its coordinates from Google Maps.`);
      return null;
    }
    selectedPlace = found[0];
    $("place").value = selectedPlace.name;
    showSuggestions([]);
  }
  return {
    mode: "form",
    place: myCoords ? null : selectedPlace,
    night: $("night").value,
    equipment: document.querySelector('input[name="equipment"]:checked').value,
    target: $("target").value || null,
  };
}

function askRequest() {
  let query = $("query").value.trim();
  if (!query) {
    if (!myCoords) {
      formMessage("Type a question, or press “Use my location” first.");
      return null;
    }
    query = "What can I see tonight?"; // location shared, so no place is needed
  }
  return { mode: "ask", query };
}

// ---------- "Use my location" ----------
// The browser asks the user for permission first. Nothing is shared unless
// they click Allow, and the location only goes to this app's own server.

$("locate-btn").addEventListener("click", () => {
  if (!navigator.geolocation) return formMessage("Your browser can't share its location.");
  $("locate-text").textContent = "Finding you…";
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      myCoords = { lat: pos.coords.latitude, lon: pos.coords.longitude };
      const ns = myCoords.lat >= 0 ? "N" : "S", ew = myCoords.lon >= 0 ? "E" : "W";
      const where = `${Math.abs(myCoords.lat).toFixed(2)}°${ns}, ${Math.abs(myCoords.lon).toFixed(2)}°${ew}`;
      $("locate-text").textContent = "Using your location";
      $("locate-btn").classList.add("on");
      $("locate-clear").hidden = false;
      $("ask-location").hidden = false;
      // The place box isn't needed while your location is used
      selectedPlace = null;
      $("place").value = "";
      $("place").placeholder = `📍 Your location (${where})`;
      $("place").disabled = true;
      showSuggestions([]);
      formMessage("");
    },
    (err) => {
      clearLocation();
      formMessage(err.code === err.PERMISSION_DENIED
        ? "Location access was blocked. You can type a town or city instead."
        : "Couldn't find your location. You can type a town or city instead.");
    },
    { timeout: 15000, maximumAge: 10 * 60 * 1000 },
  );
});

$("locate-clear").addEventListener("click", () => { clearLocation(); formMessage(""); });
$("ask-locate-clear").addEventListener("click", () => { clearLocation(); formMessage(""); });

function clearLocation() {
  myCoords = null;
  $("locate-text").textContent = "Use my location";
  $("locate-btn").classList.remove("on");
  $("locate-clear").hidden = true;
  $("ask-location").hidden = true;
  $("place").disabled = false;
  $("place").placeholder = "Start typing a town or city…";
}

function formMessage(text) {
  $("form-msg").textContent = text;
  $("form-msg").hidden = !text;
}

$("chooser-go").addEventListener("click", () => {
  if (busy || !pausedThread) return;
  const choice = Number($("chooser-select").value);
  const picked = $("chooser-select").selectedOptions[0].textContent;
  $("chooser").hidden = true;
  addStep(`You picked ${picked}`);
  runPlanner({ thread_id: pausedThread, choice });
  pausedThread = null;
});

// None of these, or changed your mind: forget the question and go back to typing
$("chooser-cancel").addEventListener("click", () => {
  pausedThread = null;
  $("chooser").hidden = true;
  $("progress").hidden = true;
  $(mode === "form" ? "place" : "query").focus();
});

// ---------- Talking to the server ----------

async function runPlanner(body) {
  setBusy(true);
  try {
    const response = await fetch("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.ok) throw new Error(`the server replied ${response.status}`);

    // Read the reply bit by bit as it arrives, splitting it into lines.
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let newline;
      while ((newline = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, newline).trim();
        buffer = buffer.slice(newline + 1);
        if (line) handleEvent(JSON.parse(line));
      }
    }
  } catch (err) {
    showResult({ status: "error", plan: `Couldn't reach the planner (${err.message}). Is the server still running?` });
  } finally {
    setBusy(false);
  }
}

function handleEvent(event) {
  if (event.type === "step") {
    const style = { next_night: "loop", report_error: "bad", all_cloudy: "loop" }[event.node] || "";
    addStep(event.label, style);
  } else if (event.type === "plan_chunk") {
    showLive(event.text);
  } else if (event.type === "question") {
    showChooser(event);
  } else if (event.type === "done") {
    showResult(event);
  }
}

// ---------- The plan, live, while the AI writes it ----------

function showLive(text) {
  if (!liveText) $("working-text").textContent = "Writing your plan…";
  liveText += text;
  const box = $("live");
  box.innerHTML = markdownToHtml(liveText);
  box.hidden = false;
}

function resetLive() {
  liveText = "";
  $("live").hidden = true;
  $("live").innerHTML = "";
  $("working-text").textContent = "Thinking…";
}

function setBusy(on) {
  busy = on;
  $("submit").disabled = on;
  $("chooser-go").disabled = on;
  $("working").hidden = !on;
}

function addStep(text, className = "") {
  const li = document.createElement("li");
  li.textContent = text;
  if (className) li.className = className;
  $("steps").appendChild(li);
}

// ---------- "Which place did you mean?" ----------

function showChooser(event) {
  pausedThread = event.thread_id;
  $("progress-title").textContent = "One question for you";
  $("chooser-q").textContent = event.question;
  const select = $("chooser-select");
  select.innerHTML = "";
  event.options.forEach((name, index) => {
    const option = document.createElement("option");
    option.value = index;
    option.textContent = name;
    select.appendChild(option);
  });
  $("chooser").hidden = false;
  select.focus();
}

// ---------- Results ----------

function showResult(r) {
  resetLive(); // the finished plan is shown in the results below instead
  $("progress-title").textContent = r.status === "ok" ? "Done" : "Finished";
  $("result").hidden = false;

  const notice = $("notice");
  notice.hidden = true;
  notice.className = "notice";

  if (r.status !== "ok") {
    // Error or cloudy every night: show only the message
    // Each kind of message gets its own icon and label, not just a color
    const kinds = {
      error:  { cls: "notice bad",  icon: "⚠", label: "Problem" },
      cloudy: { cls: "notice",      icon: "☁", label: "Cloudy" },
      info:   { cls: "notice info", icon: "ℹ", label: "Note" },
    };
    const k = kinds[r.status] || kinds.error;
    notice.className = k.cls;
    notice.innerHTML = `<span class="icon" aria-hidden="true">${k.icon}</span>
      <span><strong>${k.label}:</strong> ${escapeHtml(r.plan || "No plan produced.")}</span>`;
    notice.hidden = false;
    $("details").hidden = true;
    return;
  }

  $("details").hidden = false;
  // Notes shown above the results (there can be more than one)
  const notes = [];
  if (r.target_not_found) {
    notes.push(`<strong>${escapeHtml(r.target_not_found)}</strong> isn't in my catalog yet, ` +
      `so here are the best other things to see.`);
  }
  if (r.nights_skipped > 0) {
    const nights = r.nights_skipped === 1 ? "night was" : `${r.nights_skipped} nights were`;
    notes.push(`The next ${nights} too cloudy, so this plan is for ` +
      `<strong>${escapeHtml(formatDate(r.night))}</strong>.`);
  }
  if (r.haze && ["very hazy", "smoky"].includes(r.haze.rating)) {
    notes.push(`<strong>Heavy smoke tonight</strong>${r.haze.pm2_5 != null ? ` (PM2.5 ${r.haze.pm2_5} µg/m³)` : ""}: ` +
      `a poor night for stargazing. Only the brightest targets are worth a try.`);
  }
  if (notes.length) {
    notice.className = "notice info";
    notice.innerHTML = `<span class="icon" aria-hidden="true">ℹ</span><span>${notes.join("<br>")}</span>`;
    notice.hidden = false;
  }

  renderStats(r);
  renderPlan(r.plan);
  // Live air-quality readings must credit WAQI and the station's owner (e.g. CPCB)
  const airSource = r.haze && r.haze.measured
    ? [{ source: `Air quality: ${r.haze.live.credit}`, url: r.haze.live.url }] : [];
  renderSources([...(r.notes || []), ...airSource]);
  renderSkyMap(r.targets);
  renderTargets(r.targets, r.target, r.notes || []);
  $("result").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderStats(r) {
  const moon = r.moon;
  const tiles = [
    ["Location", r.location, EQUIPMENT[r.equipment] || ""],
    ["Night", formatDate(r.night), r.dark_window ? `Dark ${r.dark_window[0]}–${r.dark_window[1]}` : "Never fully dark"],
    ["Clouds", r.cloud_cover == null ? "Unknown" : `${Math.round(r.cloud_cover)}%`,
      r.cloud_cover == null ? "Forecast unavailable" : "Average, 8 pm–4 am"],
    ["Haze", r.haze ? capitalize(r.haze.rating) : "Unknown", hazeDetail(r.haze)],
    ["Sky darkness", r.sky_darkness ? `Bortle ${r.sky_darkness.bortle}` : "Unknown",
      r.sky_darkness ? `${r.sky_darkness.label} · ${darknessSource(r.sky_darkness.source)}`
                     : "Pick it under Sky darkness"],
    ["Moon", moon ? `${Math.round(moon.illumination * 100)}% lit` : "—",
      moon ? `Up ${Math.round(moon.fraction_of_dark_time_up * 100)}% of dark hours` : ""],
  ];
  $("stats").innerHTML = tiles.map(([k, v, s]) => `
    <div class="stat">
      <div class="k">${k}</div>
      <div class="v">${escapeHtml(v || "—")}</div>
      <div class="s">${escapeHtml(s)}</div>
    </div>`).join("");
}

// The small line under the Haze tile: a live station reading, or the forecast.
function hazeDetail(haze) {
  if (!haze) return "Forecast unavailable";
  if (haze.measured) {
    return `Live: PM2.5 ${haze.pm2_5} µg/m³ at ${haze.live.station} (${haze.live.measured_at})`;
  }
  const parts = [];
  if (haze.aerosol_optical_depth != null) parts.push(`Smoke & dust level ${haze.aerosol_optical_depth}`);
  if (haze.pm2_5 != null) parts.push(`PM2.5 ${haze.pm2_5}`);
  return `Forecast: ${parts.join(" · ")}`;
}

function renderPlan(text) {
  $("plan").innerHTML = markdownToHtml(text || "");
}

// The AI writes simple Markdown: **bold**, *italic*, "- " bullet lists,
// "1. " numbered lists and "# " headings. This turns that into HTML.
// Everything is escaped first, so the AI's text can never inject real HTML.
function markdownToHtml(md) {
  const inline = (s) => escapeHtml(s)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\s][^*]*?)\*/g, "$1<em>$2</em>");
  let html = "", list = null, para = [];
  const flushPara = () => { if (para.length) html += `<p>${para.map(inline).join("<br>")}</p>`; para = []; };
  const closeList = () => { if (list) html += `</${list}>`; list = null; };

  for (const raw of md.split("\n")) {
    const line = raw.trim();
    let m;
    if (!line) { flushPara(); closeList(); }
    else if ((m = line.match(/^#{1,6}\s+(.*)$/))) { flushPara(); closeList(); html += `<h3>${inline(m[1])}</h3>`; }
    else if ((m = line.match(/^(?:[-*•]|(\d+)[.)])\s+(.*)$/))) {
      flushPara();
      const kind = m[1] ? "ol" : "ul";
      if (list !== kind) { closeList(); html += `<${kind}>`; list = kind; }
      html += `<li>${inline(m[2])}</li>`;
    } else { closeList(); para.push(line); }
  }
  flushPara(); closeList();
  return html;
}

// RAG: list where the notes came from (our notes, Wikipedia pages)
function renderSources(notes) {
  const seen = new Map();
  for (const n of notes) if (!seen.has(n.source)) seen.set(n.source, n.url);
  const box = $("sources");
  box.hidden = seen.size === 0;
  box.innerHTML = `<h3>Sources</h3><ul>${[...seen].map(([source, url]) =>
    `<li>${url ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(source)}</a>`
                : escapeHtml(source)}</li>`).join("")}</ul>`;
}

// A short "About" line for a target card: its Wikipedia summary if we have one,
// otherwise our "What you'll see" note. First sentence or two only.
function aboutText(id, notes) {
  const mine = notes.filter((n) => n.object_id === id);
  const note = mine.find((n) => n.topic === "About it") || mine.find((n) => n.topic === "What you'll see") || mine[0];
  if (!note) return "";
  const plain = note.text.replace(/\*\*/g, "").replace(/^- /gm, "").replace(/\s+/g, " ").trim();
  const sentences = plain.match(/[^.!?]+[.!?]+/g) || [plain];
  let out = "";
  for (const s of sentences) { if ((out + s).length > 170 && out) break; out += s; }
  return out.trim();
}

function renderTargets(targets, askedFor, notes = []) {
  const box = $("targets");
  if (!targets.length) {
    box.innerHTML = `<p class="empty">${askedFor
      ? `${escapeHtml(askedFor)} doesn't get high enough in the dark sky that night.`
      : "Nothing in the catalog is high and bright enough for your equipment that night (haze can dim things a lot)."}</p>`;
    return;
  }
  box.innerHTML = targets.map((t) => `
    <div class="target">
      <div class="name"><span class="badge">${targets.indexOf(t) + 1}</span>${escapeHtml(t.name)}</div>
      <div class="kind">${escapeHtml(t.id)} · ${escapeHtml(t.kind)}</div>
      ${aboutText(t.id, notes) ? `<p class="about">${escapeHtml(aboutText(t.id, notes))}</p>` : ""}
      <div class="when">Best at <b>${t.peak_time}</b>, look <b>${t.direction_at_peak}</b></div>
      <div class="meter" role="img" aria-label="${t.peak_altitude_deg} degrees above the horizon">
        <span style="width:${Math.min(100, (t.peak_altitude_deg / 90) * 100)}%"></span>
      </div>
      <div class="meta">${t.peak_altitude_deg}° up · above 20° for ${t.hours_above_min_alt} h · magnitude ${t.magnitude}</div>
      ${t.too_faint_tonight ? `<div class="faint">Too faint to see through tonight's haze</div>` : ""}
    </div>`).join("");
}

// ---------- The sky map (an SVG drawn by hand) ----------
// Picture the sky as a dome seen from above: the middle is straight overhead
// (90° up), the outer circle is the horizon (0°), and north is at the top.

function renderSkyMap(targets) {
  const box = $("skymap");
  const size = 320, c = size / 2, R = 132; // center and horizon radius
  const NS = "http://www.w3.org/2000/svg";

  // Turn (altitude, azimuth) into x, y on the drawing
  const place = (alt, az) => {
    const r = (R * (90 - alt)) / 90;
    const a = (az * Math.PI) / 180;
    return [c + r * Math.sin(a), c - r * Math.cos(a)];
  };

  let svg = `<svg viewBox="0 0 ${size} ${size}" xmlns="${NS}" role="img"
    aria-label="Sky map showing where each target is at its highest">`;
  svg += `<circle class="horizon" cx="${c}" cy="${c}" r="${R}"/>`;
  [30, 60].forEach((alt) => {
    const r = (R * (90 - alt)) / 90;
    svg += `<circle class="ring" cx="${c}" cy="${c}" r="${r}"/>`;
    svg += `<text class="ring-label" x="${c + 3}" y="${c - r - 3}">${alt}°</text>`;
  });
  svg += `<line class="axis" x1="${c}" y1="${c - R}" x2="${c}" y2="${c + R}"/>
          <line class="axis" x1="${c - R}" y1="${c}" x2="${c + R}" y2="${c}"/>`;
  svg += `<text class="compass" x="${c}" y="${c - R - 8}" text-anchor="middle">N</text>
          <text class="compass" x="${c}" y="${c + R + 19}" text-anchor="middle">S</text>
          <text class="compass" x="${c + R + 8}" y="${c + 4}">E</text>
          <text class="compass" x="${c - R - 8}" y="${c + 4}" text-anchor="end">W</text>`;

  // Each target is a numbered dot. The numbers match the key under the map
  // and the badges on the target cards, so names never pile up on each other.
  const points = targets.map((t) => place(t.peak_altitude_deg, t.azimuth_at_peak_deg ?? 0));
  spreadOut(points, 21);
  points.forEach(([x, y], i) => {
    const t = targets[i];
    svg += `<g>
      <circle class="hit" data-i="${i}" cx="${x}" cy="${y}" r="15" tabindex="0">
        <title>${i + 1}. ${escapeHtml(t.name)}: ${t.peak_altitude_deg}° up, ${t.direction_at_peak}, at ${t.peak_time}</title>
      </circle>
      <circle class="dot" cx="${x}" cy="${y}" r="9"/>
      <text class="num" x="${x}" y="${y + 3.5}" text-anchor="middle">${i + 1}</text>
    </g>`;
  });
  $("skykey").innerHTML = targets.map((t, i) =>
    `<li><span class="badge">${i + 1}</span>${escapeHtml(t.name)}</li>`).join("");
  svg += `</svg><div class="tooltip" hidden></div>`;
  box.innerHTML = svg;

  if (!targets.length) {
    box.insertAdjacentHTML("beforeend", `<p class="empty" style="text-align:center">No targets to plot.</p>`);
    return;
  }

  // Hover (or keyboard focus) on a dot shows a tooltip
  const tip = box.querySelector(".tooltip");
  const show = (el) => {
    const t = targets[Number(el.dataset.i)];
    const scale = box.querySelector("svg").clientWidth / size;
    tip.innerHTML = `<b>${escapeHtml(t.name)}</b><br>${t.peak_altitude_deg}° up, look ${t.direction_at_peak}<br>Best at ${t.peak_time}`;
    tip.style.left = `${el.cx.baseVal.value * scale}px`;
    tip.style.top = `${el.cy.baseVal.value * scale}px`;
    tip.hidden = false;
  };
  box.querySelectorAll(".hit").forEach((el) => {
    el.addEventListener("mouseenter", () => show(el));
    el.addEventListener("focus", () => show(el));
    el.addEventListener("mouseleave", () => (tip.hidden = true));
    el.addEventListener("blur", () => (tip.hidden = true));
  });
}

// Gently push apart dots that would overlap (targets close together in the sky).
// Each round, any two dots closer than minGap are nudged away from each other.
function spreadOut(points, minGap) {
  for (let round = 0; round < 40; round++) {
    let moved = false;
    for (let i = 0; i < points.length; i++) {
      for (let j = i + 1; j < points.length; j++) {
        const dx = points[j][0] - points[i][0], dy = points[j][1] - points[i][1];
        const dist = Math.hypot(dx, dy);
        if (dist >= minGap) continue;
        const push = (minGap - dist) / 2;
        const ux = dist ? dx / dist : 1, uy = dist ? dy / dist : 0;
        points[i][0] -= ux * push; points[i][1] -= uy * push;
        points[j][0] += ux * push; points[j][1] += uy * push;
        moved = true;
      }
    }
    if (!moved) break;
  }
}

// ---------- Small helpers ----------

function darknessSource(source) {
  return { "your choice": "your choice",
           "satellite light-pollution map": "from satellite map",
           "rough guess from population": "guessed from town size" }[source] || source;
}

function capitalize(text) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function formatDate(iso) {
  if (!iso) return "";
  const d = new Date(`${iso}T12:00:00`);
  return d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
}

// Stops text from being treated as HTML (so a place name can't break the page)
function escapeHtml(text) {
  return String(text ?? "").replace(/[&<>"']/g, (ch) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]);
}
