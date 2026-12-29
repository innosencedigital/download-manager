"use strict";
const token = location.hash.slice(1);
const $ = id => document.getElementById(id);
let state = null, view = "all", hist = [], histKey = "", lastFinished = null, toastTimer, settingsLoaded = false;

async function api(path, body) {
  const res = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    headers: { "X-Haul-Token": token, "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error);
  return data;
}
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 5000);
}
async function act(path, body = {}) {
  try { const r = await api(path, body); await refresh(); return r; }
  catch (e) { toast(e.message || "Something went wrong."); }
}

// ---- wording

function size(n) {
  if (n == null) return "unknown size";
  const u = ["bytes", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1000 && i < 4) { n /= 1000; i++; }
  return (i ? n.toFixed(n < 100 ? 1 : 0) : n) + " " + u[i];
}
function span(s) {
  if (s < 60) return Math.max(1, Math.round(s)) + " sec";
  if (s < 3600) return Math.round(s / 60) + " min";
  const h = Math.floor(s / 3600), m = Math.round(s % 3600 / 60);
  return h + " hr" + (m ? " " + m + " min" : "");
}
const when = t => new Date(t * 1000).toLocaleString("en-GB",
  { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function facts(d) {
  const amount = d.size ? size(d.done) + " of " + size(d.size)
    : d.done ? size(d.done) + " so far" : "";
  const pct = d.size ? Math.floor(d.done / d.size * 100) + "%" : "";
  switch (d.status) {
    case "downloading": {
      if (!d.known) return ["Connecting", d.error];
      const left = d.size && d.speed > 0 ? span((d.size - d.done) / d.speed) + " left" : "";
      const c = d.connections;
      return [pct || "Downloading", amount, size(Math.round(d.speed)) + "/s", left,
        c + (c === 1 ? " connection" : " connections"),
        d.error && "Reconnecting", !d.resumable && "Pausing will start this file again from zero"];
    }
    case "stopped":
    case "paused": return [d.status === "paused" ? "Paused" : "Stopped", pct, amount,
      d.known && !d.resumable && "This server can't resume, so it will start again from zero"];
    case "scheduled": return ["Starts " + when(d.start_at), amount];
    case "retrying": return ["Connection lost, trying again at " + when(d.retry_at), pct, amount];
    case "error": return [d.error, pct, amount];
    default: return ["Waiting for a free slot", pct, amount];
  }
}

// ---- downloads list, updated in place so menus and focus survive each refresh

function button(label, fn) {
  const b = document.createElement("button");
  b.type = "button"; b.textContent = label; b.onclick = fn;
  return b;
}
function sync(ul, items, make, update) {
  const seen = new Set(items.map(i => i.id));
  for (const li of [...ul.children]) if (!seen.has(li.dataset.id)) li.remove();
  items.forEach((item, n) => {
    let li = [...ul.children].find(x => x.dataset.id === item.id);
    if (!li) { li = make(item); li.dataset.id = item.id; }
    if (ul.children[n] !== li) ul.insertBefore(li, ul.children[n] || null);
    update(li, item);
  });
}
function setText(el, parts) {
  const text = parts.filter(Boolean);
  while (el.children.length > text.length) el.lastChild.remove();
  text.forEach((t, i) => {
    const s = el.children[i] || el.appendChild(document.createElement("span"));
    if (s.textContent !== t) s.textContent = t;
    s.className = i ? "" : "lead";
  });
}
function row(tag) {
  const li = document.createElement("li");
  for (const c of tag) {
    const d = li.appendChild(document.createElement("div"));
    d.className = c;
  }
  return li;
}
function makeDownload(d) {
  const li = row(["name", "acts", "map", "meta"]);
  const acts = li.children[1], go = v => () => act(`item/${d.id}/${v}`);
  const pr = document.createElement("select");
  pr.setAttribute("aria-label", "Priority");
  ["High", "Normal", "Low"].forEach((t, i) => pr.add(new Option(t + " priority", i)));
  pr.onchange = () => act(`item/${d.id}/priority`, { value: +pr.value });
  li.parts = {
    pr, pause: button("Pause", go("pause")), resume: button("Resume", go("resume")),
    restart: button("Restart", go("restart")), stop: button("Stop", go("stop")), del: deleteButton(d),
  };
  acts.append(...Object.values(li.parts));
  li.children[2].setAttribute("role", "progressbar");
  return li;
}
function updateDownload(li, d) {
  li.className = "row " + d.status;
  const [name, map, meta] = ["name", "map", "meta"].map(c => li.querySelector("." + c)), p = li.parts;
  name.textContent = d.name; name.title = d.url;
  if (document.activeElement !== p.pr) p.pr.value = d.priority;
  const running = d.status === "downloading";
  p.stop.hidden = d.status === "stopped";
  p.pause.hidden = !(running || d.status === "queued" || d.status === "retrying");
  p.resume.hidden = running || d.status === "queued";
  p.resume.textContent = { scheduled: "Start now", retrying: "Try now", error: "Try again" }[d.status] || "Resume";
  p.restart.hidden = d.status !== "error";
  setText(meta, facts(d));

  map.classList.toggle("unknown", running && !d.size);
  const pct = d.size ? Math.floor(d.done / d.size * 100) : null;
  map.setAttribute("aria-label", "Progress of " + d.name);
  if (pct == null) map.removeAttribute("aria-valuenow"); else map.setAttribute("aria-valuenow", pct);
  const segs = d.size ? d.segments.filter(s => s[1] > s[0]) : [];
  while (map.children.length > segs.length) map.lastChild.remove();
  segs.forEach((s, i) => {
    const el = map.children[i] || map.appendChild(document.createElement("i"));
    el.style.left = s[0] / d.size * 100 + "%";
    el.style.width = (s[1] - s[0]) / d.size * 100 + "%";
    el.className = s[1] >= s[2] ? "full" : "";
  });
}

// Delete asks in place: the row's buttons are swapped for the choices.
function deleteButton(d, fileGone) {
  return button("Delete", e => {
    const acts = e.target.parentNode, ask = document.createElement("div");
    ask.className = "acts";
    const back = () => { ask.remove(); acts.hidden = false; };
    const del = bin_file => async () => { if (!await act(`item/${d.id}/delete`, { bin_file })) back(); };
    if (!fileGone) ask.append("Delete this download and its progress?", button("Delete", del(false)));
    else if (fileGone()) ask.append("Remove from the list?", button("Remove", del(false)));
    else ask.append(button("Remove from list, keep file", del(false)), button("Move file to Bin", del(true)));
    ask.append(button("Keep", back));
    acts.hidden = true;
    acts.after(ask);
    ask.querySelector("button").focus();
  });
}

// ---- history

function makeHistory(h) {
  const li = row(["name", "acts", "meta"]);
  const go = v => () => act(`item/${h.id}/${v}`);
  li.className = "row";
  li.parts = {
    open: button("Open", go("open")), reveal: button("Show in Finder", go("reveal")),
    again: button("Download again", () => act(`item/${h.id}/again`)),
    del: deleteButton(h, () => li.parts.open.hidden),
  };
  li.children[1].append(...Object.values(li.parts));
  return li;
}
function updateHistory(li, h) {
  const [name, meta] = ["name", "meta"].map(c => li.querySelector("." + c)), p = li.parts;
  name.textContent = h.name; name.title = h.url;
  p.open.hidden = p.reveal.hidden = !h.exists;
  p.again.hidden = h.exists;
  const pace = h.seconds >= 1 ? "took " + span(h.seconds) + ", average " + size(Math.round(h.size / h.seconds)) + "/s" : "";
  setText(meta, ["Finished " + when(h.finished_at), size(h.size), pace, new URL(h.url).hostname,
    !h.exists && "File moved or deleted"]);
}
function draw() {
  const q = $("search").value.toLowerCase().trim();
  const match = d => d.name.toLowerCase().includes(q) || d.url.toLowerCase().includes(q);
  const searching = view !== "active" && q;
  const active = view === "history" ? [] : searching ? state.items.filter(match) : state.items;
  const done = view === "active" ? [] : searching ? hist.filter(match) : hist;
  sync($("list"), active, makeDownload, updateDownload);
  sync($("hist"), done, makeHistory, updateHistory);
  document.querySelector(".bar").hidden = view === "active";
  $("clear").disabled = !hist.length;
  $("empty").hidden = active.length + done.length > 0;
  const [h, p] = searching ? ["No matches", "Nothing in this list matches that search."]
    : view === "history" ? ["No history yet", "Finished downloads are listed here."]
    : ["Nothing downloading", "Paste a link above, or set up the browser extension in Settings to send downloads here."];
  $("empty").children[0].textContent = h;
  $("empty").children[1].textContent = p;
}

// ---- refresh

async function refresh() {
  state = await api("state");
  const s = state.settings;
  const key = state.history_count + "/" + state.last_finished + "/" + Math.floor(Date.now() / 5000);
  if (key !== histKey && view !== "active") { hist = await api("history"); histKey = key; }
  draw();
  $("n-all").textContent = state.items.length + state.history_count || "";
  $("n-active").textContent = state.items.length || "";
  $("n-history").textContent = state.history_count || "";
  $("parallel").textContent = s.max_parallel;
  $("less").disabled = s.max_parallel <= 1;
  $("plus").disabled = s.max_parallel >= 10;
  const wait = state.items.filter(i => ["queued", "scheduled", "retrying"].includes(i.status)).length;
  $("total").textContent = state.running
    ? size(Math.round(state.speed)) + "/s, " + state.running + " downloading" + (wait ? ", " + wait + " waiting" : "")
    : wait ? wait + " waiting" : "Idle";
  $("pause-all").disabled = !state.items.some(i => ["downloading", "queued", "retrying"].includes(i.status));
  $("resume-all").disabled = !state.items.some(i => i.status === "paused");
  if (!$("conns").value) $("conns").value = s.connections;
  $("folder").placeholder = s.folder;
  if (!settingsLoaded) fillSettings();
  if (lastFinished !== null && state.last_finished > lastFinished) {
    toast("Download finished.");
  }
  lastFinished = state.last_finished;
}
function fillSettings() {
  const s = state.settings;
  $("s-folder").value = s.folder; $("s-parallel").value = s.max_parallel;
  $("s-conns").value = s.connections; $("s-limit").value = +(s.speed_limit_kb * 1024 / 1e6).toFixed(2);
  settingsLoaded = true;
}
function show(name) {
  view = name;
  for (const v of ["all", "active", "history", "settings"]) $("tab-" + v).setAttribute("aria-selected", v === name);
  $("settings").hidden = name !== "settings";
  $("downloads").hidden = name === "settings";
  if (!state) return;
  if (name === "settings") fillSettings(); else { draw(); refresh(); }
}

// ---- events

for (const v of ["all", "active", "history", "settings"]) $("tab-" + v).onclick = () => show(v);
$("more").onclick = () => {
  const open = $("options").hidden;
  $("options").hidden = !open;
  $("more").setAttribute("aria-expanded", open);
};
const grow = () => { const t = $("urls"); t.style.height = "34px"; if (t.scrollHeight > 36) t.style.height = t.scrollHeight + 2 + "px"; };
$("urls").oninput = grow;
$("urls").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("add").requestSubmit(); } };
$("add").onsubmit = async e => {
  e.preventDefault();
  const start = $("start").value ? new Date($("start").value).getTime() / 1000 : null;
  const opts = !$("options").hidden;
  const r = await act("add", {
    urls: $("urls").value.split(/\s+/),
    ...(opts && { start_at: start, priority: +$("priority").value, connections: +$("conns").value || null, folder: $("folder").value }),
  });
  if (r) { $("urls").value = ""; $("start").value = ""; grow(); if (view !== "active") show("all"); }
};
const parallel = by => act("settings", { max_parallel: state.settings.max_parallel + by });
$("less").onclick = () => parallel(-1);
$("plus").onclick = () => parallel(1);
$("pause-all").onclick = () => act("pause_all");
$("resume-all").onclick = () => act("resume_all");
$("search").oninput = draw;

