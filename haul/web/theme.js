"use strict";
// Loaded before the page is drawn, so it never flashes in the wrong colours.
// The server writes the saved choice (system, light or dark) into data-choice.
const systemDark = matchMedia("(prefers-color-scheme: dark)");
function applyTheme(choice) {
  const root = document.documentElement;
  if (choice) root.dataset.choice = choice;
  const c = root.dataset.choice;
  const theme = c === "dark" || (c !== "light" && systemDark.matches) ? "dark" : "light";
  if (root.dataset.theme !== theme) root.dataset.theme = theme;
  return theme;
}
systemDark.addEventListener("change", () => applyTheme());
applyTheme();
