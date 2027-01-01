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
  if (!res.ok) throw Object.assign(new Error(data.error), data);
  return data;
}
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 5000);
}
// Only touch a label when it changes. Rewriting the text under a pressed mouse
// button makes WebKit (Safari's engine, and Download Manager's window) drop the click.
function put(el, text) {
  text = String(text);
  if (el.textContent !== text) el.textContent = text;
}
async function act(path, body = {}, failed = () => {}) {
  try { const r = await api(path, body); await refresh(); return r; }
  catch (e) { toast(e.message || "Something went wrong."); failed(e); }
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
// For a time that is still counting: 0:07, 56:27, 1:02:03. It hardly changes width.
function clock(s) {
  s = Math.round(s);
  const two = n => String(n).padStart(2, "0"), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return (h ? h + ":" + two(m) : m) + ":" + two(s % 60);
}
const when = (t, year) => new Date(t * 1000).toLocaleString("en-GB",
  { day: "numeric", month: "short", year, hour: "2-digit", minute: "2-digit" });

// Each fact is [kind, value, rest]. The kind sets its colour and icon; the value is bold.
function facts(d) {
  const pct = d.size && ["pct", Math.floor(d.done / d.size * 100) + "%"];
  const amount = d.size ? ["size", size(d.done), "of " + size(d.size)]
    : d.done > 0 && ["size", size(d.done), "so far"];
  const spent = d.seconds >= 1 && ["elapsed", clock(d.seconds), "elapsed"];
  const held = d.parts.filter(p => p.state === "paused").length;
  const parked = held > 0 && ["hold", held, held === 1 ? "part paused" : "parts paused"];
  const chip = text => ["status", text], note = text => ["note", "", text];
  switch (d.status) {
    case "downloading": {
      if (!d.known) return [chip("Connecting"), d.error && note(d.error)];
      return [chip(d.error ? "Reconnecting" : "Downloading"), pct, amount,
        ["speed", size(Math.round(d.speed)) + "/s"],
        d.size && ["left", d.speed > 0 ? span((d.size - d.done) / d.speed) : "\u2013", "left"], spent,
        d.connections < d.limit && ["links", d.connections, "of " + d.limit + " connected"], parked,
        !d.resumable && note("Pausing will start this file again from zero")];
    }
    case "stopped":
    case "paused": return [chip(d.status === "paused" ? "Paused" : "Stopped"), pct, amount, spent, parked,
      d.known && !d.resumable && note("This server can't resume, so it will start again from zero")];
    case "scheduled": return [chip("Scheduled"), ["left", when(d.start_at)], amount];
    case "retrying": return [chip("Connection lost"), ["left", when(d.retry_at), "next try"], pct, amount, spent];
    case "error": return [chip("Failed"), pct, amount, spent, note(d.error)];
    default: return [chip("Waiting for a free slot"), pct, amount, spent];
  }
}

// ---- downloads list, updated in place so menus and focus survive each refresh

const ICONS = {
  pause: "M8 5v14M16 5v14", play: "M7 4.5l12 7.5-12 7.5z", stop: "M6 6h12v12H6z",
  bin: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5", down: "M6 9l6 6 6-6",
  folder: "M3 6h6l2 2h10v11H3z", open: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  first: "M12 20V5M5 12l7-7 7 7",
  tray: "M12 4v10M8 10l4 4 4-4M5 19h14", bolt: "M13 3L5 14h6l-1 7 8-11h-6z",
  clock: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 7.5V12l3 2",
  timer: "M12 6a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15M12 10v3.5M9.5 2.5h5",
  globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z",
  pencil: "M4 20l1-4.5L16 4.5l3.5 3.5L8.5 19z",
  link: "M10 14a4 4 0 0 0 6 0l3-3a4.2 4.2 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4.2 4.2 0 0 0 6 6l1-1",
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
const TYPES = {
  disk: "iso dmg img pkg exe msi apk deb rpm vhd", archive: "zip rar 7z gz tar bz2 xz tgz zst",
  video: "mp4 mkv mov avi webm m4v ts", audio: "mp3 wav flac m4a aac ogg",
  text: "pdf epub doc docx txt md xls xlsx csv ppt pptx", image: "jpg jpeg png gif webp svg heic psd",
};
function setTile(el, name) {
  const ext = (name.match(/\.([a-z0-9]{1,4})$/i) || [, "file"])[1].toLowerCase();
  put(el, ext.toUpperCase());
  const type = Object.keys(TYPES).find(t => TYPES[t].split(" ").includes(ext)) || "other";
  if (el.dataset.type !== type) el.dataset.type = type;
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
const FACT_ICONS = { size: "tray", speed: "bolt", left: "clock", elapsed: "timer", site: "globe" };
function setFacts(el, facts) {
  facts = facts.filter(Boolean);
  while (el.children.length > facts.length) el.lastChild.remove();
  facts.forEach(([kind, value, rest], i) => {
    let s = el.children[i];
    if (!s || s.dataset.kind !== kind) {
      const n = document.createElement("span");
      n.dataset.kind = kind;
      n.className = "fact " + kind;
      if (FACT_ICONS[kind]) n.append(icon(FACT_ICONS[kind]));
      n.value = n.appendChild(document.createElement("b"));
      n.rest = n.appendChild(document.createElement("span"));
      if (s) s.replaceWith(n); else el.append(n);
      s = n;
    }
    put(s.value, value);
    put(s.rest, rest ? (value === "" ? "" : " ") + rest : "");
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
    stop: button("Stop", go("stop"), "stop", true), link: linkButton(d), rename: renameButton(d), del: deleteButton(d),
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
  const more = button("", () => {
    openWaiting.has(d.id) ? openWaiting.delete(d.id) : openWaiting.add(d.id);
    draw();
  }, "down");
  more.className = "link";
  li.more = more;
  list.append(document.createElement("ul"), more, document.createElement("ul"), document.createElement("p"));
  li.details = details;
  find("foot").append(details, cn, pr);
  find("map").setAttribute("role", "progressbar");
  return li;
}
function updateDownload(li, d) {
  li.className = "row " + d.status;
  const [name, map, meta] = ["name", "map", "meta"].map(c => li.querySelector("." + c)), p = li.parts;
  put(name, d.name); name.title = d.url;
  setTile(li.querySelector(".tile"), d.name);
  if (document.activeElement !== p.pr) p.pr.value = d.priority;
  if (document.activeElement !== p.cn) p.cn.value = d.max_connections;
  p.cn.hidden = d.known && !d.resumable;
  const running = d.status === "downloading";
  p.stop.hidden = d.status === "stopped";
  p.pause.hidden = !(running || d.status === "queued" || d.status === "retrying");
  p.resume.hidden = running || d.status === "queued";
  put(p.resume.label, { scheduled: "Start now", retrying: "Try now", error: "Try again" }[d.status] || "Resume");
  p.restart.hidden = d.status !== "error";
  p.link.classList.toggle("icon", d.status !== "error");     // spelled out when it may be the fix
  p.link.label.hidden = d.status !== "error";
  setFacts(meta, facts(d));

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

const open = new Set(), openWaiting = new Set();
function updateParts(li, d) {
  const box = li.querySelector(".parts"), shown = open.has(d.id) && d.parts.length > 0;
  const failed = d.parts.filter(p => p.state === "failed").length;
  li.details.hidden = !d.parts.length;
  put(li.details.label, (shown ? "Hide parts" : "Show parts") + (failed ? ` (${failed} failed)` : ""));
  li.details.classList.toggle("alert", failed > 0);
  li.details.setAttribute("aria-expanded", shown);
  box.hidden = !shown;
  if (!shown) return;
  const done = d.parts.filter(p => p.state === "done");
  // Parts in line for a connection are folded into one line while the download runs.
  const queued = p => d.status === "downloading" && p.state === "waiting";
  const rows = list => list.map(p => ({ ...p, id: String(p.n), of: d }));
  const waiting = d.parts.filter(queued), showWaiting = openWaiting.has(d.id);
  sync(box.children[0], rows(d.parts.filter(p => p.state !== "done" && !queued(p))), makePart, updatePart);
  sync(box.children[2], showWaiting ? rows(waiting) : [], makePart, updatePart);
  li.more.hidden = !waiting.length;
  li.more.setAttribute("aria-expanded", showWaiting);
  put(li.more.label, waiting.length === 1 ? "1 more part, which starts when another finishes"
    : waiting.length + " more parts, which start as others finish");
  const got = done.reduce((sum, p) => sum + p.pos - p.start, 0);
  put(box.children[3], done.length ? `${done.length} ${done.length === 1 ? "part" : "parts"} finished, ${size(got)}` : "");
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

// Rename and Replace link swap the name for a box, one at a time.
function editName(li, opener, label, value, save) {
  const name = li.querySelector(".name"), old = li.querySelector(".rename");
  if (old && old.opener === opener) return old.querySelector("input").focus();
  if (old) old.remove();
  const form = document.createElement("form"), box = document.createElement("input");
  form.className = "rename";
  form.opener = opener;
  box.value = value;
  box.spellcheck = false;
  box.setAttribute("aria-label", label);
  const close = () => {
    if (!form.isConnected) return;       // the other box has taken its place
    form.remove(); name.hidden = false; opener.focus();
  };
  const ok = button("Save");
  ok.type = "submit";
  form.onsubmit = async ev => {
    ev.preventDefault();
    if (ok.disabled) return;
    ok.disabled = true;
    const done = await save(box.value);
    ok.disabled = false;
    if (done) close(); else if (form.isConnected) box.focus();
  };
  form.onkeydown = ev => { if (ev.key === "Escape") close(); };
  form.append(box, ok, button("Cancel", close));
  name.hidden = true;
  name.after(form);
  box.focus();
  return box;
}
function renameButton(d) {
  return button("Rename", e => {
    const li = e.currentTarget.closest("li");
    const box = editName(li, e.currentTarget, "New name", li.querySelector(".name").textContent, name => {
      histKey = "";                      // fetch the history again, so it shows the new name
      return act(`item/${d.id}/rename`, { name });
    });
    if (!box) return;
    const stem = box.value.replace(/(\.tar)?\.[^.\s]{1,19}$/, "");
    box.setSelectionRange(0, stem.length || box.value.length);   // all but the extension
  }, "pencil", true);
}
function linkButton(d) {
  const b = button("Replace link", e => {
    let losing = null;                   // the link that would lose the progress, once warned
    const box = editName(e.currentTarget.closest("li"), b, "New link to the same file", "", async url => {
      const from_zero = url === losing;
      losing = null;
      put(b.saving, "Checking");
      const done = await act(`item/${d.id}/replace_url`, { url, from_zero },
        e => { if (e.from_zero) losing = url; });
      put(b.saving, losing ? "Start from zero" : "Save");
      if (!done) box.select();           // so another link can be pasted over it
      return done;
    });
    if (!box) return;
    box.placeholder = "Paste a new link to the same file";
    box.oninput = () => { losing = null; put(b.saving, "Save"); };
    b.saving = box.form.querySelector("[type=submit]").label;
  }, "link");
  b.title = "Replace link";
  b.setAttribute("aria-label", "Replace link");
  return b;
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
    rename: renameButton(h), del: deleteButton(h, () => li.parts.open.hidden),
  };
  li.querySelector(".acts").append(...Object.values(li.parts));
  return li;
}
function updateHistory(li, h) {
  const [name, meta] = ["name", "meta"].map(c => li.querySelector("." + c)), p = li.parts;
  put(name, h.name); name.title = h.url;
  setTile(li.querySelector(".tile"), h.name);
  p.open.hidden = p.reveal.hidden = p.rename.hidden = !h.exists;
  p.again.hidden = h.exists;
  const timed = h.seconds >= 1;
  setFacts(meta, [["status", h.exists ? "Finished" : "File moved or deleted"], ["size", size(h.size)],
    timed && ["elapsed", elapsed(h.seconds), "to download"],
    timed && ["speed", size(Math.round(h.size / h.seconds)) + "/s", "average"],
    ["left", when(h.finished_at)], ["site", "", new URL(h.url).hostname]]);
  li.className = "row " + (h.exists ? "completed" : "missing");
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
  const title = "Download Manager " + (state.about.version || "(development copy)");
  if (document.title !== title) document.title = title;
  const s = state.settings;
  const key = state.history_count + "/" + state.last_finished + "/" + Math.floor(Date.now() / 5000);
  if (key !== histKey && view !== "active") { hist = await api("history"); histKey = key; }
  draw();
  put($("n-all"), state.items.length + state.history_count || "");
  put($("n-active"), state.items.length || "");
  put($("n-history"), state.history_count || "");
  put($("parallel"), s.max_parallel);
  showTheme(s.theme);
  $("less").disabled = s.max_parallel <= 1;
  $("plus").disabled = s.max_parallel >= 10;
  const wait = state.items.filter(i => ["queued", "scheduled", "retrying"].includes(i.status)).length;
  setFacts($("total"), [state.running > 0 && ["speed", size(Math.round(state.speed)) + "/s"],
    state.running > 0 && ["pct", state.running, "downloading"], wait > 0 && ["left", wait, "waiting"],
    !state.running && !wait && ["note", "", "Nothing downloading"]]);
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
function showTheme(choice) {
  const other = applyTheme(choice) === "dark" ? "light" : "dark", b = $("theme");
  if (b.dataset.to === other) return;
  b.dataset.to = other;
  b.replaceChildren(icon(other === "dark" ? "moon" : "sun"));
  b.title = "Switch to " + other + " mode";
  b.setAttribute("aria-label", b.title);
}
systemDark.addEventListener("change", () => state && showTheme(state.settings.theme));
function fillSettings() {
  const s = state.settings;
  $("s-folder").value = s.folder; $("s-parallel").value = s.max_parallel;
  $("s-conns").value = s.connections; $("s-awake").checked = s.keep_awake;
  $("s-limited").checked = s.speed_limit_kb > 0;
  $("limit-box").hidden = !s.speed_limit_kb;
  if (s.speed_limit_kb) $("s-limit").value = +(s.speed_limit_kb * 1024 / 1e6).toFixed(2);
  for (const r of $("s-theme").querySelectorAll("input")) r.checked = r.value === s.theme;
  for (const b of $("settings").querySelectorAll(".stepper button")) {
    const field = b.parentNode.querySelector("input");
    b.disabled = +b.dataset.by < 0 ? +field.value <= +field.min : +field.value >= +field.max;
  }
  const a = state.about;
  put($("version"), a.version || "Development copy");
  put($("released"), a.version ? (a.released ? "Released " : "Built from the source code ") + when(a.time, "numeric")
    : "Running from the source code");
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
const parallel = by => act("settings", { max_parallel: state.settings.max_parallel + by }).then(fillSettings);
$("less").onclick = () => parallel(-1);
$("plus").onclick = () => parallel(1);
$("theme").onclick = () => act("settings", { theme: $("theme").dataset.to }).then(fillSettings);
$("s-theme").onchange = e => saveSetting("theme", e.target.value);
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
  await act("settings", { [key]: value });
  fillSettings();
}
for (const b of $("settings").querySelectorAll(".stepper button")) b.onclick = () => {
  const field = b.parentNode.querySelector("input");
  field.value = +field.value + +b.dataset.by;
  field.dispatchEvent(new Event("change"));
};
$("s-folder").onchange = e => saveSetting("folder", e.target.value);
$("s-parallel").onchange = e => saveSetting("max_parallel", +e.target.value || 1);
$("s-conns").onchange = async e => { await saveSetting("connections", +e.target.value || 1); $("conns").value = state.settings.connections; };
const saveLimit = mb => saveSetting("speed_limit_kb", Math.round(mb * 1e6 / 1024));
$("s-limit").onchange = e => saveLimit(+e.target.value);
// Turning the limit back on brings back the last one used since the window opened.
$("s-limited").onchange = async e => {
  if (!e.target.checked) return saveLimit(0);
  await saveLimit(+$("s-limit").value || 5);
  $("s-limit").select();
};
$("s-awake").onchange = e => saveSetting("keep_awake", e.target.checked);
$("choose").onclick = async () => {
  const r = await act("choose_folder");
  if (r && r.folder) saveSetting("folder", r.folder);
};
$("ext").onclick = () => act("reveal_extension");

(async function loop() {
  try { await refresh(); }
  catch { setFacts($("total"), [["hold", "Download Manager isn't responding.", "Quit it and open it again."]]); }
  setTimeout(loop, 500);
})();
