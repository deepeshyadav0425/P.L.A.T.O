/**
 * Main Scholarium Workspace Controller:
 * Conversations, RAG PDF Upload, SSE Token Streaming, Citations Drawer,
 * Voice & OCR, Pomodoro Timer, Settings, and Exports.
 */

import { apiJson, apiUrl, streamChat } from "./api-client.js";
import { animateMessageReveal, attachAutoAnimate, moveModeIndicator, pulseCitationCard } from "./animations.js";
import { initCodeSandbox, openSandboxWithCode } from "./code-sandbox.js";
import { getSettings, getStoredUser, refreshIcons, registerPwa, saveSettings, showToast } from "./config.js";
import { renderMarkdownInto } from "./markdown-renderer.js";
import { initTheme } from "./theme.js";
import { extractTextFromImage, fileToBase64, setupVoiceInput, speakText } from "./voice-and-ocr.js";

const state = {
  conversationId: null,
  mode: "deep",
  useWebSearch: false,
  strictPdfOnly: false,
  citations: [],
  pendingImageB64: null,
  pendingImageMime: "image/png",
  isStreaming: false,
  pomoSeconds: 25 * 60,
  pomoTimer: null,
};

const els = {
  shell: document.getElementById("appShell"),
  backdrop: document.getElementById("mobileBackdrop"),
  convList: document.getElementById("conversationList"),
  convCount: document.getElementById("convCountBadge"),
  docList: document.getElementById("documentList"),
  chatScroll: document.getElementById("chatScroll"),
  chatColumn: document.getElementById("chatColumn"),
  welcomeCard: document.getElementById("welcomeCard"),
  chatInput: document.getElementById("chatInput"),
  sendBtn: document.getElementById("sendBtn"),
  citationsList: document.getElementById("citationsList"),
  citationCount: document.getElementById("citationCountBadge"),
  attachmentPreview: document.getElementById("attachmentPreview"),
  providerStatusBox: document.getElementById("providerStatusBox"),
};

function scrollToBottom() {
  if (els.chatScroll) {
    els.chatScroll.scrollTop = els.chatScroll.scrollHeight;
  }
}

function createAssistantCardSkeleton() {
  const card = document.createElement("article");
  card.className = "message-assistant animate-rise";
  card.innerHTML = `
    <div class="message-header">
      <div class="message-author">
        <i data-lucide="book-open-check"></i>
        <span>P.L.A.T.O AI</span>
        <span class="badge badge-accent">${state.mode}</span>
      </div>
      <div class="message-actions"></div>
    </div>
    <div class="markdown-body">
      <div class="shimmer-line" style="width: 85%;"></div>
      <div class="shimmer-line" style="width: 68%;"></div>
      <div class="shimmer-line" style="width: 45%;"></div>
    </div>
    <div class="message-footer"><span>Retrieving grounded sources...</span></div>
    <div class="telemetry-drawer"></div>
  `;
  return card;
}

