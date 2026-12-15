/**
 * Free Voice Input (Web Speech API + automatic MediaRecorder -> Groq Whisper fallback),
 * Browser Read-Aloud (speechSynthesis), and Client-Side OCR (Tesseract.js).
 */

import { apiAudioBlob, apiJson } from "./api-client.js";
import { refreshIcons, showToast } from "./config.js";

function setMicLabel(micBtn, active, labelText = "Voice") {
  micBtn.classList.toggle("recording-active", active);
  micBtn.innerHTML = `<i data-lucide="${active ? "square" : "mic"}"></i> ${labelText}`;
  refreshIcons();
}

export function setupVoiceInput(micBtn, targetInput) {
  if (!micBtn || !targetInput) return;
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  let recognition = null;
  let mediaRecorder = null;
  let mediaStream = null;
  let recordedChunks = [];
  let mode = null; // "speech" | "whisper" | null

  const stopTracks = () => {
    if (mediaStream) {
      mediaStream.getTracks().forEach((t) => t.stop());
      mediaStream = null;
    }
  };

  const startWhisperRecording = async () => {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
      showToast("Microphone recording is unavailable in this browser. Open in Chrome or Edge.");
      return;
    }
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      const msg =
        err?.name === "NotAllowedError" || err?.name === "PermissionDeniedError"
          ? "Microphone permission blocked. Allow mic access in your browser address bar."
          : err?.name === "NotFoundError"
          ? "No microphone detected on this device."
          : `Microphone error: ${err?.message || "unable to access mic"}`;
      showToast(msg, 4200);
      return;
    }

    recordedChunks = [];
    const mimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
    mediaRecorder = mimeType ? new MediaRecorder(mediaStream, { mimeType }) : new MediaRecorder(mediaStream);

    mediaRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) recordedChunks.push(e.data);
    };

    mediaRecorder.onstop = async () => {
      stopTracks();
      mode = null;
      setMicLabel(micBtn, false, "Voice");
      const blob = new Blob(recordedChunks, { type: mimeType || "audio/webm" });
      if (blob.size < 300) {
        showToast("Recording too short — hold or speak for at least 1 second.");
        return;
      }
      showToast("Transcribing voice with Groq Whisper...");
      try {
        const fd = new FormData();
        fd.append("file", blob, "voice.webm");
        const res = await apiJson("/api/chat/transcribe", { method: "POST", body: fd });
        const transcript = (res.text || "").trim();
        if (transcript) {
          const base = targetInput.value.trim();
          targetInput.value = base ? `${base} ${transcript}` : transcript;
          targetInput.focus();
          showToast("Voice transcribed!");
        } else {
          showToast("No speech detected in recording.");
        }
      } catch (err) {
        showToast(err.message, 4200);
      }
    };

    mode = "whisper";
    mediaRecorder.start();
    setMicLabel(micBtn, true, "Stop Mic");
    showToast("Recording... speak now, then click Stop Mic");
  };

  micBtn.addEventListener("click", () => {
    if (mode === "speech" && recognition) {
      recognition.stop();
      return;
    }
    if (mode === "whisper" && mediaRecorder && mediaRecorder.state === "recording") {
      mediaRecorder.stop();
      return;
    }

    if (!SpeechRecognition) {
      startWhisperRecording();
      return;
    }

    let fellBackToWhisper = false;
    recognition = new SpeechRecognition();
    recognition.lang = "en-US";
    recognition.interimResults = true;
    recognition.continuous = false;

    const baseText = targetInput.value.trim();

    recognition.onstart = () => {
      mode = "speech";
      setMicLabel(micBtn, true, "Listening...");
      showToast("Listening... speak your question");
    };

    recognition.onresult = (event) => {
      let transcript = "";
      for (let i = 0; i < event.results.length; i++) {
        transcript += event.results[i][0].transcript;
      }
      targetInput.value = baseText ? `${baseText} ${transcript}` : transcript;
    };

    recognition.onerror = (event) => {
      const code = event?.error || "unknown";
      mode = null;
      setMicLabel(micBtn, false, "Voice");

      if (code === "network" || code === "service-not-allowed") {
        fellBackToWhisper = true;
        showToast("Browser speech service unavailable — switching to Groq Whisper mic...");
        startWhisperRecording();
        return;
      }
      if (code === "not-allowed" || code === "permission-denied") {
        showToast("Microphone permission denied. Allow mic in browser site settings.", 4200);
        return;
      }
      if (code === "audio-capture") {
        showToast("No microphone found on this device.", 3800);
        return;
      }
      if (code === "no-speech") {
        showToast("No speech heard — try speaking closer to your microphone.");
        return;
      }
      if (code !== "aborted") {
        showToast(`Voice input error (${code}).`);
      }
    };

    recognition.onend = () => {
      if (!fellBackToWhisper) {
        mode = null;
        setMicLabel(micBtn, false, "Voice");
      }
    };

    try {
      recognition.start();
    } catch {
      startWhisperRecording();
    }
  });
}

