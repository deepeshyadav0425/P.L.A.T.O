/**
 * Warm Paper (Light) / Late-Night Library (Dark) theme controller.
 */

import { refreshIcons } from "./config.js";

const THEME_KEY = "scholarium_theme";

export function applyTheme(theme) {
  const normalized = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", normalized);
  localStorage.setItem(THEME_KEY, normalized);

  const icon = document.getElementById("themeIcon");
  if (icon) {
    icon.setAttribute("data-lucide", normalized === "dark" ? "sun" : "moon");
    const themeBtn = document.getElementById("themeToggleBtn");
    if (themeBtn) {
      themeBtn.setAttribute(
        "data-tooltip",
        normalized === "dark" ? "Switch to Warm Paper Light Mode" : "Switch to Late-Night Dark Mode"
      );
    }
    refreshIcons();
  }

  if (window.mermaid) {
    window.mermaid.initialize({
      startOnLoad: false,
      theme: normalized === "dark" ? "dark" : "neutral",
      securityLevel: "strict",
    });
  }
}

export function initTheme() {
  const saved = localStorage.getItem(THEME_KEY) || "light";
  applyTheme(saved);

  const btn = document.getElementById("themeToggleBtn");
  if (btn) {
    btn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme");
      applyTheme(current === "dark" ? "light" : "dark");
    });
  }
}
