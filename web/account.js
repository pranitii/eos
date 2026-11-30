// Optional sign-in, and "a clear night is coming" notifications.
// Loaded after home.js, and uses its saved settings and screens.
let user = null, syncProblem = false, syncTimer, accountMode = "signin", deleting = false;
let googleReady = false, byGoogle = false; // is Google sign-in set up, and did this user use it?
const SYNCED = ["places", "current", "gear", "until", "h24", "night"];
const syncedPart = () => Object.fromEntries(SYNCED.map((k) => [k, saved[k]]));

async function api(path, method = "GET", body) {
  const r = await fetch(`/api/account/${path}`, { method,
    headers: body ? { "Content-Type": "application/json" } : {}, body: body && JSON.stringify(body) });
  const result = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(typeof result.detail === "string" ? result.detail : "Please check what you typed."), { status: r.status });
  return result;
}

// ---------- Keeping the account up to date ----------
const saveHere = save;
save = function () {
  saveHere();
  if (!user) return;
  clearTimeout(syncTimer);
  syncTimer = setTimeout(sync, 500);
};
async function sync() {
  clearTimeout(syncTimer);
  syncTimer = null;
  try { await api("data", "PUT", syncedPart()); syncProblem = false; return true; }
  catch (e) {
    if (e.status === 401) user = null;
    syncProblem = true;
    toast(user ? "Saved here, but not to your account. Check your connection." : "You've been signed out. Please sign in again.");
    return false;
  }
}
const samePlace = (a, b) => Math.abs(a.lat - b.lat) < 0.001 && Math.abs(a.lon - b.lon) < 0.001;
function takeAccountData(remote, keepLocal) {
  if (!remote || !remote.places.length) return;
  const extra = keepLocal ? saved.places.filter((p) => !remote.places.some((q) => samePlace(p, q))) : [];
  Object.assign(saved, remote, { places: [...remote.places, ...extra].slice(0, 50) });
  if (!saved.places[saved.current]) saved.current = 0;
  forget();
  saveHere();
}
function clearBrowser() {
  clearTimeout(syncTimer);
  saved = { ...DEFAULTS, places: [] };
  user = null;
  byGoogle = false;
  syncProblem = deleting = false;
  forget();
  saveHere();
}

// ---------- Screens ----------
let askFirst = false; // true = this sign-in was opened from the first screen
let skipped = false;  // "Continue without signing in" counts until the tab is closed
try { skipped = sessionStorage.getItem("eos-skip") === "1"; } catch { /* storage blocked: ask each time */ }
const startScreen = () => saved.places.length ? "tonight" : "welcome";
SCREENS.start = () => `<div class="welcome"><p class="muted">Eos</p><h1>Is tonight worth going out?</h1>
  <p class="muted">Sign in to keep your places and settings in your account.</p>
  <div class="start-choices"><button class="btn" data-do="account" data-v="signup">Create an account</button>
  <button class="btn ghost" data-do="account" data-v="signin">I already have an account</button>
  ${googleReady ? `<a class="btn ghost" href="/api/account/google/start">Continue with Google</a>` : ""}
  <button class="link" data-do="skip-signin">Continue without signing in</button></div></div>`;
SCREENS.account = () => `${backBtn(askFirst ? "start" : saved.places.length ? "settings" : "welcome")}
  <h1>${accountMode === "signin" ? "Sign in" : "Create an account"}</h1>
  <p class="muted">Optional. It keeps your places and settings in your account.</p>
  ${googleReady ? `<a class="btn ghost" href="/api/account/google/start">Sign in with Google</a><p class="muted center">or use a username</p>` : ""}
  <form id="account-form" novalidate>
    <label class="label" for="username">Username</label><input type="text" id="username" autocomplete="username" autocapitalize="none" maxlength="30">
    <label class="label" for="password">Password</label><input type="password" id="password" autocomplete="${accountMode === "signin" ? "current-password" : "new-password"}" maxlength="200">
    ${accountMode === "signup" ? `<p class="small">Username: 3–30 letters, numbers, dots, dashes or underscores. Password: at least 8 characters. Pick one you don't use anywhere else. It can't be reset if you forget it.</p>` : ""}
    <p class="stay" id="account-error" role="alert"></p>
    <button class="btn" type="submit">${accountMode === "signin" ? "Sign in" : "Create account"}</button>
  </form>
  <button class="link" data-do="account-mode">${accountMode === "signin" ? "New here? Create an account" : "Already have an account? Sign in"}</button>`;

