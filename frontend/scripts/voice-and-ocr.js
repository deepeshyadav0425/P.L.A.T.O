/**
 * Free Browser Voice Input/Output (Web Speech API) & Client-Side OCR (Tesseract.js).
 */

import { showToast } from "./config.js";

export function setupVoiceInput(micBtn, targetInput) {
  if (!micBtn || !targetInput) return;
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  if (!SpeechRecognition) {
    micBtn.addEventListener("click", () => {
      showToast("Voice input requires Chrome, Edge, or a browser supporting Web Speech API.");
    });
    return;
  }

  let recognition = null;
  let listening = false;

  micBtn.addEventListener("click", () => {
    if (listening && recognition) {
      recognition.stop();
      return;
    }
    recognition = new SpeechRecognition();
    recognition.lang = "en-US";
    recognition.interimResults = true;
    recognition.continuous = false;

    const baseText = targetInput.value.trim();

    recognition.onstart = () => {
      listening = true;
      micBtn.classList.add("recording-active");
      showToast("Listening... speak your question");
    };

    recognition.onresult = (event) => {
      let transcript = "";
      for (let i = 0; i < event.results.length; i++) {
        transcript += event.results[i][0].transcript;
      }
      targetInput.value = baseText ? `${baseText} ${transcript}` : transcript;
    };

    recognition.onerror = () => {
      listening = false;
      micBtn.classList.remove("recording-active");
      showToast("Voice recognition stopped or microphone permission denied.");
    };

    recognition.onend = () => {
      listening = false;
      micBtn.classList.remove("recording-active");
    };

    recognition.start();
  });
}

export function speakText(text) {
  if (!("speechSynthesis" in window)) {
    showToast("Text-to-speech is not supported in this browser.");
    return;
  }
  if (window.speechSynthesis.speaking) {
    window.speechSynthesis.cancel();
    showToast("Stopped reading aloud");
    return;
  }
  const clean = text.replace(/```[\s\S]*?```/g, " code block omitted ").replace(/[#*`$>]/g, " ");
  const utter = new SpeechSynthesisUtterance(clean.slice(0, 2500));
  utter.rate = 1.0;
  window.speechSynthesis.speak(utter);
  showToast("Reading answer aloud (click again to stop)");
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
