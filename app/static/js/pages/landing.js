import { mountHeroField } from "../components/hero-field.js";
import { prefersReducedMotion } from "../motion.js";

export function init() {
  mountHeroField(document.querySelector("[data-hero-field]"));

  // Threshold gauge: needle sweeps to the "approaching" zone as the section scrolls in.
  const needle = document.querySelector("[data-gauge-needle]");
  if (needle && !prefersReducedMotion()) {
    gsap.fromTo(needle, { rotate: -90 }, {
      rotate: needle.dataset.angle ? +needle.dataset.angle : 50, ease: "elastic.out(1, 0.5)", duration: 2,
      transformOrigin: "50% 100%",
      scrollTrigger: { trigger: needle.closest("section"), start: "top 70%", once: true },
    });
  } else if (needle) {
    needle.style.transform = `rotate(${needle.dataset.angle || 50}deg)`;
  }

  // Pipeline nodes light up in sequence, scrubbed by scroll.
  const nodes = gsap.utils.toArray("[data-pipeline-node]");
  if (nodes.length && !prefersReducedMotion()) {
    const tl = gsap.timeline({ scrollTrigger: { trigger: "[data-pipeline]", start: "top 75%", end: "bottom 55%", scrub: 0.5 } });
    nodes.forEach((n, i) => tl.to(n, { borderColor: "rgb(var(--primary) / 0.5)", backgroundColor: "rgb(var(--primary-soft))", duration: 1 }, i * 0.6));
  }
}
