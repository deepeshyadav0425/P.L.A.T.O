/**
 * 100% Free Client-Side Code Execution Sandbox:
 * - Python via Pyodide (WebAssembly, lazy-loaded on first run)
 * - HTML / CSS / JS via sandboxed iframe
 */

let pyodideInstance = null;
let pyodideLoadingPromise = null;

async function ensurePyodide(outputEl) {
  if (pyodideInstance) return pyodideInstance;
  if (pyodideLoadingPromise) return pyodideLoadingPromise;

  outputEl.textContent = "Loading Python WebAssembly runtime (Pyodide) for first run...";
  pyodideLoadingPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js";
    script.onload = async () => {
      try {
        pyodideInstance = await window.loadPyodide();
        resolve(pyodideInstance);
      } catch (err) {
        reject(err);
      }
    };
    script.onerror = () => reject(new Error("Failed to load Pyodide CDN."));
    document.head.appendChild(script);
  });
  return pyodideLoadingPromise;
}

export function initCodeSandbox() {
  const modal = document.getElementById("sandboxModal");
  const openBtn = document.getElementById("openSandboxBtn");
  const runBtn = document.getElementById("runSandboxBtn");
  const langSelect = document.getElementById("sandboxLangSelect");
  const editor = document.getElementById("sandboxEditor");
  const outputEl = document.getElementById("sandboxOutput");
  const iframeEl = document.getElementById("sandboxIframe");

  if (!modal || !runBtn) return;

  if (openBtn) {
    openBtn.addEventListener("click", () => modal.classList.add("open"));
  }

  runBtn.addEventListener("click", async () => {
    const lang = langSelect.value;
    const code = editor.value;

    if (lang === "html") {
      outputEl.style.display = "none";
      iframeEl.style.display = "block";
      iframeEl.srcdoc = code;
      return;
    }

    iframeEl.style.display = "none";
    outputEl.style.display = "block";
    try {
      const py = await ensurePyodide(outputEl);
      const wrapped = `
import sys, io
_buf = io.StringIO()
sys.stdout = _buf
sys.stderr = _buf
try:
${code
  .split("\n")
  .map((line) => "    " + line)
  .join("\n")}
except Exception as _e:
    print(f"{type(_e).__name__}: {_e}")
finally:
    sys.stdout = sys.__stdout__
    sys.stderr = sys.__stderr__
_buf.getvalue()
`;
      const result = await py.runPythonAsync(wrapped);
      outputEl.textContent = result || "(Program finished with no stdout output)";
    } catch (err) {
      outputEl.textContent = `Execution Error: ${err.message}`;
    }
  });
}

export function openSandboxWithCode(lang, code) {
  const modal = document.getElementById("sandboxModal");
  const langSelect = document.getElementById("sandboxLangSelect");
  const editor = document.getElementById("sandboxEditor");
  if (!modal || !langSelect || !editor) return;

  langSelect.value = lang === "html" ? "html" : "python";
  editor.value = code;
  modal.classList.add("open");
}
