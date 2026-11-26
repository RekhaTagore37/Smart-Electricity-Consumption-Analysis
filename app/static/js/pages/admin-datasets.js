import { api } from "../api.js";
import { DataTable } from "../components/data-table.js";
import { setupDropzone } from "../components/file-drop.js";
import { clearErrors, setFieldError, showFormError } from "../forms.js";
import { prefersReducedMotion } from "../motion.js";
import { closeModal, confirmDialog, escapeHtml, fmt, openModal, setLoading, toast } from "../ui.js";

export function init() {
  const root = document.getElementById("dataset-table");
  const table = new DataTable(root, {
    url: "/api/admin/datasets",
    renderRow: (d) => `<tr>
      <td><a class="font-semibold hover:text-primary" href="/admin/datasets/${d.id}">${escapeHtml(d.name)}</a><div class="text-caption text-muted">${escapeHtml(d.original_filename)}</div></td>
      <td class="text-right tabular">${fmt.num(d.row_count, 0)}</td>
      <td class="text-right tabular">${fmt.num(d.region_count, 0)}</td>
      <td class="text-muted">${escapeHtml(d.period_start)} – ${escapeHtml(d.period_end)}</td>
      <td class="text-muted">${fmt.date(d.created_at)}<div class="text-caption">${escapeHtml(d.uploaded_by || "")}</div></td>
      <td class="text-right">
        <a class="btn btn-ghost btn-sm" href="/api/admin/datasets/${d.id}/export.csv" download>CSV</a>
        <button type="button" class="btn btn-danger-ghost btn-sm" data-delete="${d.id}" data-name="${escapeHtml(d.name)}">Delete</button>
      </td></tr>`,
  });
  table.load();

  root.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-delete]");
    if (!btn) return;
    if (!(await confirmDialog(`Delete dataset “${btn.dataset.name}” and all its records? Trained models are not affected.`))) return;
    try { toast((await api.del(`/api/admin/datasets/${btn.dataset.delete}`)).message); table.load(); }
    catch (err) { toast(err.message, "error"); }
  });

  // ---------------------------------------------------------------- upload wizard
  const inspectForm = document.getElementById("inspect-form");
  const importForm = document.getElementById("import-form");
  const drop = setupDropzone(inspectForm);
  let upload = null;

  const goStep = (n) => {
    inspectForm.hidden = n !== 1;
    importForm.hidden = n !== 2;
    document.querySelectorAll("[data-step-label]").forEach((el) => {
      const active = +el.dataset.stepLabel <= n;
      el.classList.toggle("text-primary", active);
      el.classList.toggle("text-muted", !active);
      el.firstElementChild.className = `grid h-6 w-6 place-items-center rounded-full ${active ? "bg-primary text-primary-ink" : "border border-line"}`;
    });
    const shown = n === 1 ? inspectForm : importForm;
    if (!prefersReducedMotion()) gsap.fromTo(shown, { opacity: 0, x: n === 1 ? -16 : 16 }, { opacity: 1, x: 0, duration: 0.35, ease: "power3.out" });
  };

  document.querySelector("[data-upload]").addEventListener("click", () => {
    drop.reset(); clearErrors(inspectForm); clearErrors(importForm); goStep(1); openModal("upload-modal");
  });
  importForm.querySelector("[data-back]").addEventListener("click", () => goStep(1));

  inspectForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearErrors(inspectForm);
    const problem = drop.validate();
    if (problem) return showFormError(inspectForm, new Error(problem));
    const btn = inspectForm.querySelector('[type="submit"]');
    setLoading(btn, true);
    try {
      const body = new FormData();
      body.append("file", drop.input.files[0]);
      upload = await api.post("/api/admin/datasets/inspect", body);
      renderMapping(upload);
      goStep(2);
    } catch (err) { showFormError(inspectForm, err); }
    finally { setLoading(btn, false); }
  });

  function renderMapping(info) {
    importForm.elements.name.value = info.filename.replace(/\.(csv|xlsx)$/i, "").slice(0, 120);
    const opts = ['<option value="">— none —</option>', ...info.columns.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`)].join("");
    importForm.querySelectorAll("[data-map]").forEach((sel) => {
      sel.innerHTML = opts;
      sel.value = info.suggested_mapping[sel.dataset.map] || "";
    });
    importForm.querySelector("[data-row-count]").textContent = `· ${fmt.num(info.row_count, 0)} rows, first 8 shown`;
    importForm.querySelector("[data-preview-head]").innerHTML = `<tr>${info.columns.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr>`;
    importForm.querySelector("[data-preview-body]").innerHTML = info.preview.map((r) => `<tr>${r.map((v) => `<td>${escapeHtml(v)}</td>`).join("")}</tr>`).join("");
  }

  importForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearErrors(importForm);
    const mapping = {};
    importForm.querySelectorAll("[data-map]").forEach((s) => (mapping[s.dataset.map] = s.value || null));
    const name = importForm.elements.name.value.trim();
    if (name.length < 2) return setFieldError(importForm, "name", "Dataset name must be at least 2 characters.");
    if (!mapping.units) return showFormError(importForm, new Error("Select the column containing energy units."));
    if (!mapping.date && !mapping.month) return showFormError(importForm, new Error("Map a Date column, or a Month column (with Year if months are names or numbers)."));
    const btn = importForm.querySelector('[type="submit"]');
    setLoading(btn, true);
    try {
      const res = await api.post("/api/admin/datasets", { token: upload.token, filename: upload.filename, name, mapping });
      closeModal("upload-modal");
      toast(res.message);
      setTimeout(() => (location.href = `/admin/datasets/${res.item.id}`), 500);
    } catch (err) { showFormError(importForm, err); }
    finally { setLoading(btn, false); }
  });
}
