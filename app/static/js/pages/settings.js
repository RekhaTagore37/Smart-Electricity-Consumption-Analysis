import { api } from "../api.js";
import { bindForm, clearErrors, fill } from "../forms.js";
import { closeModal, confirmDialog, escapeHtml, fmt, openModal, toast } from "../ui.js";

export function init() {
  const account = document.getElementById("account-form");
  bindForm(account, (d) => {
    if (d.new_password && !d.current_password) {
      const err = new Error("Enter your current password to set a new one.");
      err.field = "current_password";
      throw err;
    }
    return api.put("/api/account", d);
  }, { onSuccess: () => { account.elements.current_password.value = ""; account.elements.new_password.value = ""; } });

  const list = document.querySelector("[data-household-list]");
  const form = document.getElementById("household-form");
  const items = new Map();

  async function load() {
    try {
      const res = await api.get("/api/households");
      items.clear();
      res.items.forEach((h) => items.set(h.id, h));
      list.innerHTML = res.items.map((h) => `<li class="flex flex-wrap items-center gap-4 px-5 py-4 sm:px-6">
        <span class="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent">
          <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="m3 10 9-7 9 7v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 22V12h6v10"/></svg></span>
        <div class="min-w-0 flex-1">
          <p class="flex items-center gap-2 text-sm font-semibold">${escapeHtml(h.name)}${h.id === res.current_id ? '<span class="badge badge-primary">Active</span>' : ""}</p>
          <p class="text-caption text-muted">${escapeHtml(h.state)} · limit ${fmt.num(h.threshold_units, 0)} units · ${escapeHtml(h.tariff_plan || "Default tariff")} · ${h.reading_count} readings</p>
        </div>
        <div class="flex gap-1">
          ${h.id !== res.current_id ? `<button type="button" class="btn btn-ghost btn-sm" data-select="${h.id}">Switch to</button>` : ""}
          <button type="button" class="btn btn-secondary btn-sm" data-edit="${h.id}">Edit</button>
          <button type="button" class="btn btn-danger-ghost btn-sm" data-delete="${h.id}" ${res.items.length <= 1 ? "disabled title=\"You need at least one household\"" : ""}>Delete</button>
        </div></li>`).join("");
    } catch (err) {
      list.innerHTML = `<li class="px-6 py-6 text-sm text-danger">${escapeHtml(err.message)}</li>`;
    }
  }

  const openForm = (h) => {
    form.reset();
    clearErrors(form);
    fill(form, h ? { ...h, tariff_plan_id: h.tariff_plan_id ?? "" } : { id: "" });
    document.getElementById("household-modal-title").textContent = h ? `Edit ${h.name}` : "New household";
    openModal("household-modal");
  };
  document.querySelector("[data-new-household]").addEventListener("click", () => openForm(null));
  bindForm(form, (d) => (d.id ? api.put(`/api/households/${d.id}`, d) : api.post("/api/households", d)), {
    onSuccess: () => { closeModal("household-modal"); setTimeout(() => location.reload(), 350); },
  });

  list.addEventListener("click", async (e) => {
    const t = e.target.closest("button");
    if (!t) return;
    try {
      if (t.dataset.edit) return openForm(items.get(+t.dataset.edit));
      if (t.dataset.select) { await api.post(`/api/households/${t.dataset.select}/select`); return location.reload(); }
      if (t.dataset.delete) {
        const h = items.get(+t.dataset.delete);
        if (!(await confirmDialog(`Delete “${h.name}” with all its readings, appliances, forecasts and alerts?`))) return;
        toast((await api.del(`/api/households/${h.id}`)).message);
        setTimeout(() => location.reload(), 350);
      }
    } catch (err) { toast(err.message, "error"); }
  });

  if (location.hash === "#households" && !items.size) setTimeout(() => window.__lenis?.scrollTo("#households", { offset: -24 }), 300);
  load();
}
