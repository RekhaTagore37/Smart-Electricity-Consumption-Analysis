// Entry point: global systems first, then the page module named by <body data-page>.
import { countUps, magnetic, pageEntrance, pageTransitions, scrollReveals, spotlight } from "./animations.js";
import { initNavigation } from "./navigation.js";
import { initSmoothScroll } from "./smooth-scroll.js";
import { initModals, toast } from "./ui.js";
import { enhanceForm, validateForm } from "./forms.js";

function flashToasts() {
  const el = document.getElementById("flash-data");
  if (!el) return;
  try {
    JSON.parse(el.textContent || "[]").forEach(([category, message]) => toast(message, category));
  } catch { /* malformed flash payload — ignore */ }
}

async function boot() {
  initSmoothScroll();
  initNavigation();
  initModals();
  // Server-rendered forms (login/register) still get live client-side validation.
  document.querySelectorAll("form[data-enhance]").forEach((form) => {
    enhanceForm(form);
    form.addEventListener("submit", (e) => {
      if (!validateForm(form)) return e.preventDefault();
      form.querySelector('[type="submit"]')?.setAttribute("data-loading", "true");
    });
  });

  const page = document.body.dataset.page;
  if (page) {
    try {
      const mod = await import(`./pages/${page}.js`);
      await mod.init?.();
    } catch (err) {
      console.error(`Page module "${page}" failed`, err);
      toast("Part of this page failed to load. Please refresh.", "error");
    }
  }

  pageEntrance();
  scrollReveals();
  countUps();
  magnetic();
  spotlight();
  pageTransitions();
  flashToasts();
  ScrollTrigger.refresh();
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
else boot();
