// GSAP motion system: page entrance, ScrollTrigger reveals, count-ups, split-text,
// magnetic buttons, spotlight cards and page transitions. Everything is skipped
// (content shown immediately) when the user prefers reduced motion.
import { dur, ease, prefersReducedMotion } from "./motion.js";

const reduced = prefersReducedMotion();

function showAll() {
  document.querySelectorAll("[data-animate]").forEach((el) => (el.style.opacity = 1));
  document.querySelectorAll("[data-count]").forEach((el) => (el.textContent = formatCount(el, +el.dataset.count)));
}

function formatCount(el, value) {
  const decimals = +(el.dataset.decimals ?? 0);
  return new Intl.NumberFormat("en-IN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(value)
    + (el.dataset.suffix ?? "");
}

/** Split [data-split] headings into words that slide up from a mask. */
function splitWords(root) {
  root.querySelectorAll("[data-split]").forEach((el) => {
    if (el.dataset.splitDone) return;
    const walk = (node) => {
      [...node.childNodes].forEach((child) => {
        if (child.nodeType === Node.TEXT_NODE) {
          const frag = document.createDocumentFragment();
          child.textContent.split(/(\s+)/).forEach((part) => {
            if (!part) return;
            if (/^\s+$/.test(part)) return frag.append(document.createTextNode(part));
            const outer = document.createElement("span");
            outer.className = "split-word";
            const inner = document.createElement("span");
            inner.textContent = part;
            outer.append(inner);
            frag.append(outer);
          });
          child.replaceWith(frag);
        } else if (child.nodeType === Node.ELEMENT_NODE) {
          walk(child);
        }
      });
    };
    walk(el);
    el.setAttribute("aria-label", el.textContent.replace(/\s+/g, " ").trim());
    el.dataset.splitDone = "1";
  });
}

export function pageEntrance() {
  if (reduced) return showAll();
  splitWords(document);
  const tl = gsap.timeline({ defaults: { ease: ease.out, duration: dur.base } });
  const q = (sel) => gsap.utils.toArray(sel);

  tl.to(".page-curtain", { opacity: 0, duration: 0.3 }, 0);
  if (q('[data-animate="nav"]').length) tl.fromTo('[data-animate="nav"]', { y: -14, opacity: 0 }, { y: 0, opacity: 1, stagger: 0.06 }, 0.05);
  if (q("[data-split] .split-word > span").length) {
    gsap.set('[data-animate="hero-title"]', { opacity: 1 });
    tl.from("[data-split] .split-word > span", { yPercent: 110, duration: 0.9, stagger: 0.045 }, 0.12);
  }
  if (q('[data-animate="hero"]').length) tl.fromTo('[data-animate="hero"]', { y: 22, opacity: 0 }, { y: 0, opacity: 1, stagger: 0.08 }, 0.35);
  if (q('[data-animate="header"]').length) tl.fromTo('[data-animate="header"]', { y: 14, opacity: 0 }, { y: 0, opacity: 1 }, 0.05);
  if (q('[data-animate="item"]').length) {
    tl.fromTo('[data-animate="item"]', { y: 18, opacity: 0, scale: 0.985 },
      { y: 0, opacity: 1, scale: 1, stagger: 0.05, duration: 0.7, clearProps: "transform" }, 0.15);
  }
  return tl;
}

export function scrollReveals() {
  if (reduced) return;
  gsap.utils.toArray('[data-animate="reveal"]').forEach((el) => {
    gsap.fromTo(el, { y: 32, opacity: 0 }, {
      y: 0, opacity: 1, duration: dur.slow, ease: ease.out, clearProps: "transform",
      scrollTrigger: { trigger: el, start: "top 88%", once: true },
    });
  });
  gsap.utils.toArray("[data-stagger]").forEach((group) => {
    const kids = group.querySelectorAll(":scope > *");
    gsap.set(kids, { opacity: 0, y: 26 });
    ScrollTrigger.create({
      trigger: group, start: "top 85%", once: true,
      onEnter: () => gsap.to(kids, { opacity: 1, y: 0, duration: 0.8, ease: ease.out, stagger: 0.08, clearProps: "transform" }),
    });
  });
  // Scrubbed progress line (e.g. "How it works" timeline)
  gsap.utils.toArray("[data-progress-line]").forEach((line) => {
    gsap.fromTo(line, { scaleY: 0 }, {
      scaleY: 1, ease: "none", transformOrigin: "top center",
      scrollTrigger: { trigger: line.parentElement, start: "top 70%", end: "bottom 60%", scrub: 0.6 },
    });
  });
}

export function countUps(root = document) {
  root.querySelectorAll("[data-count]").forEach((el) => {
    const target = parseFloat(el.dataset.count);
    if (Number.isNaN(target)) return;
    if (reduced) { el.textContent = formatCount(el, target); return; }
    const obj = { v: 0 };
    const run = () => gsap.to(obj, {
      v: target, duration: 1.3, ease: "power3.out",
      onUpdate: () => (el.textContent = formatCount(el, obj.v)),
    });
    if (el.closest("[data-count-on-scroll]")) ScrollTrigger.create({ trigger: el, start: "top 90%", once: true, onEnter: run });
    else run();
  });
}

/** Magnetic hover: element drifts toward the pointer with a spring return. */
export function magnetic(root = document) {
  if (reduced || !window.matchMedia("(hover: hover)").matches) return;
  root.querySelectorAll("[data-magnetic]").forEach((el) => {
    const xTo = gsap.quickTo(el, "x", { duration: 0.5, ease: "elastic.out(1, 0.4)" });
    const yTo = gsap.quickTo(el, "y", { duration: 0.5, ease: "elastic.out(1, 0.4)" });
    el.addEventListener("pointermove", (e) => {
      const r = el.getBoundingClientRect();
      xTo((e.clientX - r.left - r.width / 2) * 0.25);
      yTo((e.clientY - r.top - r.height / 2) * 0.35);
    });
    el.addEventListener("pointerleave", () => { xTo(0); yTo(0); });
  });
}

/** Spotlight: card highlight follows the pointer (CSS reads --mx/--my). */
export function spotlight(root = document) {
  if (!window.matchMedia("(hover: hover)").matches) return;
  root.querySelectorAll(".spotlight").forEach((el) => {
    el.addEventListener("pointermove", (e) => {
      const r = el.getBoundingClientRect();
      el.style.setProperty("--mx", `${e.clientX - r.left}px`);
      el.style.setProperty("--my", `${e.clientY - r.top}px`);
    });
  });
}

/** Animate a freshly inserted block (e.g. a forecast result) into view. */
export function reveal(el) {
  if (reduced || !el) return;
  gsap.fromTo(el, { opacity: 0, y: 16, scale: 0.98 }, { opacity: 1, y: 0, scale: 1, duration: 0.6, ease: ease.spring, clearProps: "transform" });
  const kids = el.querySelectorAll("[data-reveal-child]");
  if (kids.length) gsap.fromTo(kids, { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.5, stagger: 0.05, delay: 0.1, ease: ease.out });
}

/** Subtle exit before navigating to another internal page. */
export function pageTransitions() {
  if (reduced) return;
  document.addEventListener("click", (e) => {
    const a = e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const url = new URL(a.href, location.href);
    if (a.target === "_blank" || a.hasAttribute("download") || url.origin !== location.origin) return;
    if (url.pathname === location.pathname && url.hash) return;
    if (/\.(pdf|csv)$/.test(url.pathname) || url.pathname.includes("/export")) return;
    e.preventDefault();
    gsap.to(".page-curtain", { opacity: 1, duration: 0.18, ease: "power1.in", onComplete: () => (location.href = url.href) });
  });
  // Restore when navigating back via bfcache
  window.addEventListener("pageshow", (e) => { if (e.persisted) gsap.set(".page-curtain", { opacity: 0 }); });
}
