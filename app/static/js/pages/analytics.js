import { api } from "../api.js";
import { areaGradient, baseScales, color, createChart } from "../charts.js";
import { countUps } from "../animations.js";
import { debounce, escapeHtml, fmt } from "../ui.js";

export function init() {
  const form = document.querySelector("[data-filters]");
  if (!form) return;
  const regionSel = form.elements.region;
  const errorBox = document.querySelector("[data-error]");
  const charts = {};
  let summary = null;

  const upsert = (key, factory) => {
    if (charts[key]) { charts[key].$factory = factory; const f = factory(); charts[key].data = f.data; charts[key].options = f.options; charts[key].update(); }
    else charts[key] = createChart(document.getElementById(`c-${key}`), factory);
  };

  const setKpi = (key, value, decimals, sub) => {
    const el = document.querySelector(`[data-kpi="${key}"]`);
    el.innerHTML = typeof value === "number" ? `<span data-count="${value}" data-decimals="${decimals}">0</span>` : escapeHtml(value);
    document.querySelector(`[data-kpi-sub="${key}"]`).textContent = sub || " ";
  };

  function render() {
    const s = summary;
    if (s.empty) {
      ["total_units", "avg_monthly", "peak_units", "regions"].forEach((k) => setKpi(k, "—", 0, "No data for these filters"));
      Object.values(charts).forEach((c) => { c.data.labels = []; c.data.datasets.forEach((d) => (d.data = [])); c.update(); });
      document.querySelector("[data-regions]").innerHTML = '<tr><td colspan="4" class="py-8 text-center text-muted">No data for these filters.</td></tr>';
      return;
    }
    const k = s.kpis;
    setKpi("total_units", k.total_units, 0, `${k.months} months`);
    setKpi("avg_monthly", k.avg_monthly, 1, "All selected regions combined");
    setKpi("peak_units", k.peak_units, 0, k.peak_period);
    setKpi("regions", k.regions, 0, `${fmt.num(k.imputed_share, 1)}% of values imputed in cleaning`);
    countUps(document.querySelector("[data-kpis]"));
    document.querySelector("[data-trend-note]").textContent = k.trend_per_month == null ? "" :
      `Linear trend: ${k.trend_per_month >= 0 ? "+" : ""}${fmt.num(k.trend_per_month, 2)} units per month`;

    upsert("monthly", () => ({
      type: "line",
      data: { labels: s.monthly.labels, datasets: [{ label: "Units", data: s.monthly.values, borderColor: color("primary"), borderWidth: 2,
        fill: true, backgroundColor: (ctx) => areaGradient(ctx, "primary"), tension: 0.3, pointRadius: 0, pointHoverRadius: 5 }] },
      options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false }, scales: baseScales("Units"), plugins: { legend: { display: false } } },
    }));
    upsert("profile", () => ({
      type: "bar",
      data: { labels: s.month_profile.labels, datasets: [{ label: "Avg units", data: s.month_profile.values, backgroundColor: color("primary", 0.8), borderRadius: 6, maxBarThickness: 28 }] },
      options: { maintainAspectRatio: false, scales: baseScales(), plugins: { legend: { display: false } } },
    }));
    upsert("season", () => ({
      type: "bar",
      data: { labels: s.seasonal.labels, datasets: [{ label: "Avg units", data: s.seasonal.values,
        backgroundColor: [color("accent", 0.85), color("primary", 0.8), color("success", 0.8)], borderRadius: 8, maxBarThickness: 64 }] },
      options: { maintainAspectRatio: false, scales: baseScales(), plugins: { legend: { display: false } } },
    }));
    upsert("yearly", () => ({
      type: "bar",
      data: { labels: s.yearly.labels, datasets: [{ label: "Total units", data: s.yearly.values, backgroundColor: color("ink", 0.75), borderRadius: 6, maxBarThickness: 40 }] },
      options: { maintainAspectRatio: false, scales: baseScales(), plugins: { legend: { display: false },
        tooltip: { callbacks: { afterLabel: (c) => (s.yearly.yoy[c.dataIndex] == null ? "" : `YoY ${fmt.pct(s.yearly.yoy[c.dataIndex])}`) } } } },
    }));
    document.querySelector("[data-regions]").innerHTML = s.regions.map((r, i) => `<tr>
      <td class="text-muted tabular">${i + 1}</td><td class="font-medium">${escapeHtml(r.region)}</td>
      <td class="text-right tabular">${fmt.num(r.total, 0)}</td><td class="text-right tabular">${fmt.num(r.average, 1)}</td></tr>`).join("");
  }

  let lastDataset = null;
  async function load() {
    errorBox.hidden = true;
    const params = Object.fromEntries(new FormData(form));
    try {
      const res = await api.get("/api/analytics", params);
      if (lastDataset !== params.dataset_id) {
        lastDataset = params.dataset_id;
        regionSel.innerHTML = '<option value="">All regions</option>' + res.regions.map((r) => `<option>${escapeHtml(r)}</option>`).join("");
      }
      summary = res.summary;
      render();
    } catch (err) {
      errorBox.textContent = err.message;
      errorBox.hidden = false;
    }
  }

  form.elements.dataset_id.addEventListener("change", () => { regionSel.value = ""; load(); });
  regionSel.addEventListener("change", load);
  form.addEventListener("input", debounce((e) => { if (e.target.type === "number") load(); }, 500));
  form.querySelector("[data-reset]").addEventListener("click", () => {
    regionSel.value = ""; form.elements.year_from.value = ""; form.elements.year_to.value = ""; load();
  });
  load();
}