function populateAssistantFooter(card, text, citations, telemetry) {
  const actions = card.querySelector(".message-actions");
  actions.innerHTML = "";

  const speakBtn = document.createElement("button");
  speakBtn.type = "button";
  speakBtn.className = "btn btn-sm btn-ghost";
  speakBtn.setAttribute("data-tooltip", "Read Answer Aloud");
  speakBtn.innerHTML = `<i data-lucide="volume-2"></i> Listen`;
  speakBtn.addEventListener("click", () => speakText(text, speakBtn));

  const saveBtn = document.createElement("button");
  saveBtn.type = "button";
  saveBtn.className = "btn btn-sm btn-ghost";
  saveBtn.setAttribute("data-tooltip", "Bookmark to Knowledge Vault");
  saveBtn.innerHTML = `<i data-lucide="bookmark-plus"></i> Save to Vault`;
  saveBtn.addEventListener("click", async () => {
    const title = text.split("\n")[0].replace(/[#*`]/g, "").trim().slice(0, 65) || "Saved Explanation";
    const subject = document.getElementById("chatSubjectInput")?.value || "General";
    try {
      await apiJson("/api/study/vault", {
        method: "POST",
        body: JSON.stringify({ subject, title, content: text, citations }),
      });
      showToast("Saved to Knowledge Vault");
    } catch (err) {
      showToast(err.message);
    }
  });

  const infoBtn = document.createElement("button");
  infoBtn.type = "button";
  infoBtn.className = "btn btn-sm btn-ghost";
  infoBtn.setAttribute("data-tooltip", "Show Grounding & Latency Metrics");
  infoBtn.innerHTML = `<i data-lucide="activity"></i> Metrics`;
  const drawer = card.querySelector(".telemetry-drawer");
  infoBtn.addEventListener("click", () => drawer.classList.toggle("open"));

  actions.append(speakBtn, saveBtn, infoBtn);

  const footer = card.querySelector(".message-footer");
  const confText = telemetry?.confidence_pct ? ` • Match ${telemetry.confidence_pct}%` : "";
  footer.innerHTML = `
    <span>${telemetry?.source || "LLM Knowledge"}${confText}</span>
    <span>${telemetry?.provider || ""} • ${telemetry?.latency_ms || 0} ms</span>
  `;

  drawer.innerHTML = `
    <div><strong>Source:</strong> ${telemetry?.source || "N/A"}</div>
    <div><strong>Provider:</strong> ${telemetry?.provider || "N/A"}</div>
    <div><strong>Confidence:</strong> ${telemetry?.confidence_pct ?? "N/A"}${telemetry?.confidence_pct ? "%" : ""}</div>
    <div><strong>Latency:</strong> ${telemetry?.latency_ms || 0} ms (~${telemetry?.tokens_est || 0} tok)</div>
  `;
  refreshIcons();
}

function renderCitationsDrawer(citations) {
  state.citations = citations || [];
  els.citationCount.textContent = String(state.citations.length);

  if (!state.citations.length) {
    els.citationsList.innerHTML = `
      <p style="font-size: 0.82rem; color: var(--text-muted); margin: 0;">
        No external document or web chunks retrieved for this turn.
      </p>`;
    return;
  }

  els.citationsList.innerHTML = "";
  for (const c of state.citations) {
    const card = document.createElement("div");
    card.className = "source-card";
    card.dataset.citationIndex = String(c.index);
    const typeLabel = c.type === "document" ? "PDF/Notes" : c.type.toUpperCase();
    const conf = c.confidence_pct ? `<span class="badge badge-forest">${c.confidence_pct}%</span>` : "";
    const titleHtml = c.url
      ? `<a href="${c.url}" target="_blank" rel="noopener noreferrer">[${c.index}] ${c.title}</a>`
      : `<span>[${c.index}] ${c.title}</span>`;

    card.innerHTML = `
      <div class="source-card-title">
        ${titleHtml}
        ${conf}
      </div>
      <div style="margin-bottom: 4px;"><span class="badge">${typeLabel}</span></div>
      <div class="source-card-snippet"></div>
    `;
    card.querySelector(".source-card-snippet").textContent = (c.snippet || "").slice(0, 260) + "...";
    els.citationsList.appendChild(card);
  }
}

function handleCitationClick(index) {
  els.shell.classList.remove("right-collapsed");
  pulseCitationCard(index);
}

async function appendRenderedMessage(msg) {
  if (els.welcomeCard) {
    els.welcomeCard.style.display = "none";
  }

  if (msg.role === "user") {
    const div = document.createElement("div");
    div.className = "message-user animate-rise";
    div.textContent = msg.content;
    els.chatColumn.appendChild(div);
    animateMessageReveal(div);
    return;
  }

  const card = createAssistantCardSkeleton();
  els.chatColumn.appendChild(card);
  const body = card.querySelector(".markdown-body");
  await renderMarkdownInto(body, msg.content, {
    onCitationClick: handleCitationClick,
    onRunCode: openSandboxWithCode,
  });
  populateAssistantFooter(card, msg.content, msg.citations || [], msg.telemetry || {});
  if (msg.citations && msg.citations.length) {
    renderCitationsDrawer(msg.citations);
  }
}

async function deleteConversationItem(convId) {
  try {
    await apiJson(`/api/chat/conversations/${convId}`, { method: "DELETE" });
    if (state.conversationId === convId) {
      state.conversationId = null;
      els.chatColumn.innerHTML = "";
      if (els.welcomeCard) {
        els.welcomeCard.style.display = "block";
        els.chatColumn.appendChild(els.welcomeCard);
      }
      renderCitationsDrawer([]);
    }
    showToast("Conversation deleted");
    loadConversations(document.getElementById("historySearchInput")?.value || "");
  } catch (err) {
    showToast(err.message);
  }
}

async function loadConversations(query = "") {
  try {
    const data = await apiJson(`/api/chat/conversations?q=${encodeURIComponent(query)}`);
    const convs = data.conversations || [];
    els.convCount.textContent = String(convs.length);
    els.convList.innerHTML = "";

    for (const c of convs) {
      const row = document.createElement("div");
      row.className = `rail-item-row${c.id === state.conversationId ? " active" : ""}`;

      const openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "rail-item-main";
      openBtn.innerHTML = `<span class="rail-item-title"></span><span class="rail-item-meta">${c.mode}</span>`;
      openBtn.querySelector(".rail-item-title").textContent = c.title;
      openBtn.addEventListener("click", () => loadConversation(c.id));

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "rail-item-delete";
      delBtn.setAttribute("data-tooltip", "Delete Conversation");
      delBtn.setAttribute("aria-label", "Delete Conversation");
      delBtn.innerHTML = `<i data-lucide="trash-2"></i>`;
      delBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        deleteConversationItem(c.id);
      });

      row.append(openBtn, delBtn);
      els.convList.appendChild(row);
    }
    refreshIcons();
  } catch (err) {
    showToast(`History error: ${err.message}`);
  }
}