let armed;
$("clear").onclick = async () => {           // second click confirms
  if (!armed) {
    $("clear").textContent = "Clear finished entries? Files are kept";
    armed = setTimeout(() => { armed = null; $("clear").textContent = "Clear history"; }, 4000);
    return;
  }
  clearTimeout(armed); armed = null; $("clear").textContent = "Clear history";
  await act("history/clear");
};
async function saveSetting(key, value) {
  if (await act("settings", { [key]: value })) toast("Saved.");
  fillSettings();
}
$("s-folder").onchange = e => saveSetting("folder", e.target.value);
$("s-parallel").onchange = e => saveSetting("max_parallel", +e.target.value || 1);
$("s-conns").onchange = async e => { await saveSetting("connections", +e.target.value || 1); $("conns").value = state.settings.connections; };
$("s-limit").onchange = e => saveSetting("speed_limit_kb", Math.round(+e.target.value * 1e6 / 1024));
$("choose").onclick = async () => {
  const r = await act("choose_folder");
  if (r && r.folder) saveSetting("folder", r.folder);
};
$("ext").onclick = () => act("reveal_extension");

(async function loop() {
  try { await refresh(); }
  catch { $("total").textContent = "Haul isn't responding. Quit it and open it again."; }
  setTimeout(loop, 500);
})();
