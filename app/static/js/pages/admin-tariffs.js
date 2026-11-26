import { api } from "../api.js";
import { clearErrors, enhanceForm, fill, serialize, showFormError, validateForm } from "../forms.js";
import { closeModal, confirmDialog, escapeHtml, fmt, openModal, setLoading, toast } from "../ui.js";

// Tailwind safelist for the dynamic band grid: md:grid-cols-1 md:grid-cols-2 md:grid-cols-3
const X = '<svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6 6 18M6 6l12 12"/></svg>';

export function init() {
  const list = document.querySelector("[data-plan-list]");
  const form = document.getElementById("plan-form");
  const bandsBox = form.querySelector("[data-bands]");
  const plans = new Map();
  enhanceForm(form);

  const slabRow = (s = {}) => `<div class="grid grid-cols-[1fr_1fr_1fr_auto] items-center gap-2" data-slab>
      <input class="input h-9" type="number" step="any" min="0" placeholder="From (excl.)" aria-label="Slab start" data-k="start_unit" value="${s.start_unit ?? ""}" required>
      <input class="input h-9" type="number" step="any" min="0" placeholder="To (blank = ∞)" aria-label="Slab end" data-k="end_unit" value="${s.end_unit ?? ""}">
      <input class="input h-9" type="number" step="any" min="0" placeholder="₹ / unit" aria-label="Rate" data-k="rate" value="${s.rate ?? ""}" required>
      <button type="button" class="btn btn-ghost btn-icon-only btn-sm" data-remove-slab aria-label="Remove slab">${X}</button></div>`;

  const bandBlock = (b = { slabs: [{}] }) => `<fieldset class="rounded-2xl border border-line p-4" data-band>
      <div class="grid gap-2 sm:grid-cols-[2fr_1fr_1fr_auto]">
        <input class="input h-9" placeholder="Band name" aria-label="Band name" data-k="name" value="${escapeHtml(b.name ?? "")}" required>
        <input class="input h-9" type="number" step="any" min="0" placeholder="Max total units (blank = ∞)" aria-label="Band upper limit" data-k="max_total_units" value="${b.max_total_units ?? ""}">
        <input class="input h-9" type="number" step="any" min="0" placeholder="Customer charge ₹" aria-label="Customer charge" data-k="customer_charge" value="${b.customer_charge ?? 0}">
        <button type="button" class="btn btn-danger-ghost btn-sm" data-remove-band>Remove</button>
      </div>
      <div class="mt-3 space-y-2" data-slabs>${(b.slabs || [{}]).map(slabRow).join("")}</div>
      <button type="button" class="btn btn-ghost btn-sm mt-2" data-add-slab>+ Add slab</button></fieldset>`;

  async function load() {
    try {
      const res = await api.get("/api/admin/tariffs");
      plans.clear();
      res.items.forEach((p) => plans.set(p.id, p));
      list.innerHTML = res.items.length ? res.items.map((p) => `<article class="card overflow-hidden">
        <div class="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4 sm:px-6">
          <div><h2 class="flex items-center gap-2 text-title">${escapeHtml(p.name)}${p.is_default ? '<span class="badge badge-primary">Default</span>' : ""}</h2>
            <p class="text-caption text-muted">${escapeHtml(p.state)} · duty ₹${fmt.num(p.duty_per_unit, 4)}/unit</p>
            ${p.description ? `<p class="mt-1 max-w-2xl text-caption text-muted">${escapeHtml(p.description)}</p>` : ""}</div>
          <div class="flex gap-1">
            ${!p.is_default ? `<button type="button" class="btn btn-ghost btn-sm" data-default="${p.id}">Make default</button>` : ""}
            <button type="button" class="btn btn-secondary btn-sm" data-edit="${p.id}">Edit</button>
            ${!p.is_default ? `<button type="button" class="btn btn-danger-ghost btn-sm" data-delete="${p.id}">Delete</button>` : ""}
          </div></div>
        <div class="grid gap-px bg-line md:grid-cols-${Math.min(p.bands.length, 3)}">
          ${p.bands.map((b) => `<div class="bg-surface p-5"><p class="text-sm font-semibold">${escapeHtml(b.name)}</p>
            <p class="text-caption text-muted">${b.max_total_units == null ? "No upper limit" : `Up to ${fmt.num(b.max_total_units, 0)} units / month`} · customer charge ${fmt.inr(b.customer_charge)}</p>
            <table class="mt-3 w-full text-sm"><tbody>${b.slabs.map((s) => `<tr class="border-t border-line/70"><td class="py-1.5 text-muted">${fmt.num(s.start_unit, 0)}–${s.end_unit == null ? "∞" : fmt.num(s.end_unit, 0)}</td>
              <td class="py-1.5 text-right font-medium tabular">₹${fmt.num(s.rate, 2)}</td></tr>`).join("")}</tbody></table></div>`).join("")}
        </div></article>`).join("")
        : '<div class="card card-pad text-center text-sm text-muted">No tariff plans. Create one to enable bill estimates.</div>';
    } catch (err) { list.innerHTML = `<div class="banner banner-danger">${escapeHtml(err.message)}</div>`; }
  }

  const openForm = (p) => {
    form.reset();
    clearErrors(form);
    fill(form, p ? { id: p.id, name: p.name, state: p.state, duty_per_unit: p.duty_per_unit, description: p.description, is_default: p.is_default } : { id: "", duty_per_unit: 0, state: "Telangana" });
    bandsBox.innerHTML = (p ? p.bands : [{ slabs: [{ start_unit: 0 }] }]).map(bandBlock).join("");
    document.getElementById("plan-modal-title").textContent = p ? `Edit ${p.name}` : "New tariff plan";
    openModal("plan-modal");
  };

  document.querySelector("[data-new-plan]").addEventListener("click", () => openForm(null));
  form.querySelector("[data-add-band]").addEventListener("click", () => bandsBox.insertAdjacentHTML("beforeend", bandBlock()));
  bandsBox.addEventListener("click", (e) => {
    if (e.target.closest("[data-add-slab]")) e.target.closest("[data-band]").querySelector("[data-slabs]").insertAdjacentHTML("beforeend", slabRow());
    if (e.target.closest("[data-remove-slab]")) e.target.closest("[data-slab]").remove();
    if (e.target.closest("[data-remove-band]")) e.target.closest("[data-band]").remove();
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearErrors(form);
    const invalid = [...bandsBox.querySelectorAll("input")].find((i) => !i.checkValidity());
    if (!validateForm(form) || invalid) {
      if (invalid) { invalid.setAttribute("aria-invalid", "true"); invalid.focus(); showFormError(form, new Error("Fill in every band name, slab start and rate with valid numbers.")); }
      return;
    }
    const data = serialize(form);
    data.bands = [...bandsBox.querySelectorAll("[data-band]")].map((b) => {
      const v = (el, k) => el.querySelector(`[data-k="${k}"]`).value.trim();
      return {
        name: v(b, "name"), max_total_units: v(b, "max_total_units") || null, customer_charge: v(b, "customer_charge") || 0,
        slabs: [...b.querySelectorAll("[data-slab]")].map((s) => ({ start_unit: v(s, "start_unit"), end_unit: v(s, "end_unit") || null, rate: v(s, "rate") })),
      };
    });
    const btn = form.querySelector('[type="submit"]');
    setLoading(btn, true);
    try {
      const res = data.id ? await api.put(`/api/admin/tariffs/${data.id}`, data) : await api.post("/api/admin/tariffs", data);
      toast(res.message);
      closeModal("plan-modal");
      load();
    } catch (err) { showFormError(form, err); }
    finally { setLoading(btn, false); }
  });

  list.addEventListener("click", async (e) => {
    const t = e.target.closest("button");
    if (!t) return;
    try {
      if (t.dataset.edit) return openForm(plans.get(+t.dataset.edit));
      if (t.dataset.default) { toast((await api.post(`/api/admin/tariffs/${t.dataset.default}/default`)).message); return load(); }
      if (t.dataset.delete) {
        const p = plans.get(+t.dataset.delete);
        if (!(await confirmDialog(`Delete “${p.name}”? Households using it will fall back to the default plan.`))) return;
        toast((await api.del(`/api/admin/tariffs/${p.id}`)).message);
        load();
      }
    } catch (err) { toast(err.message, "error"); }
  });

  load();
}
