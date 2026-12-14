/**
 * Study Studio Controller: SM-2 3D Flashcards, AI Quiz Generator & Chart.js Analytics.
 */

import { apiJson, apiUrl } from "./api-client.js";
import { refreshIcons, registerPwa, showToast } from "./config.js";
import { initTheme } from "./theme.js";

let flashcards = [];
let currentIdx = 0;
let chartInstance = null;

function renderCurrentCard() {
  const inner = document.getElementById("flashcardInner");
  const frontEl = document.getElementById("cardFrontText");
  const backEl = document.getElementById("cardBackText");
  const subjectEl = document.getElementById("cardSubjectBadge");
  const counterEl = document.getElementById("cardCounter");
  const dueBadge = document.getElementById("dueCountBadge");

  inner.classList.remove("flipped");
  dueBadge.textContent = `${flashcards.length} Cards`;

  if (!flashcards.length) {
    counterEl.textContent = "0 / 0";
    subjectEl.textContent = "Empty";
    frontEl.textContent = "No flashcards yet. Generate or add one on the right!";
    backEl.textContent = "";
    return;
  }

  if (currentIdx >= flashcards.length) currentIdx = 0;
  const card = flashcards[currentIdx];
  counterEl.textContent = `${currentIdx + 1} / ${flashcards.length}`;
  subjectEl.textContent = card.subject;
  frontEl.textContent = card.front;
  backEl.textContent = card.back;
}

async function loadFlashcards() {
  try {
    const data = await apiJson("/api/study/flashcards");
    flashcards = data.flashcards || [];
    renderCurrentCard();
  } catch (err) {
    showToast(err.message);
  }
}

function renderQuiz(questions) {
  const section = document.getElementById("quizSection");
  const container = document.getElementById("quizContainer");
  const scoreBadge = document.getElementById("quizScoreBadge");

  section.style.display = "block";
  container.innerHTML = "";

  let answered = 0;
  let score = 0;
  scoreBadge.textContent = `Score: 0 / ${questions.length}`;

  questions.forEach((q, qIdx) => {
    const block = document.createElement("div");
    block.style.marginBottom = "18px";
    block.innerHTML = `<p style="font-weight: 600; margin-bottom: 8px;">${qIdx + 1}. ${q.question}</p>`;
    const expEl = document.createElement("p");
    expEl.style.fontSize = "0.82rem";
    expEl.style.color = "var(--text-secondary)";
    expEl.style.display = "none";

    let locked = false;
    (q.options || []).forEach((opt, optIdx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "quiz-option";
      btn.textContent = opt;
      btn.addEventListener("click", () => {
        if (locked) return;
        locked = true;
        answered += 1;
        if (optIdx === q.correct_index) {
          btn.classList.add("correct");
          score += 1;
        } else {
          btn.classList.add("wrong");
          const allBtns = block.querySelectorAll(".quiz-option");
          allBtns[q.correct_index]?.classList.add("correct");
        }
        expEl.textContent = q.explanation || "";
        expEl.style.display = "block";
        scoreBadge.textContent = `Score: ${score} / ${questions.length}`;

        if (answered === questions.length && score / questions.length >= 0.7 && window.confetti) {
          window.confetti({ particleCount: 60, spread: 65, origin: { y: 0.7 } });
        }
      });
      block.appendChild(btn);
    });

    block.appendChild(expEl);
    container.appendChild(block);
  });

  section.scrollIntoView({ behavior: "smooth" });
}

async function loadStudyChart() {
  const canvas = document.getElementById("studyChartCanvas");
  if (!canvas || !window.Chart) return;
  try {
    const data = await apiJson("/api/study/sessions");
    const rows = data.by_subject || [];
    const labels = rows.length ? rows.map((r) => r.subject) : ["Operating Systems", "DBMS", "Algorithms"];
    const values = rows.length ? rows.map((r) => r.total_minutes) : [50, 25, 25];

    if (chartInstance) chartInstance.destroy();
    chartInstance = new window.Chart(canvas, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Focused Minutes",
            data: values,
            backgroundColor: ["#C4552D", "#1F4E3D", "#D99B26", "#635E54"],
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
      },
    });
  } catch {
    // Ignore chart error offline
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  registerPwa();
  refreshIcons();
  loadFlashcards();
  loadStudyChart();

  document.getElementById("flashcardScene")?.addEventListener("click", () => {
    document.getElementById("flashcardInner")?.classList.toggle("flipped");
  });

  document.querySelectorAll(".sm2-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!flashcards.length) return;
      const card = flashcards[currentIdx];
      try {
        const res = await apiJson(`/api/study/flashcards/${card.id}/review`, {
          method: "POST",
          body: JSON.stringify({ quality: Number(btn.dataset.q) }),
        });
        showToast(`Scheduled next review in ${res.flashcard.interval_days} day(s)`);
        currentIdx = (currentIdx + 1) % flashcards.length;
        renderCurrentCard();
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  document.getElementById("addManualCardBtn")?.addEventListener("click", async () => {
    const front = document.getElementById("manualFrontInput").value.trim();
    const back = document.getElementById("manualBackInput").value.trim();
    const subject = document.getElementById("genSubjectInput").value.trim() || "General";
    if (!front || !back) return;
    try {
      await apiJson("/api/study/flashcards", {
        method: "POST",
        body: JSON.stringify({ subject, front, back }),
      });
      document.getElementById("manualFrontInput").value = "";
      document.getElementById("manualBackInput").value = "";
      showToast("Flashcard saved");
      loadFlashcards();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("generateArtifactBtn")?.addEventListener("click", async () => {
    const topic = document.getElementById("genTopicInput").value.trim();
    const subject = document.getElementById("genSubjectInput").value.trim() || "General";
    const artifact_type = document.getElementById("genTypeSelect").value;
    showToast("Generating study materials...");
    try {
      const res = await apiJson("/api/study/generate", {
        method: "POST",
        body: JSON.stringify({ artifact_type, topic: topic || subject, subject, count: 5 }),
      });
      if (artifact_type === "quiz") {
        renderQuiz(res.items || []);
      } else {
        showToast(`Generated ${res.items?.length || 0} new flashcards!`);
        loadFlashcards();
      }
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("exportAnkiBtn")?.addEventListener("click", () => {
    window.open(apiUrl("/api/study/flashcards/export/anki"), "_blank");
  });

  document.getElementById("logSampleSessionBtn")?.addEventListener("click", async () => {
    const subject = document.getElementById("genSubjectInput").value.trim() || "General";
    try {
      await apiJson("/api/study/sessions", {
        method: "POST",
        body: JSON.stringify({ subject, minutes: 25 }),
      });
      showToast(`Logged 25m focus session for ${subject}`);
      loadStudyChart();
    } catch (err) {
      showToast(err.message);
    }
  });
});
