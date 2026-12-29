"use strict";
const $ = id => document.getElementById(id);
const SHOWN = 3;

function put(el, text) {
  text = String(text);
  if (el.textContent !== text) el.textContent = text;
}
function speed(n) {
  const u = ["bytes", "KB", "MB", "GB"];
  let i = 0;
  while (n >= 1000 && i < 3) { n /= 1000; i++; }
  return (i ? n.toFixed(n < 100 ? 1 : 0) : Math.round(n)) + " " + u[i] + "/s";
}

// ---- settings, saved as you type because the pop-up can close at any moment

function hint() {
  put($("hint"), $("enabled").checked ? "Sent to the app when it's open" : "Off: your browser downloads everything");
}
chrome.storage.local.get({ enabled: true, minMB: 1 }).then(s => {
  $("enabled").checked = s.enabled;
  $("minMB").value = s.minMB;
  hint();
});
$("enabled").onchange = () => { chrome.storage.local.set({ enabled: $("enabled").checked }); hint(); };
$("minMB").oninput = () => chrome.storage.local.set({ minMB: Math.max(0, +$("minMB").value || 0) });

// ---- version. Chrome runs the old extension until it is reloaded, even though the
// app has already replaced its files, so compare the running version with the files.

const about = HAUL && HAUL.about, running = chrome.runtime.getManifest().version;
if (!about || !about.version) put($("version"), "Development copy");
else if (about.version !== running) {
  put($("version"), "Version " + running);
  $("reload").hidden = false;
} else {
  put($("version"), "Version " + running + (about.released ? ", released " : ", built from the source code ")
    + new Date(about.time * 1000).toLocaleString("en-GB",
      { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }));
}

// ---- connection and downloads

function note(d) {
  if (d.status === "error") return "Failed";
  const pct = d.size ? Math.floor(d.done / d.size * 100) + "%" : "";
  const word = { paused: "Paused", stopped: "Stopped", queued: "Waiting", scheduled: "Scheduled", retrying: "Reconnecting" }[d.status];
  return [word, pct].filter(Boolean).join(", ");
}
function drawList(items) {
  const rank = d => d.status === "downloading" ? 0 : d.status === "error" ? 1 : 2;
  const list = $("list"), top = [...items].sort((a, b) => rank(a) - rank(b)).slice(0, SHOWN);
  while (list.children.length > top.length) list.lastChild.remove();
  top.forEach((d, i) => {
    let li = list.children[i];
    if (!li) {
      li = list.appendChild(document.createElement("li"));
      for (const c of ["top", "bar"]) li.appendChild(document.createElement("div")).className = c;
      for (const c of ["name", "pct"]) li.firstChild.appendChild(document.createElement("span")).className = c;
      li.lastChild.append(document.createElement("i"));
    }
    li.className = d.status === "stopped" ? "paused" : d.status;
    put(li.querySelector(".name"), d.name);
    li.querySelector(".name").title = d.name;
    put(li.querySelector(".pct"), note(d));
    li.querySelector("i").style.width = d.size ? d.done / d.size * 100 + "%" : "0";
  });
  const rest = items.length - top.length;
  $("more").hidden = !rest;
  put($("more"), rest + " more in Download Manager");
}
function draw(r) {
  const s = r.state, box = $("status");
  box.className = s ? "ok" : r.closed ? "closed" : "error";
  put(box, s ? "Connected" : r.closed ? "Not open" : "Not set up");
  $("message").hidden = !!s;
  put($("message"), s ? "" : r.closed
    ? "Open Download Manager on this Mac to use it. Until then, your browser handles downloads itself." : r.error);
  $("live").hidden = $("show").hidden = !s;
  if (!s) return;
  applyTheme(s.settings.theme);
  put($("speed"), s.running ? speed(s.speed) : "Nothing downloading");
  put($("count"), s.running ? s.running + " downloading" : "");
  drawList(s.items);
}
$("show").onclick = async () => { await chrome.runtime.sendMessage("show"); window.close(); };
(async function loop() {
  draw(await chrome.runtime.sendMessage("state"));
  setTimeout(loop, 1000);
})();
