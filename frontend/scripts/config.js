/**
 * Environment-aware configuration & shared UI utilities for Scholarium.
 */

const STORAGE_KEYS = {
  apiBase: "scholarium_api_base",
  groqKey: "scholarium_groq_key",
  geminiKey: "scholarium_gemini_key",
  provider: "scholarium_provider",
  token: "scholarium_auth_token",
  user: "scholarium_user",
  theme: "scholarium_theme",
  accessCode: "scholarium_access_code",
};

export function getSettings() {
  return {
    apiBase: (localStorage.getItem(STORAGE_KEYS.apiBase) || "").replace(/\/$/, ""),
    groqKey: localStorage.getItem(STORAGE_KEYS.groqKey) || "",
    geminiKey: localStorage.getItem(STORAGE_KEYS.geminiKey) || "",
    provider: localStorage.getItem(STORAGE_KEYS.provider) || "auto",
    accessCode: sessionStorage.getItem(STORAGE_KEYS.accessCode) || "",
  };
}

export function saveSettings({ apiBase, groqKey, geminiKey, provider, accessCode }) {
  localStorage.setItem(STORAGE_KEYS.apiBase, (apiBase || "").trim().replace(/\/$/, ""));
  localStorage.setItem(STORAGE_KEYS.groqKey, (groqKey || "").trim());
  localStorage.setItem(STORAGE_KEYS.geminiKey, (geminiKey || "").trim());
  localStorage.setItem(STORAGE_KEYS.provider, provider || "auto");
  localStorage.removeItem(STORAGE_KEYS.accessCode);
  if (typeof accessCode === "string" && accessCode.trim()) {
    sessionStorage.setItem(STORAGE_KEYS.accessCode, accessCode.trim());
  }
}

export function getAccessCode() {
  localStorage.removeItem(STORAGE_KEYS.accessCode);
  return sessionStorage.getItem(STORAGE_KEYS.accessCode) || "";
}

export function setAccessCode(code) {
  localStorage.removeItem(STORAGE_KEYS.accessCode);
  const clean = (code || "").trim();
  if (clean) {
    sessionStorage.setItem(STORAGE_KEYS.accessCode, clean);
  } else {
    sessionStorage.removeItem(STORAGE_KEYS.accessCode);
  }
}

export function getAuthToken() {
  return localStorage.getItem(STORAGE_KEYS.token) || "";
}

export function setAuthSession(token, user) {
  if (token) {
    localStorage.setItem(STORAGE_KEYS.token, token);
    localStorage.setItem(STORAGE_KEYS.user, JSON.stringify(user));
  } else {
    localStorage.removeItem(STORAGE_KEYS.token);
    localStorage.removeItem(STORAGE_KEYS.user);
  }
}

export function getStoredUser() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEYS.user) || "null");
  } catch {
    return null;
  }
}

export function showToast(message, durationMs = 2800) {
  const el = document.getElementById("toastBanner");
  if (!el) return;
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(el._hideTimer);
  el._hideTimer = setTimeout(() => el.classList.remove("show"), durationMs);
}

let tooltipInitDone = false;

export function initTooltips() {
  if (tooltipInitDone || typeof document === "undefined") return;
  tooltipInitDone = true;

  const tip = document.createElement("div");
  tip.className = "scholarium-tooltip";
  tip.setAttribute("role", "tooltip");
  document.body.appendChild(tip);

  let activeTarget = null;

  const positionTip = (el) => {
    const rect = el.getBoundingClientRect();
    const tipRect = tip.getBoundingClientRect();
    const pad = 8;

    let left = rect.left + rect.width / 2 - tipRect.width / 2;
    left = Math.max(pad, Math.min(window.innerWidth - tipRect.width - pad, left));

    // Place below if near topbar, otherwise above
    let top = rect.top - tipRect.height - 8;
    if (top < pad) {
      top = rect.bottom + 8;
    }

    tip.style.left = `${Math.round(left)}px`;
    tip.style.top = `${Math.round(top)}px`;
  };

  const showFor = (el) => {
    const raw = el.getAttribute("data-tooltip") || el.getAttribute("title") || "";
    if (!raw) return;
    if (el.hasAttribute("title")) {
      el.setAttribute("data-tooltip", raw);
      el.removeAttribute("title");
    }
    activeTarget = el;
    tip.textContent = raw;
    tip.classList.add("visible");
    positionTip(el);
  };

  const hide = () => {
    activeTarget = null;
    tip.classList.remove("visible");
  };

  document.addEventListener("mouseover", (e) => {
    const target = e.target?.closest?.("[data-tooltip], [title]");
    if (!target) return;
    showFor(target);
  });

  document.addEventListener("mouseout", (e) => {
    if (!activeTarget) return;
    const related = e.relatedTarget;
    if (!related || !activeTarget.contains(related)) {
      hide();
    }
  });

  document.addEventListener("focusin", (e) => {
    const target = e.target?.closest?.("[data-tooltip], [title]");
    if (target) showFor(target);
  });

  document.addEventListener("focusout", hide);
  window.addEventListener("scroll", hide, true);
  window.addEventListener("resize", hide);
}

export function refreshIcons() {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }
  initTooltips();
}

export function registerPwa() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
}
