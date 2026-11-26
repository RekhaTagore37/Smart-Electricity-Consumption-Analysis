// Segmented tabs with a sliding (layout-aware) indicator, keyboard arrows supported.
import { prefersReducedMotion } from "../motion.js";

export function setupTabs(root, onChange) {
  const tabs = [...root.querySelectorAll('[role="tab"]')];
  const indicator = root.querySelector("[data-tab-indicator]");

  const move = (tab, animate = true) => {
    const props = { x: tab.offsetLeft, width: tab.offsetWidth };
    if (!animate || prefersReducedMotion()) gsap.set(indicator, props);
    else gsap.to(indicator, { ...props, duration: 0.45, ease: "back.out(1.4)" });
  };
  const select = (tab, fire = true) => {
    tabs.forEach((t) => { t.setAttribute("aria-selected", String(t === tab)); t.tabIndex = t === tab ? 0 : -1; });
    move(tab);
    if (fire) onChange(tab);
  };

  tabs.forEach((tab) => tab.addEventListener("click", () => select(tab)));
  root.addEventListener("keydown", (e) => {
    const i = tabs.indexOf(document.activeElement);
    if (i < 0 || !["ArrowLeft", "ArrowRight"].includes(e.key)) return;
    const next = tabs[(i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length];
    next.focus();
    select(next);
  });
  const current = tabs.find((t) => t.getAttribute("aria-selected") === "true") || tabs[0];
  requestAnimationFrame(() => { move(current, false); select(current, false); });
  window.addEventListener("resize", () => move(tabs.find((t) => t.getAttribute("aria-selected") === "true"), false));
}
