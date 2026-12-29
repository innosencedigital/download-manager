"use strict";
const $ = id => document.getElementById(id);
chrome.storage.local.get({ enabled: true, minMB: 1 }).then(s => {
  $("enabled").checked = s.enabled; $("minMB").value = s.minMB;
});
$("enabled").onchange = () => chrome.storage.local.set({ enabled: $("enabled").checked });
$("minMB").onchange = () => chrome.storage.local.set({ minMB: Math.max(0, +$("minMB").value || 0) });
chrome.runtime.sendMessage("ping").then(r => {
  $("status").textContent = r === "ok" ? "Connected to Haul."
    : r === "closed" ? "Haul isn't open. The browser will handle downloads until it is." : r;
});