async function loadConversation(convId) {
  try {
    const data = await apiJson(`/api/chat/conversations/${convId}`);
    state.conversationId = convId;
    els.chatColumn.innerHTML = "";
    for (const m of data.messages || []) {
      await appendRenderedMessage(m);
    }
    scrollToBottom();
    loadConversations(document.getElementById("historySearchInput")?.value || "");
  } catch (err) {
    showToast(err.message);
  }
}

async function inspectDocumentChunks(docId) {
  try {
    const data = await apiJson(`/api/documents/${docId}/chunks`);
    const doc = data.document || {};
    const chunks = data.chunks || [];

    const modal = document.getElementById("docChunksModal");
    const titleEl = document.getElementById("docChunksTitle");
    const metaEl = document.getElementById("docChunksMeta");
    const listEl = document.getElementById("docChunksList");
    if (!modal || !listEl) return;

    titleEl.textContent = doc.filename || "Indexed Document Chunks";
    metaEl.textContent = `Subject: ${doc.subject || "General"} • ${chunks.length} indexed chunk(s)`;
    listEl.innerHTML = "";

    if (!chunks.length) {
      listEl.innerHTML = `<p style="color: var(--text-muted); margin: 0;">No text chunks indexed for this document.</p>`;
    } else {
      for (const ch of chunks) {
        const card = document.createElement("div");
        card.className = "source-card";
        card.style.marginBottom = "0";
        card.innerHTML = `
          <div class="source-card-title">
            <span>Page ${ch.page_number} &middot; Chunk #${ch.chunk_index + 1}</span>
            <span class="badge">${(ch.content || "").length} chars</span>
          </div>
          <div class="source-card-snippet" style="white-space: pre-wrap;"></div>
        `;
        card.querySelector(".source-card-snippet").textContent = ch.content || "";
        listEl.appendChild(card);
      }
    }

    modal.classList.add("open");
    refreshIcons();
  } catch (err) {
    showToast(err.message);
  }
}

