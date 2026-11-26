import { api } from "../api.js";
import { baseScales, color, createChart } from "../charts.js";
import { DataTable } from "../components/data-table.js";
import { forecastCard } from "../components/forecast-card.js";
import { confirmDialog, escapeHtml, fmt, levelBadge, openModal, toast } from "../ui.js";

export async function init() {
  const root = document.getElementById("history-table");
  const items = new Map();

  const table = new DataTable(root, {
    url: "/api/predictions",
    filters: { level: root.querySelector('[data-filter="level"]') },
    onLoad: (res) => res.items.forEach((p) => items.set(p.id, p)),
    renderRow: (p) => `<tr class="cursor-pointer" data-open="${p.id}" tabindex="0">
      <td class="font-medium">${escapeHtml(p.target_label)}</td>
      <td class="text-right tabular">${fmt.num(p.predicted_units)}</td>
      <td class="text-right tabular">${p.actual_units != null ? fmt.num(p.actual_units) : '<span class="text-muted">—</span>'}</td>
      <td class="text-right tabular ${p.error > 0 ? "text-danger" : p.error < 0 ? "text-success" : ""}">${p.error != null ? (p.error > 0 ? "+" : "") + fmt.num(p.error) : "—"}</td>
      <td class="text-right tabular">${fmt.inr(p.estimated_bill)}</td>
      <td>${levelBadge(p.alert_level)}</td>
      <td class="text-muted">${escapeHtml(p.variant_label)}</td>
      <td class="text-right"><button type="button" class="btn btn-danger-ghost btn-icon-only btn-sm" data-delete="${p.id}" aria-label="Delete forecast for ${escapeHtml(p.target_label)}">
        <svg class="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/></svg></button></td>
    </tr>`,
  });
  table.load();

  const openDetail = async (id) => {
    const p = items.get(id);
    const { warning_ratio } = await api.get("/api/meta").catch(() => ({ warning_ratio: 0.9 }));
    document.querySelector("[data-detail]").innerHTML = forecastCard(p, warning_ratio);
    openModal("detail-modal");
  };

  root.addEventListener("click", async (e) => {
    const del = e.target.closest("[data-delete]");
    if (del) {
      e.stopPropagation();
      const p = items.get(+del.dataset.delete);
      if (!(await confirmDialog(`Remove the ${p.target_label} forecast from history?`, { okLabel: "Remove" }))) return;
      try { toast((await api.del(`/api/predictions/${p.id}`)).message); table.load(); loadChart(); }
      catch (err) { toast(err.message, "error"); }
      return;
    }
    const row = e.target.closest("[data-open]");
    if (row) openDetail(+row.dataset.open);
  });
  root.addEventListener("keydown", (e) => {
    const row = e.target.closest("[data-open]");
    if (row && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); openDetail(+row.dataset.open); }
  });

  let chart = null;
  async function loadChart() {
    const res = await api.get("/api/predictions", { per_page: 100 }).catch(() => ({ items: [] }));
    const latest = new Map();
    // API returns newest first: keep the first (latest) forecast per target month.
    res.items.forEach((p) => { if (!latest.has(p.target_period)) latest.set(p.target_period, p); });
    const rows = [...latest.values()].sort((a, b) => a.target_period.localeCompare(b.target_period));
    const empty = !rows.length;
    document.querySelector("[data-avp-wrap]").classList.toggle("hidden", empty);
    document.querySelector("[data-avp-empty]").classList.toggle("hidden", !empty);
    if (empty) return;
    const factory = () => ({
      type: "line",
      data: {
        labels: rows.map((r) => r.target_label),
        datasets: [
          { label: "Predicted", data: rows.map((r) => r.predicted_units), borderColor: color("accent"), backgroundColor: color("accent"), tension: 0.3, pointRadius: 4 },
          { label: "Actual", data: rows.map((r) => r.actual_units), borderColor: color("primary"), backgroundColor: color("primary"), tension: 0.3, pointRadius: 4, spanGaps: true },
        ],
      },
      options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false }, scales: baseScales("Units"),
        plugins: { legend: { position: "top", align: "end" } } },
    });
    if (chart) { chart.$factory = factory; chart.data = factory().data; chart.update(); }
    else chart = createChart(document.getElementById("avp-chart"), factory);
  }
  loadChart();
}
