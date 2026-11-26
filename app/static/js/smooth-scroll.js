// Lenis smooth scrolling driven by GSAP's ticker so ScrollTrigger stays in sync.
// Disabled for reduced motion; touch devices keep native scrolling for responsiveness.
import { prefersReducedMotion } from "./motion.js";

export function initSmoothScroll() {
  gsap.registerPlugin(ScrollTrigger);
  if (prefersReducedMotion() || typeof Lenis === "undefined") return null;

  const lenis = new Lenis({ duration: 1.0, easing: (t) => 1 - Math.pow(1 - t, 3), smoothWheel: true, syncTouch: false });
  lenis.on("scroll", ScrollTrigger.update);
  gsap.ticker.add((time) => lenis.raf(time * 1000));
  gsap.ticker.lagSmoothing(0);

  // Anchor links scroll smoothly with an offset for the fixed navbar.
  document.addEventListener("click", (e) => {
    const a = e.target.closest('a[href*="#"]');
    if (!a) return;
    const url = new URL(a.href, location.href);
    if (url.pathname !== location.pathname || !url.hash) return;
    const target = document.querySelector(url.hash);
    if (!target) return;
    e.preventDefault();
    lenis.scrollTo(target, { offset: -80 });
    history.replaceState(null, "", url.hash);
  });

  // Elements that scroll internally (tables, menus, sidebars) must keep native scroll.
  document.querySelectorAll(".table-wrap, [data-sidebar] nav, .modal-panel").forEach((el) => el.setAttribute("data-lenis-prevent", ""));

  window.__lenis = lenis;
  return lenis;
}
