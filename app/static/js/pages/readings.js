import { api } from "../api.js";
import { DataTable } from "../components/data-table.js";
import { setupDropzone } from "../components/file-drop.js";
import { bindForm, clearErrors, fill, showFormError } from "../forms.js";
import { closeModal, confirmDialog, escapeHtml, fmt, openModal, setLoading, toast } from "../ui.js";

const SOURCE = { manual: "badge-neutral", import: "badge-primary" };

export function init() {
  const root = document.getElementById("readings-table");
  const yearSelect = root.querySelector('[data-filter="year"]');
  const items = new Map();

  const table = new DataTable(root, {
    url: "/api/readings",
    perPage: 12,
    filters: { year: yearSelect, source: root.querySelector('[data-filter="source"]'), sort: root.querySelector('[data-filter="sort"]') },
    onLoad: (res) => {
      res.items.forEach((r) => items.set(r.id, r));
      const current = yearSelect.value;
      yearSelect.innerHTML = '<option value="">All years</option>' + res.years.map((y) => `<option ${String(y) === current ? "selected" : ""}>${y}</option>`).join("");
    },
    renderRow: (r) => `<tr>
      <td class="font-medium">${escapeHtml(r.label)}</td>
      <td class="text-right tabular">${fmt.num(r.units, 2)}</td>
      <td><span class="badge ${SOURCE[r.source] || "badge-neutral"}">${r.source === "import" ? "Imported" : "Manual"}</span></td>
      <td class="max-w-[240px] truncate text-muted">${escapeHtml(r.note) || "—"}</td>
      <td class="text-right">
        <button type="button" class="btn btn-ghost btn-icon-only btn-sm" data-edit="${r.id}" aria-label="Edit ${escapeHtml(r.label)}">
          <svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M17 3a2.85 2.85 0 0 1 4 4L7.5 20.5 2 22l1.5-5.5z"/></svg></button>
        <button type="button" class="btn btn-danger-ghost btn-icon-only btn-sm" data-delete="${r.id}" aria-label="Delete ${escapeHtml(r.label)}">
          <svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/></svg></button>
      </td></tr>`,
  });
  table.load();

  // ---- add / edit
  const form = document.getElementById("reading-form");
  const title = document.getElementById("reading-modal-title");
  const openForm = (reading) => {
    form.reset();
    clearErrors(form);
    fill(form, reading ? { id: reading.id, period: reading.period, units: reading.units, note: reading.note } : { id: "" });
    title.textContent = reading ? `Edit ${reading.label}` : "Add reading";
    openModal("reading-modal");
  };
  document.querySelector("[data-new-reading]").addEventListener("click", () => openForm(null));

  bindForm(form, (data) => (data.id ? api.put(`/api/readings/${data.id}`, data) : api.post("/api/readings", data)), {
    onSuccess: () => { closeModal("reading-modal"); table.load(); },
  });

  root.addEventListener("click", async (e) => {
    const edit = e.target.closest("[data-edit]");
    if (edit) return openForm(items.get(+edit.dataset.edit));
    const del = e.target.closest("[data-delete]");
    if (!del) return;
    const r = items.get(+del.dataset.delete);
    if (!(await confirmDialog(`Delete the reading for ${r.label}? This cannot be undone.`))) return;
    try {
      const res = await api.del(`/api/readings/${r.id}`);
      toast(res.message);
      table.load();
    } catch (err) { toast(err.message, "error"); }
  });

  // ---- import
  const importForm = document.getElementById("import-form");
  const drop = setupDropzone(importForm);
  const result = importForm.querySelector("[data-import-result]");
  importForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearErrors(importForm);
    result.hidden = true;
    const problem = drop.validate();
    if (problem) return showFormError(importForm, new Error(problem));
    const btn = importForm.querySelector('[type="submit"]');
    setLoading(btn, true);
    try {
      const body = new FormData();
      body.append("file", drop.input.files[0]);
      const res = await api.post("/api/readings/import", body);
      const r = res.report;
      result.innerHTML = `<div><p class="font-semibold">${escapeHtml(res.message)}</p>
        <p class="mt-1 text-caption text-muted">${r.rows_raw} rows read · ${r.exact_duplicates_removed} duplicates removed · ${r.invalid_dates_removed} invalid dates skipped · ${r.negative_units_removed} negative values removed · frequency: ${escapeHtml(r.frequency)}</p></div>`;
      result.hidden = false;
      drop.reset();
      toast(res.message);
      table.reload();
    } catch (err) {
      showFormError(importForm, err);
    } finally {
      setLoading(btn, false);
    }
  });
}