async function deleteDocumentItem(docId) {
  try {
    await apiJson(`/api/documents/${docId}`, { method: "DELETE" });
    showToast("Document removed from RAG index");
    loadDocuments();
  } catch (err) {
    showToast(err.message);
  }
}

async function loadDocuments() {
  try {
    const data = await apiJson("/api/documents");
    const docs = data.documents || [];
    els.docList.innerHTML = "";
    for (const d of docs) {
      const row = document.createElement("div");
      row.className = "rail-item-row";

      const openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "rail-item-main";
      openBtn.setAttribute("data-tooltip", `Inspect Chunks: ${d.filename}`);
      openBtn.innerHTML = `
        <span class="rail-item-title"></span>
        <span class="rail-item-meta">${d.chunk_count}c</span>
      `;
      openBtn.querySelector(".rail-item-title").textContent = `${d.subject}: ${d.filename}`;
      openBtn.addEventListener("click", () => inspectDocumentChunks(d.id));
      row.appendChild(openBtn);

      if (!d.is_demo) {
        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "rail-item-delete";
        delBtn.setAttribute("data-tooltip", "Delete Document");
        delBtn.setAttribute("aria-label", "Delete Document");
        delBtn.innerHTML = `<i data-lucide="trash-2"></i>`;
        delBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          deleteDocumentItem(d.id);
        });
        row.appendChild(delBtn);
      }

      els.docList.appendChild(row);
    }
    refreshIcons();
  } catch (err) {
    showToast(err.message);
  }
}

async function sendMessage(overrideText = null) {
  if (state.isStreaming) return;
  const text = (overrideText ?? els.chatInput.value).trim();
  if (!text) return;

  state.isStreaming = true;
  els.sendBtn.disabled = true;
  if (!overrideText) els.chatInput.value = "";

  if (els.welcomeCard) els.welcomeCard.style.display = "none";

  // Append user bubble
  const userDiv = document.createElement("div");
  userDiv.className = "message-user animate-rise";
  userDiv.textContent = text;
  els.chatColumn.appendChild(userDiv);

  // Append streaming assistant skeleton
  const card = createAssistantCardSkeleton();
  els.chatColumn.appendChild(card);
  const bodyEl = card.querySelector(".markdown-body");
  scrollToBottom();

  let streamedText = "";
  let latestCitations = [];
  let renderPending = false;

  const scheduleRender = (final = false) => {
    if (renderPending && !final) return;
    renderPending = true;
    requestAnimationFrame(async () => {
      await renderMarkdownInto(bodyEl, streamedText, {
        isStreaming: !final,
        onCitationClick: handleCitationClick,
        onRunCode: openSandboxWithCode,
      });
      renderPending = false;
      scrollToBottom();
    });
  };

  try {
    await streamChat(
      {
        conversation_id: state.conversationId,
        message: text,
        mode: state.mode,
        subject: document.getElementById("chatSubjectInput")?.value || "General",
        use_web_search: state.useWebSearch,
        strict_pdf_only: state.strictPdfOnly,
        image_b64: state.pendingImageB64,
        image_mime: state.pendingImageMime,
      },
      {
        onMeta: (meta) => {
          if (meta.conversation_id) state.conversationId = meta.conversation_id;
        },
        onCitations: (cits) => {
          latestCitations = cits;
          renderCitationsDrawer(cits);
        },
        onToken: (tok) => {
          streamedText += tok;
          scheduleRender(false);
        },
        onDone: async (donePayload) => {
          await renderMarkdownInto(bodyEl, streamedText, {
            isStreaming: false,
            onCitationClick: handleCitationClick,
            onRunCode: openSandboxWithCode,
          });
          populateAssistantFooter(card, streamedText, latestCitations, donePayload.telemetry || {});
          loadConversations();
        },
        onError: (errMsg) => {
          bodyEl.innerHTML = `<div class="badge badge-accent" style="margin-bottom:8px;">Provider Setup Needed</div><p>${errMsg}</p>`;
          const footer = card.querySelector(".message-footer");
          if (footer) footer.textContent = "Provider error — check API key or settings";
        },
      }
    );
  } catch (err) {
    bodyEl.innerHTML = `<p style="color: var(--danger);">${err.message}</p>`;
    const footer = card.querySelector(".message-footer");
    if (footer) footer.textContent = "Request failed";
  } finally {
    state.isStreaming = false;
    els.sendBtn.disabled = false;
    state.pendingImageB64 = null;
    els.attachmentPreview.style.display = "none";
    els.attachmentPreview.innerHTML = "";
  }
}

