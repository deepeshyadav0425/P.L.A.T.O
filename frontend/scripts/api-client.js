/**
 * Fetch & SSE streaming client connecting to the Scholarium FastAPI backend.
 */

import { getAccessCode, getAuthToken, getSettings, setAccessCode, showToast } from "./config.js";

function buildHeaders(extra = {}, includeContentType = true) {
  const { groqKey, geminiKey } = getSettings();
  const token = getAuthToken();
  const accessCode = getAccessCode();
  const headers = { ...extra };
  if (includeContentType && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (groqKey) headers["X-Groq-Key"] = groqKey;
  if (geminiKey) headers["X-Gemini-Key"] = geminiKey;
  if (accessCode) headers["X-Access-Code"] = accessCode;
  return headers;
}

export function promptForPasscode() {
  return new Promise((resolve) => {
    let modal = document.getElementById("passcodeGateModal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "passcodeGateModal";
      modal.className = "modal-backdrop";
      modal.setAttribute("role", "dialog");
      modal.setAttribute("aria-modal", "true");
      modal.innerHTML = `
        <div class="modal-panel" style="width: min(440px, 100%);">
          <div class="modal-header">
            <h2 class="modal-title">Examiner Access Passcode</h2>
            <button type="button" class="btn btn-ghost btn-icon" id="passcodeCancelBtn" aria-label="Close">✕</button>
          </div>
          <p style="font-size: 0.86rem; color: var(--text-secondary); margin-top: 0;">
            Server AI keys are protected. Enter the access passcode to unlock, or paste your own free Groq/Gemini key in Settings.
          </p>
          <form id="passcodeGateForm" autocomplete="off" style="display: grid; gap: 10px;">
            <input id="passcodeGateInput" name="plato_access_passcode" class="input-field masked-secret-input" type="text" autocomplete="off" data-lpignore="true" readonly placeholder="Enter access passcode..." required />
            <div id="passcodeGateErr" style="font-size: 0.8rem; color: var(--danger); display: none;"></div>
            <div style="display: flex; justify-content: flex-end; gap: 8px;">
              <button type="button" class="btn btn-sm" id="passcodeCloseBtn">Cancel</button>
              <button type="submit" class="btn btn-primary">Unlock AI</button>
            </div>
          </form>
        </div>
      `;
      document.body.appendChild(modal);
    }

    const input = modal.querySelector("#passcodeGateInput");
    const errEl = modal.querySelector("#passcodeGateErr");
    const form = modal.querySelector("#passcodeGateForm");
    const closeBtns = [modal.querySelector("#passcodeCancelBtn"), modal.querySelector("#passcodeCloseBtn")];

    input.value = "";
    input.readOnly = true;
    const unlockReadOnly = () => { input.readOnly = false; };
    input.addEventListener("focus", unlockReadOnly, { once: true });
    input.addEventListener("pointerdown", unlockReadOnly, { once: true });
    errEl.style.display = "none";
    modal.classList.add("open");
    setTimeout(() => {
      input.readOnly = false;
      input.focus();
    }, 60);

    const finish = (ok) => {
      modal.classList.remove("open");
      form.onsubmit = null;
      closeBtns.forEach((b) => { if (b) b.onclick = null; });
      resolve(ok);
    };

    closeBtns.forEach((b) => {
      if (b) b.onclick = () => finish(false);
    });

    form.onsubmit = async (e) => {
      e.preventDefault();
      const code = input.value.trim();
      if (!code) return;
      errEl.style.display = "none";
      try {
        const resp = await fetch(apiUrl("/api/auth/verify-passcode"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code }),
        });
        if (!resp.ok) {
          errEl.textContent = "Invalid passcode. Please check and try again.";
          errEl.style.display = "block";
          return;
        }
        setAccessCode(code);
        showToast("Access unlocked!");
        finish(true);
      } catch {
        errEl.textContent = "Could not verify passcode right now.";
        errEl.style.display = "block";
      }
    };
  });
}

export function apiUrl(path) {
  const { apiBase } = getSettings();
  return `${apiBase}${path}`;
}

export async function apiJson(path, options = {}, _retried = false) {
  const isFormData = options.body instanceof FormData;
  const resp = await fetch(apiUrl(path), {
    ...options,
    headers: buildHeaders(options.headers || {}, !isFormData),
  });
  if (resp.status === 403 && !_retried && !path.includes("/verify-passcode")) {
    const unlocked = await promptForPasscode();
    if (unlocked) {
      return apiJson(path, options, true);
    }
  }
  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      detail = data.detail || detail;
    } catch {
      // Ignore parse failure
    }
    throw new Error(detail);
  }
  return resp.json();
}

export async function apiAudioBlob(path, payload, signal) {
  const resp = await fetch(apiUrl(path), {
    method: "POST",
    headers: buildHeaders(),
    body: JSON.stringify(payload),
    signal,
  });
  if (!resp.ok) {
    throw new Error(`TTS request failed (${resp.status})`);
  }
  return resp.blob();
}

export async function streamChat(payload, handlers, _retried = false) {
  const { provider } = getSettings();
  const body = { ...payload, provider: payload.provider || provider };

  const controller = new AbortController();
  const abortTimer = setTimeout(() => controller.abort(), 45000);

  let resp;
  try {
    resp = await fetch(apiUrl("/api/chat/stream"), {
      method: "POST",
      headers: buildHeaders(),
      body: JSON.stringify(body),
      signal: controller.signal,
    });
  } catch (err) {
    clearTimeout(abortTimer);
    if (err.name === "AbortError") {
      throw new Error("Request timed out while waiting for the AI provider. Please retry.");
    }
    throw err;
  }

  if (resp.status === 403 && !_retried) {
    clearTimeout(abortTimer);
    const unlocked = await promptForPasscode();
    if (unlocked) {
      return streamChat(payload, handlers, true);
    }
  }

  if (!resp.ok) {
    clearTimeout(abortTimer);
    let detail = `Chat request failed (${resp.status})`;
    try {
      const errData = await resp.json();
      detail = errData.detail || detail;
    } catch {
      // Ignore
    }
    throw new Error(detail);
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";

      for (const block of blocks) {
        let eventName = "message";
        let dataLine = "";
        for (const line of block.split("\n")) {
          if (line.startsWith("event:")) eventName = line.slice(6).trim();
          if (line.startsWith("data:")) dataLine += line.slice(5).trim();
        }
        if (!dataLine) continue;
        let parsed;
        try {
          parsed = JSON.parse(dataLine);
        } catch {
          continue;
        }
        if (eventName === "meta" && handlers.onMeta) handlers.onMeta(parsed);
        if (eventName === "citations" && handlers.onCitations) handlers.onCitations(parsed.citations || []);
        if (eventName === "token" && handlers.onToken) handlers.onToken(parsed.text || "");
        if (eventName === "done" && handlers.onDone) handlers.onDone(parsed);
        if (eventName === "error" && handlers.onError) handlers.onError(parsed.message || "Unknown error");
      }
    }
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error("Stream timed out waiting for AI provider. Please retry.");
    }
    throw err;
  } finally {
    clearTimeout(abortTimer);
  }
}