const accountSection = () => `<div class="label">Account</div>${user
  ? `<div class="notice">Signed in${byGoogle ? " with Google" : ""} as <b>${esc(user)}</b><br><small>${syncProblem ? "Your last change isn't in your account yet." : "Your places and settings are saved to your account."}</small>
      <button class="btn ghost" data-do="signout">Sign out</button>
      ${deleting ? `<form id="delete-form"><label class="label" for="delete-password">Type ${byGoogle ? "DELETE" : "your password"} to delete the account for good</label><input type="${byGoogle ? "text" : "password"}" id="delete-password" autocomplete="${byGoogle ? "off" : "current-password"}"><p class="stay" id="account-error" role="alert"></p><button class="btn ghost" type="submit">Delete my account</button></form>`
        : `<button class="link" data-do="ask-delete">Delete my account</button>`}</div>`
  : `<button class="btn ghost" data-do="account" data-v="signin">Sign in or create an account</button>`}`;

const canNotify = "Notification" in window && "serviceWorker" in navigator;
const notifyOn = () => Boolean(saved.notify) && canNotify && Notification.permission === "granted";
const notifySection = () => {
  const blocked = canNotify && Notification.permission === "denied";
  return `<div class="label">Tell me about clear nights</div>${!canNotify ? `<p class="small">This browser can't show notifications.</p>`
    : `<div class="seg"><button data-do="notify" data-v="on" ${pressed(notifyOn())}>On</button><button data-do="notify" data-v="off" ${pressed(!notifyOn())}>Off</button></div>
      <p class="small">${blocked ? "Notifications are blocked. Click the icon left of the web address and allow them, then try again."
        : "Eos checks all your places every hour and tells you about “Go” nights in the next 3 nights. It must be open in a browser tab."}</p>
      ${notifyOn() ? `<button class="btn ghost" data-do="notify-test">Send a test notification</button>` : ""}`}`;
};

const plainSettings = SCREENS.settings;
SCREENS.settings = () => plainSettings()
  .replace(`<div class="label">My equipment</div>`, () => accountSection() + notifySection() + `<div class="label">My equipment</div>`)
  .replace("are saved only in this browser.", user ? "are saved in this browser and in your account on this Eos server." : "are saved only in this browser.");
const plainWelcome = SCREENS.welcome;
SCREENS.welcome = () => plainWelcome().replace(/<\/div>$/, `<button class="btn ghost" data-do="account" data-v="signin">I have an account</button></div>`);

// ---------- Buttons and forms ----------
Object.assign(DO, {
  account(mode) { accountMode = mode; askFirst = screen === "start"; go("account"); },
  "skip-signin"() {
    skipped = true;
    try { sessionStorage.setItem("eos-skip", "1"); } catch { /* storage blocked */ }
    askFirst = false;
    go(startScreen());
  },
  "account-mode"() { accountMode = accountMode === "signin" ? "signup" : "signin"; render(); $("username").focus(); },
  "ask-delete"() { deleting = true; renderInPlace(); $("delete-password").focus(); },
  async signout() {
    if (syncTimer || syncProblem) if (!(await sync()) && !confirm("Your latest changes couldn't be saved to your account. Sign out and lose them?")) return;
    try { await api("signout", "POST"); } catch { return toast("Couldn't sign out. Check your connection and try again."); }
    clearBrowser(); // so the next person on this computer doesn't see your places
    go("start");
    toast("You're signed out.");
  },
  async notify(v) {
    if (v === "off") saved.notify = false;
    else {
      const answer = await Notification.requestPermission();
      saved.notify = answer === "granted";
      if (!saved.notify) toast("The browser didn't allow notifications.");
    }
    saveHere();
    if (screen === "settings") renderInPlace();
    if (notifyOn()) checkNights();
  },
  async "notify-test"() {
    const ok = await show("Eos test", "Notifications work. You'll hear about clear nights here.", "eos-test");
    toast(ok ? "Sent. Look for it in the corner of your screen." : "The browser couldn't show it.");
  },
});
const plainReset = DO.reset;
DO.reset = () => user ? toast("Sign out first, so your account isn't erased too.") : plainReset();

document.addEventListener("submit", async (e) => {
  if (!["account-form", "delete-form"].includes(e.target.id)) return;
  e.preventDefault();
  const button = e.target.querySelector("[type=submit]"), error = $("account-error");
  if (button.disabled) return;
  button.disabled = true;
  error.textContent = "";
  try {
    if (e.target.id === "delete-form") {
      await api("delete", "POST", { password: $("delete-password").value });
      clearBrowser();
      go("start");
      toast("Your account is deleted.");
      return;
    }
    const body = { username: $("username").value.trim(), password: $("password").value };
    if (!/^[A-Za-z0-9_.-]{3,30}$/.test(body.username)) throw new Error("The username needs 3–30 letters, numbers, dots, dashes or underscores.");
    if (body.password.length < 8) throw new Error("The password needs at least 8 characters.");
    const result = await api(accountMode, "POST", body);
    user = result.username;
    byGoogle = false;
    takeAccountData(result.data, true);
    if (saved.places.length) await sync();
    go(saved.places.length ? "tonight" : "place1");
    toast(`Signed in as ${user}.`);
  } catch (err) {
    error.textContent = err.status || !/fetch/i.test(err.message) ? err.message : "Couldn't reach Eos. Is it running?";
    button.disabled = false;
  }
});

// ---------- Notifications ----------
async function show(title, body, tag) {
  try {
    const worker = await navigator.serviceWorker.register("/sw.js");
    await navigator.serviceWorker.ready;
    await worker.showNotification(title, { body, tag });
    return true;
  } catch { return false; }
}

let checking = false;
async function checkNights() {
  if (!notifyOn() || checking) return;
  checking = true;
  try {
    const today = new Date(Date.now() - 2 * 864e5).toISOString().slice(0, 10);
    const told = (saved.told || []).filter((t) => t.slice(0, 10) >= today); // forget old nights
    for (const p of saved.places) {
      try {
        const r = await fetch("/api/tonight", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ lat: p.lat, lon: p.lon, timezone: p.timezone || null, population: p.population || null, equipment: saved.gear, until: saved.until }) });
        if (!r.ok) continue;
        const nights = (await r.json()).nights.slice(0, 3);
        const n = nights.find((x) => x.verdict === "go");
        if (!n) continue;
        const key = `${n.date} ${p.lat},${p.lon}`;
        if (told.includes(key)) continue; // one message per night and place
        const when = n === nights[0] ? "Tonight" : longDay(n.date);
        if (await show(`${when} is a Go at ${p.label}`, `${n.reason} Best time: ${clockText(n.best[0])} to ${clockText(n.best[1])}.`, key)) told.push(key);
      } catch { /* no internet: try again next hour */ }
    }
    saved.told = told;
    saveHere();
  } finally { checking = false; }
}

// Every hour: look for clear nights, and refresh an old forecast (so "tonight" is never yesterday).
let loadedAt = Date.now();
const plainLoad = load;
load = DO.reload = function () { loadedAt = Date.now(); return plainLoad(); };
function hourly() {
  checkNights();
  if (Date.now() - loadedAt > 35e5) {
    if (screen === "tonight") load();
    else if (screen !== "find" && screen !== "week") forget();
  }
}
setInterval(hourly, 36e5);
document.addEventListener("visibilitychange", () => { if (!document.hidden && Date.now() - loadedAt > 35e5) hourly(); });

(async () => {
  const openedOn = screen;
  const back = new URLSearchParams(location.search).get("google"); // just back from Google?
  if (back) history.replaceState(null, "", "/");
  try {
    const result = await api("me");
    user = result.username;
    googleReady = Boolean(result.google);
    byGoogle = Boolean(result.by_google);
    if (back === "ok" && user) {
      takeAccountData(result.data, true);
      if (saved.places.length) await sync();
      go(saved.places.length ? "tonight" : "place1");
      toast(`Signed in as ${user}.`);
    } else if (back) {
      accountMode = "signin";
      askFirst = !skipped;
      go("account");
      $("account-error").textContent = { cancelled: "Google sign-in was cancelled.", off: "Google sign-in isn't set up on this Eos." }[back] || "Google sign-in didn't work. Please try again.";
    } else if (user) {
      takeAccountData(result.data, false);
      if (screen === "welcome" && saved.places.length) go("tonight");
      else if (screen === "tonight") load();
      else render();
    } else if (!skipped && screen === openedOn) { // signed out: ask first, unless they've already tapped something
      go("start");
    }
  } catch { /* not reachable: carry on without the account */ }
  // These were first drawn before this file had added its parts to them
  if (screen === "welcome" || screen === "settings") renderInPlace();
  checkNights();
})();
