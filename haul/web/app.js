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
// Only touch a label when it changes. Rewriting the text under a pressed mouse
// button makes WebKit (Safari's engine, and Haul's window) drop the click.
function put(el, text) {
  text = String(text);
  if (el.textContent !== text) el.textContent = text;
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
function elapsed(s) {
  s = Math.round(s);
  if (s < 60) return s + " sec";
  if (s < 3600) return Math.floor(s / 60) + " min " + s % 60 + " sec";
  return Math.floor(s / 3600) + " hr " + Math.floor(s % 3600 / 60) + " min";
}
const when = t => new Date(t * 1000).toLocaleString("en-GB",
  { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function facts(d) {
  const spent = d.seconds >= 1 ? elapsed(d.seconds) + " elapsed" : "";
  const amount = d.size ? size(d.done) + " of " + size(d.size)
    : d.done ? size(d.done) + " so far" : "";
  const pct = d.size ? Math.floor(d.done / d.size * 100) + "%" : "";
  const held = d.parts.filter(p => p.state === "paused").length;
  const parked = held && held + (held === 1 ? " part paused" : " parts paused");
  switch (d.status) {
    case "downloading": {
      if (!d.known) return ["Connecting", d.error];
      const left = d.size && d.speed > 0 ? span((d.size - d.done) / d.speed) + " left" : "";
      return [pct || "Downloading", amount, size(Math.round(d.speed)) + "/s", left, spent,
        d.connections < d.limit && d.connections + " of " + d.limit + " connected", parked, d.error && "Reconnecting", !d.resumable && "Pausing will start this file again from zero"];
    }
    case "stopped":
    case "paused": return [d.status === "paused" ? "Paused" : "Stopped", pct, amount, spent, parked,
      d.known && !d.resumable && "This server can't resume, so it will start again from zero"];
    case "scheduled": return ["Starts " + when(d.start_at), amount];
    case "retrying": return ["Connection lost, trying again at " + when(d.retry_at), pct, amount, spent];
    case "error": return [d.error, pct, amount, spent];
    default: return ["Waiting for a free slot", pct, amount, spent];
  }
}

// ---- downloads list, updated in place so menus and focus survive each refresh

const ICONS = {
  pause: "M8 5v14M16 5v14", play: "M7 4.5l12 7.5-12 7.5z", stop: "M6 6h12v12H6z",
  bin: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5", down: "M6 9l6 6 6-6",
  folder: "M3 6h6l2 2h10v11H3z", open: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  first: "M12 20V5M5 12l7-7 7 7",
  again: "M20 12a8 8 0 1 1-2.5-5.8M20 3v5h-5",
};
function icon(name) {
  const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.append(document.createElementNS(NS, "path"));
  svg.firstChild.setAttribute("d", ICONS[name]);
  return svg;
}
// iconOnly keeps the label for screen readers and as a tooltip.
function button(label, fn, iconName, iconOnly) {
  const b = document.createElement("button");
  b.type = "button"; b.onclick = fn;
  if (iconName) b.append(icon(iconName));
  if (iconOnly) { b.title = label; b.setAttribute("aria-label", label); b.className = "icon"; }
  else { b.label = b.appendChild(document.createElement("span")); b.label.textContent = label; }
  return b;
}
function tile(name) {
  const ext = (name.match(/\.([a-z0-9]{1,4})$/i) || [, "file"])[1];
  return ext.toUpperCase();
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
  const li = row(["tile", "name", "meta", "acts", "map", "foot", "parts"]);
  const find = c => li.querySelector("." + c), go = v => () => act(`item/${d.id}/${v}`);
  const pr = document.createElement("select");
  pr.setAttribute("aria-label", "Priority");
  ["High", "Normal", "Low"].forEach((t, i) => pr.add(new Option(t + " priority", i)));
  pr.onchange = () => act(`item/${d.id}/priority`, { value: +pr.value });
  const cn = document.createElement("select");
  cn.setAttribute("aria-label", "Connections");
  for (let n = 1; n <= 16; n++) cn.add(new Option(n + (n === 1 ? " connection" : " connections"), n));
  cn.onchange = () => act(`item/${d.id}/connections`, { value: +cn.value });
  li.parts = {
    resume: button("Resume", go("resume"), "play"), pause: button("Pause", go("pause"), "pause"),
    restart: button("Restart", go("restart"), "again"),
    stop: button("Stop", go("stop"), "stop", true), del: deleteButton(d),
  };
  find("acts").append(...Object.values(li.parts));
  Object.assign(li.parts, { pr, cn });
  const details = button("Show parts", () => {
    open.has(d.id) ? open.delete(d.id) : open.add(d.id);
    draw();
  }, "down");
  details.className = "link";
  const list = find("parts");
  list.id = "parts-" + d.id;
  details.setAttribute("aria-controls", list.id);
  list.append(document.createElement("ul"), document.createElement("p"));
  li.details = details;
  find("foot").append(details, cn, pr);
  find("map").setAttribute("role", "progressbar");
  return li;
}
function updateDownload(li, d) {
  li.className = "row " + d.status;
  const [name, map, meta] = ["name", "map", "meta"].map(c => li.querySelector("." + c)), p = li.parts;
  put(name, d.name); name.title = d.url;
  put(li.querySelector(".tile"), tile(d.name));
  if (document.activeElement !== p.pr) p.pr.value = d.priority;
  if (document.activeElement !== p.cn) p.cn.value = d.max_connections;
  p.cn.hidden = d.known && !d.resumable;
  const running = d.status === "downloading";
  p.stop.hidden = d.status === "stopped";
  p.pause.hidden = !(running || d.status === "queued" || d.status === "retrying");
  p.resume.hidden = running || d.status === "queued";
  put(p.resume.label, { scheduled: "Start now", retrying: "Try now", error: "Try again" }[d.status] || "Resume");
  p.restart.hidden = d.status !== "error";
  setText(meta, facts(d));

  map.classList.toggle("unknown", running && !d.size);
  const pct = d.size ? Math.floor(d.done / d.size * 100) : null;
  map.setAttribute("aria-label", "Progress of " + d.name);
  if (pct == null) map.removeAttribute("aria-valuenow"); else map.setAttribute("aria-valuenow", pct);
  const segs = d.size ? d.parts.filter(s => s.pos > s.start) : [];
  while (map.children.length > segs.length) map.lastChild.remove();
  segs.forEach((s, i) => {
    const el = map.children[i] || map.appendChild(document.createElement("i"));
    el.style.left = s.start / d.size * 100 + "%";
    el.style.width = (s.pos - s.start) / d.size * 100 + "%";
    el.className = s.state === "done" ? "full" : "";
  });
  updateParts(li, d);
}

// ---- the parts of one download

const open = new Set();
function updateParts(li, d) {
  const box = li.querySelector(".parts"), shown = open.has(d.id) && d.parts.length > 0;
  const failed = d.parts.filter(p => p.state === "failed").length;
  li.details.hidden = !d.parts.length;
  put(li.details.label, (shown ? "Hide parts" : "Show parts") + (failed ? ` (${failed} failed)` : ""));
  li.details.classList.toggle("alert", failed > 0);
  li.details.setAttribute("aria-expanded", shown);
  box.hidden = !shown;
  if (!shown) return;
  const busy = d.parts.filter(p => p.state !== "done"), done = d.parts.filter(p => p.state === "done");
  sync(box.children[0], busy.map(p => ({ ...p, id: String(p.n), of: d })), makePart, updatePart);
  const got = done.reduce((sum, p) => sum + p.pos - p.start, 0);
  put(box.children[1], done.length ? `${done.length} ${done.length === 1 ? "part" : "parts"} finished, ${size(got)}` : "");
}
function makePart(p) {
  const li = row(["label", "map", "amount", "pace", "note"]);
  li.children[1].append(document.createElement("i"));
  li.retry = button("Retry", () => act(`item/${p.of.id}/retry_part`, { part: p.n }), "again");
  const set = change => () => act(`item/${p.of.id}/part`, { part: p.n, ...change(li.now) });
  li.pause = button("Pause this part", set(() => ({ paused: true })), "pause", true);
  li.resume = button("Resume this part", set(() => ({ paused: false })), "play", true);
  li.first = button("Download this part first", set(now => ({ first: !now.first })), "first", true);
  const acts = document.createElement("div");
  acts.className = "tools";
  acts.append(li.retry, li.pause, li.resume, li.first);
  li.append(acts);
  return li;
}
function updatePart(li, p) {
  const [label, map, amount, pace, note] = li.children, running = p.of.status === "downloading";
  const got = p.pos - p.start, all = p.end == null ? null : p.end - p.start;
  li.className = "part " + p.state;
  li.now = p;
  put(label, "Part " + (p.n + 1));
  map.firstChild.style.width = all ? got / all * 100 + "%" : "0";
  put(amount, all == null ? size(got) : size(got) + " of " + size(all));
  put(pace, p.state === "active" ? size(Math.round(p.speed)) + "/s" : "");
  const state = { paused: "Paused", stopped: "Stopped" }[p.of.status] || "Waiting";
  put(note, p.state === "active" ? (p.error ? "Reconnecting" : "Downloading")
    : p.state === "retrying" ? p.error + " Trying again shortly."
    : p.state === "failed" ? p.error : p.state === "paused" ? "Paused" : running ? "Waiting for a connection" : state);
  const live = running || p.of.status === "queued" || p.of.status === "retrying";
  const broken = p.state === "failed" || p.state === "retrying";
  li.retry.hidden = !broken;
  li.pause.hidden = broken || p.state === "paused" || !live || !p.of.resumable;
  li.resume.hidden = p.state !== "paused";
  li.first.hidden = !live && p.state !== "paused";
  li.first.setAttribute("aria-pressed", p.first);
}

// Delete asks in place: the row's buttons are swapped for the choices.
function deleteButton(d, fileGone) {
  return button("Delete", e => {
    const acts = e.currentTarget.parentNode, ask = document.createElement("div");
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
  }, "bin", true);
}

// ---- history

function makeHistory(h) {
  const li = row(["tile", "name", "meta", "acts"]);
  const go = v => () => act(`item/${h.id}/${v}`);
  li.className = "row";
  li.parts = {
    open: button("Open", go("open"), "open"), reveal: button("Show in Finder", go("reveal"), "folder", true),
    again: button("Download again", () => act(`item/${h.id}/again`), "again"),
    del: deleteButton(h, () => li.parts.open.hidden),
  };
  li.querySelector(".acts").append(...Object.values(li.parts));
  return li;
}
function updateHistory(li, h) {
  const [name, meta] = ["name", "meta"].map(c => li.querySelector("." + c)), p = li.parts;
  put(name, h.name); name.title = h.url;
  put(li.querySelector(".tile"), tile(h.name));
  p.open.hidden = p.reveal.hidden = !h.exists;
  p.again.hidden = h.exists;
  const pace = h.seconds >= 1 ? "took " + elapsed(h.seconds) + ", average " + size(Math.round(h.size / h.seconds)) + "/s" : "";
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
  document.querySelector(".bar").hidden = view === "active" || !(state.items.length + hist.length);
  $("clear").disabled = !hist.length;
  $("empty").hidden = active.length + done.length > 0;
  const [h, p] = searching ? ["No matches", "Nothing in this list matches that search."]
    : view === "history" ? ["No history yet", "Finished downloads are listed here."]
    : ["Nothing downloading", "Paste a link above, or set up the browser extension in Settings to send downloads here."];
  put($("empty").children[0], h);
  put($("empty").children[1], p);
}

// ---- refresh

async function refresh() {
  state = await api("state");
  const s = state.settings;
  const key = state.history_count + "/" + state.last_finished + "/" + Math.floor(Date.now() / 5000);
  if (key !== histKey && view !== "active") { hist = await api("history"); histKey = key; }
  draw();
  put($("n-all"), state.items.length + state.history_count || "");
  put($("n-active"), state.items.length || "");
  put($("n-history"), state.history_count || "");
  put($("parallel"), s.max_parallel);
  $("less").disabled = s.max_parallel <= 1;
  $("plus").disabled = s.max_parallel >= 10;
  const wait = state.items.filter(i => ["queued", "scheduled", "retrying"].includes(i.status)).length;
  put($("total"), state.running
    ? size(Math.round(state.speed)) + "/s, " + state.running + " downloading" + (wait ? ", " + wait + " waiting" : "")
    : wait ? wait + " waiting" : "Idle");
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
