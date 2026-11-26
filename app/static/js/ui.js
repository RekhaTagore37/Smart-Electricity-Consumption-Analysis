// UI primitives: toasts, modals (spring motion), confirm dialog, button loading, formatters.
import { prefersReducedMotion } from "./motion.js";

const ICONS = {
  success: '<path d="M20 6 9 17l-5-5"/>',
  error: '<path d="M12 9v4M12 17h.01"/><circle cx="12" cy="12" r="9"/>',
  warning: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0zM12 9v4M12 17h.01"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/>',
};
const TONE = { success: "text-success bg-success-soft", error: "text-danger bg-danger-soft", danger: "text-danger bg-danger-soft",
  warning: "text-warning bg-warning-soft", info: "text-primary bg-primary-soft", message: "text-primary bg-primary-soft" };

export const escapeHtml = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export function svgIcon(name, cls = "h-4 w-4") {
  return `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ICONS.info}</svg>`;
}

export function toast(message, type = "success", timeout = 4200) {
  const stack = document.getElementById("toasts");
  if (!stack) return;
  const kind = type === "danger" ? "error" : type === "message" ? "info" : type;
  const el = document.createElement("div");
  el.className = "toast";
  el.innerHTML = `<span class="grid h-7 w-7 shrink-0 place-items-center rounded-full ${TONE[type] || TONE.info}">${svgIcon(kind)}</span>
    <p class="flex-1 pt-1 leading-snug">${escapeHtml(message)}</p>
    <button type="button" class="-mr-1 rounded-md p-1 text-muted hover:text-ink" aria-label="Dismiss">
      <svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6 6 18M6 6l12 12"/></svg></button>`;
  stack.appendChild(el);
  const remove = () => {
    if (!el.isConnected) return;
    if (prefersReducedMotion()) return el.remove();
    gsap.to(el, { x: 40, opacity: 0, duration: 0.25, ease: "power2.in", onComplete: () => el.remove() });
  };
  el.querySelector("button").addEventListener("click", remove);
  if (!prefersReducedMotion()) gsap.from(el, { y: 24, scale: 0.96, opacity: 0, duration: 0.5, ease: "back.out(1.6)" });
  if (timeout) setTimeout(remove, timeout);
}

// ---------------------------------------------------------------- modals
let lastFocus = null;

export function openModal(id) {
  const root = document.getElementById(id);
  if (!root) return;
  lastFocus = document.activeElement;
  root.classList.remove("hidden");
  window.__lenis?.stop();
  const panel = root.querySelector("[data-modal-panel]");
  const backdrop = root.querySelector(".modal-backdrop");
  if (!prefersReducedMotion()) {
    const mobile = window.matchMedia("(max-width: 639px)").matches;
    gsap.fromTo(backdrop, { opacity: 0 }, { opacity: 1, duration: 0.25 });
    gsap.fromTo(panel, mobile ? { yPercent: 100 } : { opacity: 0, scale: 0.94, y: 12 },
      mobile ? { yPercent: 0, duration: 0.5, ease: "expo.out" }
             : { opacity: 1, scale: 1, y: 0, duration: 0.45, ease: "back.out(1.4)" });
  }
  const focusable = panel.querySelector("input:not([type=hidden]), select, textarea, button:not([data-modal-close])");
  setTimeout(() => (focusable || panel).focus({ preventScroll: true }), 30);
}

export function closeModal(id) {
  const root = typeof id === "string" ? document.getElementById(id) : id;
  if (!root || root.classList.contains("hidden")) return;
  const done = () => {
    root.classList.add("hidden");
    window.__lenis?.start();
    lastFocus?.focus?.({ preventScroll: true });
  };
  if (prefersReducedMotion()) return done();
  const mobile = window.matchMedia("(max-width: 639px)").matches;
  gsap.to(root.querySelector(".modal-backdrop"), { opacity: 0, duration: 0.2 });
  gsap.to(root.querySelector("[data-modal-panel]"), mobile ? { yPercent: 100, duration: 0.3, ease: "power2.in", onComplete: done }
    : { opacity: 0, scale: 0.96, y: 8, duration: 0.2, ease: "power2.in", onComplete: done });
}

export function initModals() {
  document.addEventListener("click", (e) => {
    const open = e.target.closest("[data-modal-open]");
    if (open) openModal(open.dataset.modalOpen);
    const close = e.target.closest("[data-modal-close]");
    if (close) closeModal(close.closest("[data-modal]"));
  });
  document.addEventListener("keydown", (e) => {
    const openRoot = [...document.querySelectorAll("[data-modal]")].find((m) => !m.classList.contains("hidden"));
    if (!openRoot) return;
    if (e.key === "Escape") closeModal(openRoot);
    if (e.key === "Tab") trapFocus(openRoot, e);
  });
}

function trapFocus(root, e) {
  const items = [...root.querySelectorAll("a[href], button:not([disabled]), input:not([disabled]):not([type=hidden]), select, textarea")]
    .filter((el) => el.offsetParent !== null);
  if (!items.length) return;
  const first = items[0], last = items[items.length - 1];
  if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault(); }
  else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); }
}

export function confirmDialog(text, { okLabel = "Delete" } = {}) {
  return new Promise((resolve) => {
    const root = document.getElementById("confirm-modal");
    root.querySelector("[data-confirm-text]").textContent = text;
    const ok = root.querySelector("[data-confirm-ok]");
    ok.textContent = okLabel;
    const cleanup = (value) => {
      ok.removeEventListener("click", onOk);
      root.removeEventListener("click", onClose);
      resolve(value);
    };
    const onOk = () => { closeModal("confirm-modal"); cleanup(true); };
    const onClose = (e) => { if (e.target.closest("[data-modal-close]")) cleanup(false); };
    ok.addEventListener("click", onOk);
    root.addEventListener("click", onClose);
    openModal("confirm-modal");
  });
}

export function setLoading(button, loading) {
  if (!button) return;
  button.dataset.loading = loading ? "true" : "false";
  button.disabled = loading;
  button.setAttribute("aria-busy", loading ? "true" : "false");
}

// ---------------------------------------------------------------- formatters
const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 1 });
const inr = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 });
export const fmt = {
  num: (v, d = 1) => (v == null ? "—" : new Intl.NumberFormat("en-IN", { maximumFractionDigits: d }).format(v)),
  units: (v) => (v == null ? "—" : `${nf.format(v)} units`),
  inr: (v) => (v == null ? "—" : inr.format(v)),
  pct: (v) => (v == null ? "—" : `${v > 0 ? "+" : ""}${nf.format(v)}%`),
  date: (iso) => (iso ? new Date(iso + (iso.endsWith("Z") ? "" : "Z")).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "—"),
};

export const LEVEL_LABEL = { safe: "Safe", approaching: "Approaching", exceeded: "Exceeded" };
export const levelBadge = (level) => `<span class="badge badge-dot badge-${escapeHtml(level)}">${LEVEL_LABEL[level] || escapeHtml(level)}</span>`;

export function debounce(fn, wait = 300) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), wait); };
}
