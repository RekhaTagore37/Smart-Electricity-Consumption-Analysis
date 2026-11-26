import { api } from "../api.js";
import { DataTable } from "../components/data-table.js";
import { clearErrors, enhanceForm, showFormError, validateForm } from "../forms.js";
import { confirmDialog, escapeHtml, fmt, setLoading, toast } from "../ui.js";

const STATUS = { completed: "badge-success", failed: "badge-danger", running: "badge-primary", queued: "badge-neutral" };

export function init() {
  const root = document.getElementById("runs-table");
  let polling = null;

  const table = new DataTable(root, {
    url: "/api/admin/models",
    onLoad: (res) => {
      const live = res.items.find((r) => r.status === "running" || r.status === "queued");
      if (live && !polling) watch(live.id);
    },
    renderRow: (r) => {
      const h = r.metrics?.ceemdan_se_lstm || {};
      const l = r.metrics?.lstm || {};
      return `<tr>
        <td><a class="font-semibold hover:text-primary" href="/admin/models/${r.id}">Run #${r.id}</a>${r.is_active ? ' <span class="badge badge-success ml-1">Production</span>' : ""}
          <div class="text-caption text-muted">${escapeHtml(r.created_by || "")}</div></td>
        <td><span class="badge ${STATUS[r.status]}">${escapeHtml(r.status)}</span>${r.error ? `<div class="mt-1 max-w-[220px] truncate text-caption text-danger" title="${escapeHtml(r.error)}">${escapeHtml(r.error)}</div>` : ""}</td>
        <td class="text-right tabular">${fmt.num(h.MAE, 2)}</td>
        <td class="text-right tabular">${fmt.num(l.MAE, 2)}</td>
        <td class="text-right tabular">${h.MAPE != null ? fmt.num(h.MAPE, 2) + "%" : "—"}</td>
        <td class="text-muted">${fmt.date(r.created_at)}</td>
        <td class="text-right">
          ${r.status === "completed" && !r.is_active ? `<button type="button" class="btn btn-secondary btn-sm" data-activate="${r.id}">Activate</button>` : ""}
          ${!r.is_active && !["running", "queued"].includes(r.status) ? `<button type="button" class="btn btn-danger-ghost btn-sm" data-delete="${r.id}">Delete</button>` : ""}
        </td></tr>`;
    },
  });
  table.load();

  root.addEventListener("click", async (e) => {
    const act = e.target.closest("[data-activate]");
    const del = e.target.closest("[data-delete]");
    try {
      if (act) { toast((await api.post(`/api/admin/models/${act.dataset.activate}/activate`)).message); table.load(); }
      if (del) {
        if (!(await confirmDialog(`Delete run #${del.dataset.delete} and its model files?`))) return;
        toast((await api.del(`/api/admin/models/${del.dataset.delete}`)).message); table.load();
      }
    } catch (err) { toast(err.message, "error"); }
  });

  // ---------------------------------------------------------------- start a run
  const form = document.getElementById("train-form");
  enhanceForm(form);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearErrors(form);
    if (!validateForm(form)) return form.querySelector("details").open = true;
    const params = {};
    form.querySelectorAll("details [name]").forEach((i) => (params[i.name] = i.value));
    const dataset_ids = [...form.querySelectorAll('input[name="dataset_ids"]:checked')].map((i) => +i.value);
    const include_households = form.elements.include_households.checked;
    if (!dataset_ids.length && !include_households) return showFormError(form, new Error("Select at least one dataset or include household readings."));
    const btn = form.querySelector('[type="submit"]');
    setLoading(btn, true);
    try {
      const res = await api.post("/api/admin/models", { params, dataset_ids, include_households });
      toast(res.message);
      watch(res.item.id);
      table.load();
    } catch (err) { showFormError(form, err); }
    finally { setLoading(btn, false); }
  });

  // ---------------------------------------------------------------- live progress
  const live = document.querySelector("[data-live]");
  function watch(id) {
    clearInterval(polling);
    live.hidden = false;
    const tick = async () => {
      try {
        const { item } = await api.get(`/api/admin/models/${id}`, { full: 1 });
        live.querySelector("[data-live-title]").textContent = `Run #${id} — ${item.status}`;
        live.querySelector("[data-live-pct]").textContent = `${item.progress}%`;
        live.querySelector("[data-live-bar]").style.transform = `scaleX(${item.progress / 100})`;
        live.querySelector("[data-live-stage]").textContent = item.stage || "";
        const log = live.querySelector("[data-live-log]");
        log.textContent = (item.log || "").split("\n").slice(-30).join("\n");
        log.scrollTop = log.scrollHeight;
        if (item.status === "completed" || item.status === "failed") {
          clearInterval(polling);
          polling = null;
          toast(item.status === "completed" ? `Run #${id} finished.` : `Run #${id} failed: ${item.error}`, item.status === "completed" ? "success" : "error", 8000);
          live.querySelector(".animate-spin")?.classList.add("hidden");
          table.load();
          if (item.status === "completed") setTimeout(() => (location.href = `/admin/models/${id}`), 1200);
        }
      } catch (err) {
        clearInterval(polling);
        polling = null;
        toast(err.message, "error");
      }
    };
    tick();
    polling = setInterval(tick, 2000);
  }
}
