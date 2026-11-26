import { api } from "../api.js";
import { color, createChart, palette } from "../charts.js";
import { APPLIANCE_PRESETS, presetKwh } from "../components/appliance-presets.js";
import { DataTable } from "../components/data-table.js";
import { bindForm, clearErrors, fill } from "../forms.js";
import { closeModal, confirmDialog, escapeHtml, fmt, openModal, toast } from "../ui.js";

export function init() {
  const root = document.getElementById("appliance-table");
  const items = new Map();
  let total = 0;
  let chart = null;
  let chartRows = [];

  const renderChart = () => {
    const canvas = document.getElementById("mix-chart");
    if (chart) { chart.data = chart.$factory().data; chart.update(); return; }
    chart = createChart(canvas, () => ({
      type: "doughnut",
      data: {
        labels: chartRows.map((a) => a.name),
        datasets: [{ data: chartRows.map((a) => a.monthly_kwh), backgroundColor: chartRows.map((_, i) => palette()[i % 6]),
          borderColor: color("surface"), borderWidth: 3, hoverOffset: 6 }],
      },
      options: { cutout: "68%", plugins: { legend: { display: false },
        tooltip: { callbacks: { label: (c) => `${c.label}: ${fmt.num(c.raw)} kWh` } } } },
    }));
  };

  const table = new DataTable(root, {
    url: "/api/appliances",
    filters: { category: root.querySelector('[data-filter="category"]') },
    onLoad: (res) => {
      total = res.total_kwh;
      items.clear();
      res.items.forEach((a) => items.set(a.id, a));
      document.querySelector("[data-total-kwh]").textContent = fmt.num(total);
      chartRows = res.items;
      renderChart();
      loadComparison();
    },
    renderRow: (a) => `<tr>
      <td class="font-medium">${escapeHtml(a.name)}</td>
      <td><span class="badge badge-neutral">${escapeHtml(a.category)}</span></td>
      <td class="text-muted tabular">${fmt.num(a.watts, 0)} W × ${a.quantity} · ${fmt.num(a.hours_per_day, 2)} h · ${a.days_per_month} d</td>
      <td class="text-right font-semibold tabular">${fmt.num(a.monthly_kwh)}</td>
      <td class="text-right tabular text-muted">${total ? fmt.num((a.monthly_kwh / total) * 100, 0) : 0}%</td>
      <td class="text-right">
        <button type="button" class="btn btn-ghost btn-icon-only btn-sm" data-edit="${a.id}" aria-label="Edit ${escapeHtml(a.name)}"><svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M17 3a2.85 2.85 0 0 1 4 4L7.5 20.5 2 22l1.5-5.5z"/></svg></button>
        <button type="button" class="btn btn-danger-ghost btn-icon-only btn-sm" data-delete="${a.id}" aria-label="Delete ${escapeHtml(a.name)}"><svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/></svg></button>
      </td></tr>`,
  });
  table.load();

  // Compare appliance estimate with the latest actual reading (real data, if available).
  async function loadComparison() {
    const el = document.querySelector("[data-compare]");
    try {
      const res = await api.get("/api/readings", { per_page: 1 });
      const last = res.items[0];
      el.textContent = last && total
        ? `Your appliance list explains ${fmt.num((total / last.units) * 100, 0)}% of the ${fmt.num(last.units)} units recorded for ${last.label}.`
        : "";
    } catch { el.textContent = ""; }
  }

  const form = document.getElementById("appliance-form");
  const estimate = form.querySelector("[data-estimate]");
  const recompute = () => {
    const v = (n) => parseFloat(form.elements[n].value) || 0;
    estimate.textContent = fmt.num((v("watts") * v("quantity") * v("hours_per_day") * v("days_per_month")) / 1000);
  };
  form.addEventListener("input", recompute);

  const openForm = (a) => {
    form.reset();
    clearErrors(form);
    fill(form, a || { id: "", quantity: 1, days_per_month: 30, category: "other" });
    document.getElementById("appliance-modal-title").textContent = a ? `Edit ${a.name}` : "Add appliance";
    recompute();
    openModal("appliance-modal");
  };
  document.querySelector("[data-new-appliance]").addEventListener("click", () => openForm(null));

  // Quick-add presets open the form pre-filled so the user can confirm or adjust.
  const presetBox = document.querySelector("[data-presets]");
  presetBox.innerHTML = APPLIANCE_PRESETS.map((p, i) => `<button type="button" class="btn btn-secondary btn-sm" data-preset="${i}"
      title="${p.watts} W × ${p.quantity} · ${p.hours_per_day} h/day ≈ ${fmt.num(presetKwh(p))} kWh/month">
      <svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 5v14M5 12h14"/></svg>${escapeHtml(p.name)}</button>`).join("");
  presetBox.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-preset]");
    if (!btn) return;
    openForm(null);
    fill(form, APPLIANCE_PRESETS[+btn.dataset.preset]);
    document.getElementById("appliance-modal-title").textContent = "Add appliance";
    recompute();
  });

  bindForm(form, (d) => (d.id ? api.put(`/api/appliances/${d.id}`, d) : api.post("/api/appliances", d)), {
    onSuccess: () => { closeModal("appliance-modal"); table.load(); },
  });

  root.addEventListener("click", async (e) => {
    const edit = e.target.closest("[data-edit]");
    if (edit) return openForm(items.get(+edit.dataset.edit));
    const del = e.target.closest("[data-delete]");
    if (!del) return;
    const a = items.get(+del.dataset.delete);
    if (!(await confirmDialog(`Remove ${a.name}?`, { okLabel: "Remove" }))) return;
    try { toast((await api.del(`/api/appliances/${a.id}`)).message); table.load(); }
    catch (err) { toast(err.message, "error"); }
  });
}
