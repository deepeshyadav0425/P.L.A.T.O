/**
 * Knowledge Vault Controller: Search, render, delete, and print saved notes.
 */

import { apiJson } from "./api-client.js";
import { attachAutoAnimate } from "./animations.js";
import { refreshIcons, registerPwa, showToast } from "./config.js";
import { renderMarkdownInto } from "./markdown-renderer.js";
import { initTheme } from "./theme.js";

let allItems = [];

async function renderVault(filter = "") {
  const grid = document.getElementById("vaultGrid");
  const q = filter.trim().toLowerCase();
  const filtered = allItems.filter(
    (item) =>
      !q ||
      item.title.toLowerCase().includes(q) ||
      item.subject.toLowerCase().includes(q) ||
      item.content.toLowerCase().includes(q)
  );

  grid.innerHTML = "";
  if (!filtered.length) {
    grid.innerHTML = `<div class="card"><p style="margin:0; color:var(--text-secondary);">No saved vault notes match your filter.</p></div>`;
    return;
  }

  for (const item of filtered) {
    const card = document.createElement("article");
    card.className = "card animate-rise";
    card.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
        <span class="badge badge-forest">${item.subject}</span>
        <button class="btn btn-sm btn-ghost delete-vault-btn" data-tooltip="Delete Saved Note" aria-label="Delete Saved Note"><i data-lucide="trash-2"></i></button>
      </div>
      <h3 style="font-family: var(--font-serif); margin: 0 0 10px;"></h3>
      <div class="markdown-body"></div>
    `;
    card.querySelector("h3").textContent = item.title;
    await renderMarkdownInto(card.querySelector(".markdown-body"), item.content);
    card.querySelector(".delete-vault-btn").addEventListener("click", async () => {
      await apiJson(`/api/study/vault/${item.id}`, { method: "DELETE" });
      allItems = allItems.filter((x) => x.id !== item.id);
      renderVault(document.getElementById("vaultSearchInput").value);
      showToast("Removed from Vault");
    });
    grid.appendChild(card);
  }
  refreshIcons();
}

async function loadVault() {
  try {
    const data = await apiJson("/api/study/vault");
    allItems = data.items || [];
    renderVault();
  } catch (err) {
    showToast(err.message);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  registerPwa();
  refreshIcons();
  attachAutoAnimate(document.getElementById("vaultGrid"));
  loadVault();

  document.getElementById("vaultSearchInput")?.addEventListener("input", (e) => {
    renderVault(e.target.value);
  });
  document.getElementById("printVaultBtn")?.addEventListener("click", () => window.print());
});