function setupModePills() {
  const pills = document.querySelectorAll(".mode-pill");
  const active = document.querySelector(".mode-pill.active");
  if (active) setTimeout(() => moveModeIndicator(active), 50);

  pills.forEach((btn) => {
    btn.addEventListener("click", () => {
      pills.forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      state.mode = btn.dataset.mode;
      moveModeIndicator(btn);
    });
  });

  window.addEventListener("resize", () => {
    const cur = document.querySelector(".mode-pill.active");
    if (cur) moveModeIndicator(cur);
  });
}

function setupPomodoro() {
  const display = document.getElementById("pomoDisplay");
  const toggleBtn = document.getElementById("pomoToggleBtn");
  const resetBtn = document.getElementById("pomoResetBtn");

  const renderTime = () => {
    const m = String(Math.floor(state.pomoSeconds / 60)).padStart(2, "0");
    const s = String(state.pomoSeconds % 60).padStart(2, "0");
    display.textContent = `${m}:${s}`;
  };

  toggleBtn.addEventListener("click", () => {
    if (state.pomoTimer) {
      clearInterval(state.pomoTimer);
      state.pomoTimer = null;
      toggleBtn.textContent = "Resume Focus";
      return;
    }
    toggleBtn.textContent = "Pause";
    state.pomoTimer = setInterval(async () => {
      state.pomoSeconds -= 1;
      renderTime();
      if (state.pomoSeconds <= 0) {
        clearInterval(state.pomoTimer);
        state.pomoTimer = null;
        toggleBtn.textContent = "Start Focus";
        state.pomoSeconds = 25 * 60;
        renderTime();
        showToast("25-minute focus session logged!");
        try {
          await apiJson("/api/study/sessions", {
            method: "POST",
            body: JSON.stringify({
              subject: document.getElementById("chatSubjectInput")?.value || "General",
              minutes: 25,
            }),
          });
        } catch {
          // Ignore offline
        }
      }
    }, 1000);
  });

  resetBtn.addEventListener("click", () => {
    clearInterval(state.pomoTimer);
    state.pomoTimer = null;
    state.pomoSeconds = 25 * 60;
    toggleBtn.textContent = "Start Focus";
    renderTime();
  });
}

async function checkProviderStatus() {
  try {
    const data = await apiJson("/api/status");
    const cfg = getSettings();
    const hasGroq = data.providers.groq_configured || Boolean(cfg.groqKey);
    const hasGemini = data.providers.gemini_configured || Boolean(cfg.geminiKey);
    els.providerStatusBox.innerHTML = `
      <div>Groq Free: <strong>${hasGroq ? "Ready" : "Add Key"}</strong></div>
      <div>Gemini Free: <strong>${hasGemini ? "Ready" : "Add Key"}</strong></div>
      <div>Ollama Offline: <strong>${data.providers.ollama_url}</strong></div>
      <div>Web/arXiv Search: <strong>${data.web_search_enabled ? "Active" : "Off"}</strong></div>
      <div>Access Gate: <strong>${data.passcode_required ? "Passcode Active" : "Open"}</strong></div>
    `;
  } catch {
    els.providerStatusBox.textContent = "Backend unreachable. Check Settings API URL.";
  }
}

