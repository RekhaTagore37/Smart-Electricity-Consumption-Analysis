import { api } from "../api.js";
import { setupTabs } from "../components/tabs.js";
import { prefersReducedMotion } from "../motion.js";
import { confirmDialog, escapeHtml, fmt, levelBadge, toast } from "../ui.js";

const KIND_LABEL = { forecast: "Forecast", usage: "Recorded usage", spike: "Usage spike", appliance: "Appliance load" };

export function init() {
  const kindSel = document.querySelector("[data-kind]");
  const list = document.querySelector("[data-alert-list]");
  const empty = document.querySelector("[data-alert-empty]");
  const pager = document.querySelector("[data-alert-pager]");
  const levelSel = document.querySelector("[data-level]");
  let status = "";
  let page = 1;
  let meta = null;

  const updateBadge = (unread) => {
    document.querySelectorAll("[data-unread-badge]").forEach((b) => { b.textContent = unread; b.hidden = !unread; });
  };

  const row = (a) => `<li class="flex gap-4 px-5 py-4 sm:px-6 ${a.is_read ? "" : "bg-primary-soft/30"}" data-id="${a.id}">
      <span class="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-full ${a.level === "exceeded" ? "bg-danger-soft text-danger" : "bg-warning-soft text-warning"}">
        <svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0zM12 9v4M12 17h.01"/></svg></span>
      <div class="min-w-0 flex-1">
        <div class="flex flex-wrap items-center gap-2"><p class="text-sm font-semibold">${escapeHtml(a.title)}</p>${levelBadge(a.level)}
          <span class="badge badge-neutral">${KIND_LABEL[a.kind] || "Forecast"}</span></div>
        <p class="mt-1 text-sm text-muted">${escapeHtml(a.message)}</p>
        <p class="mt-1.5 text-caption text-muted">${escapeHtml(a.household)} · ${fmt.date(a.created_at)}</p>
      </div>
      <div class="flex shrink-0 items-start gap-1">
        <button type="button" class="btn btn-ghost btn-sm" data-toggle-read="${a.is_read ? 0 : 1}">${a.is_read ? "Mark unread" : "Mark read"}</button>
        <button type="button" class="btn btn-danger-ghost btn-icon-only btn-sm" data-dismiss aria-label="Dismiss alert">
          <svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
      </div></li>`;

  async function load() {
    list.innerHTML = Array.from({ length: 3 }, () => '<li class="px-6 py-5"><div class="skeleton h-4 w-1/2"></div><div class="skeleton mt-2 h-3 w-3/4"></div></li>').join("");
    empty.hidden = true;
    try {
      const res = await api.get("/api/alerts", { status, level: levelSel.value, kind: kindSel.value, page, per_page: 10 });
      meta = res.meta;
      updateBadge(res.unread);
      list.innerHTML = res.items.map(row).join("");
      empty.hidden = res.items.length > 0;
      pager.hidden = !res.items.length;
      pager.querySelector("[data-alert-summary]").textContent = `Page ${meta.page} of ${Math.max(meta.pages, 1)} · ${meta.total} alerts`;
      pager.querySelector('[data-page="prev"]').disabled = meta.page <= 1;
      pager.querySelector('[data-page="next"]').disabled = meta.page >= meta.pages;
      if (!prefersReducedMotion()) gsap.from(list.children, { opacity: 0, y: 8, stagger: 0.04, duration: 0.35, ease: "power2.out" });
    } catch (err) {
      list.innerHTML = `<li class="px-6 py-8 text-center text-sm text-danger">${escapeHtml(err.message)}</li>`;
    }
  }

  setupTabs(document.querySelector("[data-tabs]"), (tab) => { status = tab.dataset.status; page = 1; load(); });
  levelSel.addEventListener("change", () => { page = 1; load(); });
  kindSel.addEventListener("change", () => { page = 1; load(); });
  pager.querySelector('[data-page="prev"]').addEventListener("click", () => { page--; load(); });
  pager.querySelector('[data-page="next"]').addEventListener("click", () => { page++; load(); });

  list.addEventListener("click", async (e) => {
    const li = e.target.closest("[data-id]");
    if (!li) return;
    const id = li.dataset.id;
    try {
      const toggle = e.target.closest("[data-toggle-read]");
      if (toggle) { await api.patch(`/api/alerts/${id}`, { is_read: toggle.dataset.toggleRead === "1" }); return load(); }
      if (e.target.closest("[data-dismiss]")) {
        if (!(await confirmDialog("Dismiss this alert?", { okLabel: "Dismiss" }))) return;
        toast((await api.del(`/api/alerts/${id}`)).message);
        load();
      }
    } catch (err) { toast(err.message, "error"); }
  });

  document.querySelector("[data-read-all]").addEventListener("click", async () => {
    try { toast((await api.post("/api/alerts/read-all")).message); load(); }
    catch (err) { toast(err.message, "error"); }
  });

  load();
}