let activeSpeakBtn = null;
let activeAudio = null;
let activeAudioUrl = null;
let activeTtsAbort = null;

function setSpeakBtnState(btn, isActive, label = "Listen") {
  if (!btn) return;
  btn.innerHTML = `<i data-lucide="${isActive ? "square" : "volume-2"}"></i> ${label}`;
  refreshIcons();
}

function stopAllPlayback() {
  if (activeTtsAbort) {
    activeTtsAbort.abort();
    activeTtsAbort = null;
  }
  if (activeAudio) {
    activeAudio.pause();
    activeAudio.src = "";
    activeAudio = null;
  }
  if (activeAudioUrl) {
    URL.revokeObjectURL(activeAudioUrl);
    activeAudioUrl = null;
  }
  if ("speechSynthesis" in window && (window.speechSynthesis.speaking || window.speechSynthesis.pending)) {
    window.speechSynthesis.cancel();
  }
  window.__platoActiveUtterance = null;
  if (activeSpeakBtn) {
    setSpeakBtnState(activeSpeakBtn, false, "Listen");
    activeSpeakBtn = null;
  }
}

function speakViaBrowserSynthesis(cleanText, btn) {
  if (!("speechSynthesis" in window)) {
    setSpeakBtnState(btn, false, "Listen");
    activeSpeakBtn = null;
    showToast("Text-to-speech is unavailable offline in this browser.");
    return;
  }

  const voices = window.speechSynthesis.getVoices();
  const utter = new SpeechSynthesisUtterance(cleanText.slice(0, 600));
  utter.rate = 1.0;
  if (voices.length > 0) {
    const localEn = voices.find((v) => v.localService && v.lang?.startsWith("en"));
    const anyEn = voices.find((v) => v.lang?.startsWith("en"));
    utter.voice = localEn || anyEn || voices[0];
  }
  window.__platoActiveUtterance = utter;

  utter.onend = () => {
    window.__platoActiveUtterance = null;
    if (activeSpeakBtn === btn) {
      setSpeakBtnState(btn, false, "Listen");
      activeSpeakBtn = null;
    }
  };
  utter.onerror = () => {
    window.__platoActiveUtterance = null;
    if (activeSpeakBtn === btn) {
      setSpeakBtnState(btn, false, "Listen");
      activeSpeakBtn = null;
    }
    showToast("Audio playback blocked in preview. Open http://127.0.0.1:8000 in Chrome/Edge.", 4200);
  };

  window.speechSynthesis.speak(utter);
  showToast("Reading answer aloud via browser voice...");
}

export async function speakText(text, btn = null) {
  const wasSame = Boolean(btn && activeSpeakBtn === btn);
  stopAllPlayback();
  if (wasSame) {
    showToast("Stopped reading aloud");
    return;
  }

  const clean = text
    .replace(/```[\s\S]*?```/g, " code block omitted. ")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[#*`$>|]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!clean) return;

  activeSpeakBtn = btn;
  setSpeakBtnState(btn, true, "Stop");

  const controller = new AbortController();
  activeTtsAbort = controller;
  const audio = new Audio();
  activeAudio = audio;

  showToast("Preparing voice playback...");
  try {
    const blob = await apiAudioBlob("/api/chat/tts", { text: clean.slice(0, 1800) }, controller.signal);
    if (controller.signal.aborted || activeAudio !== audio) return;

    const url = URL.createObjectURL(blob);
    activeAudioUrl = url;
    audio.src = url;

    audio.onended = () => {
      if (activeAudio === audio) {
        stopAllPlayback();
      }
    };
    audio.onerror = () => {
      if (activeAudio === audio) {
        stopAllPlayback();
        showToast("Audio playback failed in this browser preview.", 3800);
      }
    };

    await audio.play();
    showToast("Reading answer aloud (click Stop to pause)");
  } catch (err) {
    if (err?.name === "AbortError") return;
    if (activeAudio === audio) {
      activeAudio = null;
    }
    if (activeTtsAbort === controller) {
      activeTtsAbort = null;
    }
    // Fallback to browser synthesis (useful when offline or if audio.play() fails)
    speakViaBrowserSynthesis(clean, btn);
  }
}

export async function extractTextFromImage(file) {
  if (!window.Tesseract) {
    throw new Error("Tesseract OCR library is still loading.");
  }
  showToast("Scanning image text locally in browser (0 cost)...");
  const result = await window.Tesseract.recognize(file, "eng");
  return (result?.data?.text || "").trim();
}

export function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}