function setupModalsAndSettings() {
  const settingsModal = document.getElementById("settingsModal");
  document.querySelectorAll(".masked-secret-input").forEach((el) => {
    const enableEdit = () => { el.readOnly = false; };
    el.addEventListener("focus", enableEdit);
    el.addEventListener("pointerdown", enableEdit);
  });

  document.getElementById("openSettingsBtn")?.addEventListener("click", () => {
    const cur = getSettings();
    document.getElementById("prefProviderSelect").value = cur.provider;
    document.getElementById("groqKeyInput").value = cur.groqKey;
    document.getElementById("geminiKeyInput").value = cur.geminiKey;
    document.getElementById("apiBaseInput").value = cur.apiBase;
    const codeInput = document.getElementById("accessCodeInput");
    if (codeInput) {
      codeInput.readOnly = true;
      codeInput.value = "";
      codeInput.placeholder = cur.accessCode
        ? "Unlocked for this tab session (enter new to change)"
        : "Enter access passcode...";
    }
    settingsModal.classList.add("open");
  });

  document.getElementById("saveSettingsBtn")?.addEventListener("click", () => {
    saveSettings({
      provider: document.getElementById("prefProviderSelect").value,
      groqKey: document.getElementById("groqKeyInput").value,
      geminiKey: document.getElementById("geminiKeyInput").value,
      apiBase: document.getElementById("apiBaseInput").value,
      accessCode: document.getElementById("accessCodeInput")?.value.trim() || "",
    });
    settingsModal.classList.remove("open");
    showToast("Settings saved locally");
    checkProviderStatus();
  });

  document.querySelectorAll(".close-modal-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById(btn.dataset.modal)?.classList.remove("open");
    });
  });
}

