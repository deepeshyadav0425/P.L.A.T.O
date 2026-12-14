/**
 * Student Authentication & Demo Session Controller.
 */

import { apiJson } from "./api-client.js";
import { refreshIcons, setAuthSession, showToast } from "./config.js";
import { initTheme } from "./theme.js";

async function refreshSessionBanner() {
  const box = document.getElementById("currentUserBox");
  try {
    const data = await apiJson("/api/auth/me");
    const u = data.user;
    box.textContent = u.is_demo
      ? `Active Session: ${u.name} (Pre-loaded Demo Mode)`
      : `Signed in as: ${u.name} (${u.email})`;
  } catch {
    box.textContent = "Session check unavailable";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  refreshIcons();
  refreshSessionBanner();

  document.getElementById("loginForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await apiJson("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: document.getElementById("loginEmail").value,
          password: document.getElementById("loginPassword").value,
        }),
      });
      setAuthSession(data.token, data.user);
      showToast(`Welcome back, ${data.user.name}`);
      refreshSessionBanner();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("registerForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await apiJson("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          name: document.getElementById("regName").value,
          email: document.getElementById("regEmail").value,
          password: document.getElementById("regPassword").value,
        }),
      });
      setAuthSession(data.token, data.user);
      showToast("Account created!");
      refreshSessionBanner();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("useDemoBtn")?.addEventListener("click", () => {
    setAuthSession("", null);
    showToast("Switched to Demo Scholar workspace");
    refreshSessionBanner();
  });
});
