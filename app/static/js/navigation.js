// Navbar transform on scroll, animated mobile menu, sidebar drawer, dropdowns,
// theme toggle and household switcher.
import { api } from "./api.js";
import { prefersReducedMotion } from "./motion.js";
import { toast } from "./ui.js";

const reduced = prefersReducedMotion();

function navbar() {
  const nav = document.querySelector("[data-navbar]");
  if (!nav) return;
  const apply = () => {
    const scrolled = window.scrollY > 12;
    nav.classList.toggle("bg-bg/80", scrolled);
    nav.classList.toggle("backdrop-blur-xl", scrolled);
    nav.classList.toggle("shadow-[0_1px_0_rgb(var(--line))]", scrolled);
  };
  apply();
  window.addEventListener("scroll", apply, { passive: true });
}

function mobileMenu() {
  const btn = document.querySelector("[data-mobile-toggle]");
  const menu = document.querySelector("[data-mobile-menu]");
  if (!btn || !menu) return;
  let open = false;
  const set = (value) => {
    open = value;
    btn.setAttribute("aria-expanded", String(open));
    if (open) {
      menu.classList.remove("hidden");
      if (!reduced) {
        gsap.fromTo(menu, { opacity: 0, y: -8 }, { opacity: 1, y: 0, duration: 0.3, ease: "power3.out" });
        gsap.fromTo(menu.querySelectorAll("[data-mobile-item]"), { opacity: 0, y: -6 }, { opacity: 1, y: 0, stagger: 0.04, duration: 0.3, delay: 0.05 });
      }
    } else if (reduced) {
      menu.classList.add("hidden");
    } else {
      gsap.to(menu, { opacity: 0, y: -8, duration: 0.2, onComplete: () => menu.classList.add("hidden") });
    }
  };
  btn.addEventListener("click", () => set(!open));
  menu.addEventListener("click", (e) => { if (e.target.closest("a")) set(false); });
}

function sidebar() {
  const aside = document.querySelector("[data-sidebar]");
  if (!aside) return;
  const backdrop = document.querySelector("[data-sidebar-backdrop]");
  const opener = document.querySelector("[data-sidebar-open]");
  const isDrawer = () => window.matchMedia("(max-width: 1023px)").matches;

  const open = () => {
    backdrop.classList.remove("hidden");
    opener?.setAttribute("aria-expanded", "true");
    gsap.to(aside, { x: 0, xPercent: 0, duration: reduced ? 0 : 0.45, ease: "expo.out" });
    gsap.fromTo(backdrop, { opacity: 0 }, { opacity: 1, duration: reduced ? 0 : 0.25 });
    aside.querySelector("a, button")?.focus();
  };
  const close = () => {
    if (!isDrawer()) return;
    opener?.setAttribute("aria-expanded", "false");
    gsap.to(aside, { xPercent: -100, duration: reduced ? 0 : 0.3, ease: "power2.in" });
    gsap.to(backdrop, { opacity: 0, duration: reduced ? 0 : 0.2, onComplete: () => backdrop.classList.add("hidden") });
  };
  opener?.addEventListener("click", open);
  backdrop?.addEventListener("click", close);
  aside.querySelector("[data-sidebar-close]")?.addEventListener("click", close);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !backdrop.classList.contains("hidden")) close(); });
  window.matchMedia("(min-width: 1024px)").addEventListener("change", (mq) => {
    if (mq.matches) { gsap.set(aside, { clearProps: "transform" }); backdrop.classList.add("hidden"); }
  });
}

function dropdowns() {
  const closeAll = (except) => document.querySelectorAll("[data-dropdown]").forEach((dd) => {
    if (dd === except) return;
    dd.querySelector("[data-dropdown-menu]")?.classList.add("hidden");
    dd.querySelector("[data-dropdown-trigger]")?.setAttribute("aria-expanded", "false");
  });
  document.addEventListener("click", (e) => {
    const trigger = e.target.closest("[data-dropdown-trigger]");
    if (trigger) {
      const dd = trigger.closest("[data-dropdown]");
      const menu = dd.querySelector("[data-dropdown-menu]");
      const willOpen = menu.classList.contains("hidden");
      closeAll(dd);
      menu.classList.toggle("hidden", !willOpen);
      trigger.setAttribute("aria-expanded", String(willOpen));
      if (willOpen && !reduced) gsap.fromTo(menu, { opacity: 0, scale: 0.96, y: -4 }, { opacity: 1, scale: 1, y: 0, duration: 0.28, ease: "back.out(1.6)" });
      return;
    }
    if (!e.target.closest("[data-dropdown-menu]")) closeAll();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeAll(); });
}

function themeToggle() {
  document.addEventListener("click", (e) => {
    if (!e.target.closest("[data-theme-toggle]")) return;
    const root = document.documentElement;
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("theme", next); } catch { /* storage may be blocked */ }
    window.dispatchEvent(new CustomEvent("themechange", { detail: next }));
  });
}

function householdSwitcher() {
  document.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-select-household]");
    if (!btn) return;
    try {
      await api.post(`/api/households/${btn.dataset.selectHousehold}/select`);
      location.reload();
    } catch (err) {
      toast(err.message, "error");
    }
  });
}

export function initNavigation() {
  navbar();
  mobileMenu();
  sidebar();
  dropdowns();
  themeToggle();
  householdSwitcher();
}