function setupUploadsAndTools() {
  const fileInput = document.getElementById("docFileInput");
  document.getElementById("triggerUploadBtn")?.addEventListener("click", () => fileInput.click());

  fileInput?.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    const subject = document.getElementById("docSubjectInput")?.value || "General";
    const fd = new FormData();
    fd.append("file", file);
    fd.append("subject", subject);
    showToast(`Indexing ${file.name}...`);
    try {
      await apiJson("/api/documents/upload", { method: "POST", body: fd });
      showToast(`Indexed ${file.name} into RAG store`);
      loadDocuments();
    } catch (err) {
      showToast(err.message);
    } finally {
      fileInput.value = "";
    }
  });

  // Image / Handwritten Notes OCR
  const ocrInput = document.getElementById("ocrFileInput");
  document.getElementById("ocrUploadBtn")?.addEventListener("click", () => ocrInput.click());
  ocrInput?.addEventListener("change", async () => {
    const file = ocrInput.files?.[0];
    if (!file) return;
    try {
      state.pendingImageB64 = await fileToBase64(file);
      state.pendingImageMime = file.type || "image/png";
      els.attachmentPreview.style.display = "block";
      els.attachmentPreview.innerHTML = `<span class="badge badge-ochre">Attached Image: ${file.name} (running free OCR...)</span>`;
      const ocrText = await extractTextFromImage(file);
      if (ocrText) {
        els.chatInput.value = `Solve / explain this scanned note:\n${ocrText}`;
        els.attachmentPreview.innerHTML = `<span class="badge badge-forest">OCR Extracted (${ocrText.length} chars) + Image Ready</span>`;
      }
    } catch (err) {
      showToast(err.message);
    } finally {
      ocrInput.value = "";
    }
  });

  // Generate Flashcards directly from current conversation topic
  document.getElementById("genFlashcardsBtn")?.addEventListener("click", async () => {
    const subject = document.getElementById("chatSubjectInput")?.value || "General";
    const lastText = Array.from(document.querySelectorAll(".message-assistant .markdown-body"))
      .map((el) => el.textContent)
      .slice(-2)
      .join("\n");
    showToast("Generating 5 SM-2 flashcards...");
    try {
      const res = await apiJson("/api/study/generate", {
        method: "POST",
        body: JSON.stringify({
          artifact_type: "flashcards",
          topic: subject,
          subject,
          source_text: lastText,
          count: 5,
        }),
      });
      showToast(`Created ${res.items?.length || 0} flashcards! View in Flashcards & Quiz.`);
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("exportMdBtn")?.addEventListener("click", () => {
    if (!state.conversationId) {
      showToast("Open or start a conversation first.");
      return;
    }
    window.open(apiUrl(`/api/chat/conversations/${state.conversationId}/export`), "_blank");
  });

  document.getElementById("printPdfBtn")?.addEventListener("click", () => window.print());
}

function init() {
  initTheme();
  registerPwa();
  refreshIcons();
  setupModePills();
  setupPomodoro();
  setupModalsAndSettings();
  setupUploadsAndTools();
  initCodeSandbox();
  setupVoiceInput(document.getElementById("voiceInputBtn"), els.chatInput);

  attachAutoAnimate(els.convList);
  attachAutoAnimate(els.docList);

  const user = getStoredUser();
  if (user?.name) {
    document.getElementById("authNavLabel").textContent = user.name.split(" ")[0];
  }

  // Sidebar collapse toggles
  document.getElementById("toggleLeftBtn")?.addEventListener("click", () => {
    els.shell.classList.toggle("left-collapsed");
    els.backdrop.classList.toggle("open", !els.shell.classList.contains("left-collapsed"));
  });
  document.getElementById("toggleRightBtn")?.addEventListener("click", () => {
    els.shell.classList.toggle("right-collapsed");
  });
  els.backdrop?.addEventListener("click", () => {
    els.shell.classList.add("left-collapsed");
    els.backdrop.classList.remove("open");
  });

  if (window.innerWidth <= 820) {
    els.shell.classList.add("left-collapsed", "right-collapsed");
  }

  // Toggle chips
  const webBtn = document.getElementById("webToggleBtn");
  webBtn?.addEventListener("click", () => {
    state.useWebSearch = !state.useWebSearch;
    webBtn.classList.toggle("active", state.useWebSearch);
  });

  const strictBtn = document.getElementById("strictPdfBtn");
  strictBtn?.addEventListener("click", () => {
    state.strictPdfOnly = !state.strictPdfOnly;
    strictBtn.classList.toggle("accent-active", state.strictPdfOnly);
    showToast(state.strictPdfOnly ? "Strict PDF-Only Mode ON" : "Strict PDF-Only Mode OFF");
  });

  // New chat & starters
  document.getElementById("newChatBtn")?.addEventListener("click", () => {
    state.conversationId = null;
    els.chatColumn.innerHTML = "";
    if (els.welcomeCard) {
      els.welcomeCard.style.display = "block";
      els.chatColumn.appendChild(els.welcomeCard);
    }
    renderCitationsDrawer([]);
    loadConversations();
  });

  document.querySelectorAll(".starter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.dataset.mode) {
        document.querySelector(`.mode-pill[data-mode="${btn.dataset.mode}"]`)?.click();
      }
      if (btn.dataset.web === "true" && !state.useWebSearch) {
        webBtn?.click();
      }
      sendMessage(btn.dataset.prompt);
    });
  });

  // History search
  document.getElementById("historySearchInput")?.addEventListener("input", (e) => {
    loadConversations(e.target.value);
  });

  // Send button & Enter key
  els.sendBtn?.addEventListener("click", () => sendMessage());
  els.chatInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  loadConversations();
  loadDocuments();
  checkProviderStatus();
}

document.addEventListener("DOMContentLoaded", init);
