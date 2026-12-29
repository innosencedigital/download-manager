"use strict";
// Loaded before the pop-up is drawn. It uses the app's light or dark setting,
// remembered from the last time the two were connected.
function applyTheme(choice) {
  if (choice) localStorage.theme = choice;
  const c = localStorage.theme, dark = matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = c === "dark" || (c !== "light" && dark) ? "dark" : "light";
}
applyTheme();
