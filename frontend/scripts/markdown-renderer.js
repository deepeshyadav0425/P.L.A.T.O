/**
 * Academic Markdown renderer: Marked + DOMPurify + KaTeX + Highlight.js + Mermaid + Citation pills.
 */

import { showToast, refreshIcons } from "./config.js";

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function protectMath(text) {
  const codeTokens = [];
  const mathTokens = [];

  const stashCode = (raw) => {
    const key = `@@CODE_TOKEN_${codeTokens.length}@@`;
    codeTokens.push(raw);
    return key;
  };
  const stashMath = (raw) => {
    const key = `@@MATH_TOKEN_${mathTokens.length}@@`;
    mathTokens.push(raw);
    return key;
  };

  // Protect fenced and inline code first so code delimiters are never treated as math
  let out = text.replace(/```[\s\S]*?```/g, stashCode);
  out = out.replace(/`[^`\n]+`/g, stashCode);

  // Protect both $...$ / $$...$$ and \(...\) / \[...\] before Marked processes backslashes
  out = out.replace(/\$\$[\s\S]+?\$\$/g, stashMath);
  out = out.replace(/\\\[[\s\S]+?\\\]/g, stashMath);
  out = out.replace(/(?<!\$)\$(?!\$)([^\n$]+?)\$(?!\$)/g, stashMath);
  out = out.replace(/\\\(([^\n]+?)\\\)/g, stashMath);

  out = out.replace(/@@CODE_TOKEN_(\d+)@@/g, (_, idx) => codeTokens[Number(idx)] || "");
  return { out, tokens: mathTokens };
}

function restoreMath(html, tokens) {
  return html.replace(/@@MATH_TOKEN_(\d+)@@/g, (_, idx) => tokens[Number(idx)] || "");
}

function injectCitationButtons(html) {
  // Turn [1], [2] outside of HTML attributes into clickable citation pills
  return html.replace(/\[(\d{1,2})\](?![(\w])/g, (_, num) => {
    return `<button class="citation-pill" type="button" data-cite-index="${num}" title="Inspect source [${num}]">${num}</button>`;
  });
}

export async function renderMarkdownInto(container, rawText, options = {}) {
  const { onCitationClick, onRunCode } = options;
  const { out: mathSafe, tokens } = protectMath(rawText || "");

  if (window.marked) {
    window.marked.setOptions({
      gfm: true,
      breaks: true,
    });
  }

  let html = window.marked ? window.marked.parse(mathSafe) : `<p>${escapeHtml(mathSafe)}</p>`;
  html = restoreMath(html, tokens);
  if (window.DOMPurify) {
    html = window.DOMPurify.sanitize(html, {
      ADD_TAGS: ["button"],
      ADD_ATTR: ["data-cite-index", "type", "title"],
    });
  }
  html = injectCitationButtons(html);
  container.innerHTML = html;

  // Render KaTeX math
  if (window.renderMathInElement) {
    try {
      window.renderMathInElement(container, {
        delimiters: [
          { left: "$$", right: "$$", display: true },
          { left: "$", right: "$", display: false },
          { left: "\\(", right: "\\)", display: false },
          { left: "\\[", right: "\\]", display: true },
        ],
        throwOnError: false,
      });
    } catch {
      // Ignore partial streaming LaTeX syntax until complete
    }
  }

  // Upgrade fenced code blocks & Mermaid diagrams
  const codeBlocks = container.querySelectorAll("pre > code");
  for (const codeEl of codeBlocks) {
    const preEl = codeEl.parentElement;
    const cls = codeEl.className || "";
    const langMatch = cls.match(/language-([\w-]+)/);
    const lang = langMatch ? langMatch[1].toLowerCase() : "text";
    const codeText = codeEl.textContent || "";

    if (lang === "mermaid" && window.mermaid && !options.isStreaming) {
      const wrap = document.createElement("div");
      wrap.className = "mermaid-wrap";
      preEl.replaceWith(wrap);
      try {
        const uid = `mmd_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
        const { svg } = await window.mermaid.render(uid, codeText.trim(), wrap);
        wrap.innerHTML = svg;
        const svgEl = wrap.querySelector("svg");
        const innerG = svgEl?.querySelector("g");
        if (svgEl && innerG) {
          const bbox = innerG.getBBox();
          if (bbox.width > 0 && bbox.height > 0) {
            const pad = 16;
            const vbW = bbox.width + pad * 2;
            const vbH = bbox.height + pad * 2;
            svgEl.setAttribute("viewBox", `${bbox.x - pad} ${bbox.y - pad} ${vbW} ${vbH}`);
            svgEl.removeAttribute("height");
            svgEl.setAttribute("width", String(Math.ceil(vbW)));
            svgEl.style.maxWidth = "100%";
            svgEl.style.height = "auto";
          }
        }
      } catch {
        wrap.innerHTML = `<pre><code>${escapeHtml(codeText)}</code></pre>`;
      }
      continue;
    }

    if (window.hljs) {
      try {
        if (lang !== "text" && window.hljs.getLanguage(lang)) {
          const res = window.hljs.highlight(codeText, { language: lang, ignoreIllegals: true });
          codeEl.innerHTML = res.value;
          codeEl.classList.add("hljs");
        } else {
          const auto = window.hljs.highlightAuto(codeText);
          codeEl.innerHTML = auto.value;
          codeEl.classList.add("hljs");
        }
      } catch {
        // Fallback plain
      }
    }

    const wrap = document.createElement("div");
    wrap.className = "code-block-wrap";
    const header = document.createElement("div");
    header.className = "code-block-header";
    header.innerHTML = `<span>${escapeHtml(lang)}</span>`;

    const actions = document.createElement("div");
    actions.className = "code-block-actions";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "btn btn-sm";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", async () => {
      await navigator.clipboard.writeText(codeText);
      showToast("Code copied to clipboard");
    });
    actions.appendChild(copyBtn);

    if (["python", "py", "html"].includes(lang) && onRunCode) {
      const runBtn = document.createElement("button");
      runBtn.type = "button";
      runBtn.className = "btn btn-sm btn-forest";
      runBtn.textContent = "Run in Sandbox";
      runBtn.addEventListener("click", () => onRunCode(lang === "py" ? "python" : lang, codeText));
      actions.appendChild(runBtn);
    }

    header.appendChild(actions);
    preEl.replaceWith(wrap);
    wrap.appendChild(header);
    wrap.appendChild(preEl);
  }

  // Bind citation pills
  if (onCitationClick) {
    container.querySelectorAll(".citation-pill").forEach((btn) => {
      btn.addEventListener("click", () => onCitationClick(Number(btn.dataset.citeIndex)));
    });
  }

  refreshIcons();
}
