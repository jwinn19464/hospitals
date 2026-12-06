// Theme toggle and the mobile menu, shared by every page. The saved theme is applied earlier,
// by the small inline script in each page's <head>, so the page does not flash.
import { readJson, writeJson } from "./storage.js";

const root = document.documentElement;

// Respect a theme chosen before this script loaded, or the system setting.
if (!root.dataset.theme) root.dataset.theme = readJson("hpt-theme", matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

for (const btn of document.querySelectorAll("[data-theme-toggle]")) {
  const label = () => btn.setAttribute("aria-label", root.dataset.theme === "dark" ? "Switch to light theme" : "Switch to dark theme");
  label();
  btn.addEventListener("click", () => {
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
    writeJson("hpt-theme", root.dataset.theme);
    label();
  });
}

const menuButton = document.querySelector("[data-menu-toggle]");
const nav = document.getElementById("site-nav");
if (menuButton && nav) {
  menuButton.addEventListener("click", () => {
    menuButton.setAttribute("aria-expanded", String(nav.classList.toggle("open")));
  });
}
