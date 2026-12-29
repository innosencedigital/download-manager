"use strict";
importScripts("config.js");

const DEFAULTS = { enabled: true, minMB: 1 };

async function haul(path, body, ms = 25000) {
  if (!HAUL) throw new Error("Load the extension from the folder shown in Download Manager's Settings.");
  const res = await fetch(HAUL.base + "/api/" + path, {
    method: body ? "POST" : "GET",
    headers: { "X-Haul-Token": HAUL.token, "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
    signal: AbortSignal.timeout(ms),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error);
  return data;
}

async function headersFor(url, referrer) {
  const cookies = await chrome.cookies.getAll({ url });
  return {
    "Cookie": cookies.map(c => c.name + "=" + c.value).join("; "),
    "Referer": /^https?:/.test(referrer || "") ? referrer : "",
    "User-Agent": navigator.userAgent,
  };
}

function badge(text, title) {
  chrome.action.setBadgeText({ text });
  chrome.action.setTitle({ title });
  setTimeout(() => { chrome.action.setBadgeText({ text: "" }); chrome.action.setTitle({ title: "Download Manager" }); }, 4000);
}

// The browser's own download is paused while Download Manager checks the link. It is only
// cancelled once Download Manager has accepted, so nothing is lost if Download Manager is closed.
chrome.downloads.onCreated.addListener(async item => {
  const { enabled, minMB } = await chrome.storage.local.get(DEFAULTS);
  const urls = [...new Set([item.url, item.finalUrl])].filter(u => /^https?:/.test(u || ""));
  if (!enabled || !urls.length || item.state !== "in_progress" || item.byExtensionId) return;
  if (item.totalBytes > 0 && item.totalBytes < minMB * 1e6) return;
  try { await haul("ping", null, 1500); } catch { return; }
  try { await chrome.downloads.pause(item.id); } catch { return; }   // already finished
  for (const url of urls) {
    try {
      await haul("handoff", {
        url, size: Math.max(0, item.totalBytes || 0), mime: item.mime,
        headers: await headersFor(url, item.referrer),
      });
    } catch { continue; }
    await chrome.downloads.cancel(item.id).catch(() => {});
    await chrome.downloads.erase({ id: item.id }).catch(() => {});
    badge("OK", "Sent to Download Manager");
    return;
  }
  chrome.downloads.resume(item.id).catch(() => {});
});

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => chrome.contextMenus.create(
    { id: "send", title: "Send to Download Manager", contexts: ["link", "image", "video", "audio"] }));
});
chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  const url = info.linkUrl || info.srcUrl;
  try {
    await haul("handoff", { url, mime: "text/html", headers: await headersFor(url, info.pageUrl) });
    badge("OK", "Sent to Download Manager");
  } catch (e) {
    badge("!", "Not sent: " + (e.message === "Failed to fetch" ? "open Download Manager first" : e.message));
  }
});
// The pop-up asks for "state" while it is open, and "show" brings the app forward.
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  const job = { state: () => haul("state", null, 1500), show: () => haul("show", {}, 1500) }[msg];
  if (!job) return;
  job().then(state => reply({ state }), e => reply(
    HAUL && (e.name === "TypeError" || e.name === "TimeoutError") ? { closed: true } : { error: e.message }));
  return true;
});
