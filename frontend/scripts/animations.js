/**
 * Tactile motion choreography using GSAP Core & @formkit/auto-animate (100% Free).
 */

const prefersReducedMotion = () =>
  window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export async function attachAutoAnimate(element) {
  if (!element || prefersReducedMotion()) return;
  try {
    const mod = await import("https://cdn.jsdelivr.net/npm/@formkit/auto-animate@0.8.2/index.mjs");
    if (typeof mod.default === "function") {
      mod.default(element, { duration: 190, easing: "ease-out" });
    }
  } catch {
    // Graceful no-op if CDN unavailable offline
  }
}

export function moveModeIndicator(activeBtn) {
  const indicator = document.getElementById("modePillIndicator");
  if (!indicator || !activeBtn) return;

  const left = activeBtn.offsetLeft;
  const width = activeBtn.offsetWidth;

  if (window.gsap && !prefersReducedMotion()) {
    window.gsap.to(indicator, {
      x: left - 3,
      width,
      duration: 0.24,
      ease: "power3.out",
    });
  } else {
    indicator.style.transform = `translateX(${left - 3}px)`;
    indicator.style.width = `${width}px`;
  }
}

export function animateMessageReveal(el) {
  if (!el || prefersReducedMotion()) return;
  if (window.gsap) {
    window.gsap.fromTo(
      el,
      { opacity: 0, y: 10 },
      { opacity: 1, y: 0, duration: 0.26, ease: "power2.out" }
    );
  }
}

export function pulseCitationCard(index) {
  const card = document.querySelector(`.source-card[data-citation-index="${index}"]`);
  if (!card) return;
  card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  card.classList.remove("highlight-pulse");
  void card.offsetWidth;
  card.classList.add("highlight-pulse");
}
