/**
 * Free Voice Input (Web Speech API + automatic MediaRecorder -> Groq Whisper fallback),
 * Browser Read-Aloud (speechSynthesis), and Client-Side OCR (Tesseract.js).
 */

import { apiJson } from "./api-client.js";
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

function resetSpeakBtn(btn) {
  if (!btn) return;
  btn.innerHTML = `<i data-lucide="volume-2"></i> Listen`;
  refreshIcons();
}

export function speakText(text, btn = null) {
  if (!("speechSynthesis" in window)) {
    showToast("Text-to-speech is not supported in this browser.");
    return;
  }

  if (window.speechSynthesis.speaking || window.speechSynthesis.pending) {
    window.speechSynthesis.cancel();
    if (activeSpeakBtn) resetSpeakBtn(activeSpeakBtn);
    const wasSame = activeSpeakBtn === btn;
    activeSpeakBtn = null;
    if (wasSame) {
      showToast("Stopped reading aloud");
      return;
    }
  }

  const voices = window.speechSynthesis.getVoices();
  const clean = text.replace(/```[\s\S]*?```/g, " code block omitted ").replace(/[#*`$>]/g, " ").trim();
  if (!clean) return;

  const utter = new SpeechSynthesisUtterance(clean.slice(0, 2500));
  utter.rate = 1.0;
  if (voices.length > 0) {
    const enVoice = voices.find((v) => v.lang?.startsWith("en")) || voices[0];
    utter.voice = enVoice;
  }

  activeSpeakBtn = btn;
  if (btn) {
    btn.innerHTML = `<i data-lucide="square"></i> Stop`;
    refreshIcons();
  }

  utter.onend = () => {
    if (activeSpeakBtn === btn) {
      resetSpeakBtn(btn);
      activeSpeakBtn = null;
    }
  };
  utter.onerror = () => {
    if (activeSpeakBtn === btn) {
      resetSpeakBtn(btn);
      activeSpeakBtn = null;
    }
    showToast("Audio playback blocked in preview. Open http://127.0.0.1:8000 in Chrome/Edge for voice playback.", 4200);
  };

  window.speechSynthesis.speak(utter);
  if (!voices.length) {
    showToast("Reading aloud (if muted in IDE preview, open in Chrome/Edge)");
  } else {
    showToast("Reading answer aloud (click Stop to pause)");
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
