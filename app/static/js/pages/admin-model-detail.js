import { api } from "../api.js";
import { baseScales, color, createChart, palette } from "../charts.js";
import { escapeHtml, fmt, toast } from "../ui.js";

const LABELS = { ceemdan_se_lstm: "MCEEMDAN-SE-LSTM (proposed)", lstm: "LSTM (paper Case I)", persistence: "Naive — last month", seasonal_naive: "Seasonal naive — same month last year" };

export function init() {
  const run = JSON.parse(document.getElementById("run-data").textContent);

  document.querySelector("[data-activate]")?.addEventListener("click", async () => {
    try { toast((await api.post(`/api/admin/models/${run.id}/activate`)).message); setTimeout(() => location.reload(), 600); }
    catch (err) { toast(err.message, "error"); }
  });
  if (!run.metrics || !Object.keys(run.metrics).length) return;

  // ---- metrics table, best value per column highlighted
  const keys = ["MAE", "RMSE", "MAPE", "R", "R2"];
  const best = {};
  keys.forEach((k) => {
    const vals = Object.values(run.metrics).map((m) => m[k]).filter((v) => v != null);
    best[k] = ["R", "R2"].includes(k) ? Math.max(...vals) : Math.min(...vals);
  });
  document.querySelector("[data-metrics-body]").innerHTML = Object.entries(run.metrics).map(([variant, m]) => `<tr>
    <td class="font-medium">${escapeHtml(LABELS[variant] || variant)}</td>
    ${keys.map((k) => `<td class="text-right tabular ${m[k] === best[k] ? "font-semibold text-success" : ""}">${m[k] == null ? "—" : fmt.num(m[k], k.startsWith("R") ? 4 : 3)}${k === "MAPE" && m[k] != null ? "%" : ""}</td>`).join("")}
  </tr>`).join("");

  // ---- per-series test chart
  const series = run.test_samples?.series || [];
  const sel = document.querySelector("[data-series-select]");
  sel.innerHTML = series.map((s, i) => `<option value="${i}">${escapeHtml(s.series)}</option>`).join("");
  let testChart = null;
  const drawTest = () => {
    const s = series[+sel.value || 0];
    if (!s) return;
    const factory = () => ({
      type: "line",
      data: {
        labels: s.periods,
        datasets: [
          { label: "Actual", data: s.actual, borderColor: color("ink"), backgroundColor: color("ink"), borderWidth: 2.5, tension: 0.25, pointRadius: 3 },
          { label: "MCEEMDAN-SE-LSTM", data: s.ceemdan_se_lstm, borderColor: color("primary"), backgroundColor: color("primary"), tension: 0.25, pointRadius: 3 },
          { label: "LSTM", data: s.lstm, borderColor: color("accent"), backgroundColor: color("accent"), borderDash: [5, 4], tension: 0.25, pointRadius: 2 },
          { label: "Last month", data: s.persistence, borderColor: color("muted", 0.6), backgroundColor: color("muted", 0.6), borderDash: [2, 3], pointRadius: 0 },
        ],
      },
      options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false }, scales: baseScales("Units"), plugins: { legend: { position: "top", align: "end" } } },
    });
    if (testChart) { testChart.$factory = factory; testChart.data = factory().data; testChart.update(); }
    else testChart = createChart(document.getElementById("c-test"), factory);
  };
  sel.addEventListener("change", drawTest);
  drawTest();

  // ---- scatter with identity line
  const pts = run.test_samples?.scatter || [];
  const max = Math.max(1, ...pts.flatMap((p) => [p.x, p.y]));
  createChart(document.getElementById("c-scatter"), () => ({
    type: "scatter",
    data: { datasets: [
      { label: "Test forecasts", data: pts, backgroundColor: color("primary", 0.55), pointRadius: 3 },
      { type: "line", label: "Perfect forecast", data: [{ x: 0, y: 0 }, { x: max, y: max }], borderColor: color("danger", 0.7), borderDash: [6, 5], pointRadius: 0 },
    ] },
    options: { maintainAspectRatio: false, plugins: { legend: { display: false } },
      scales: { x: { ...baseScales().y, title: { display: true, text: "Actual" } }, y: { ...baseScales().y, title: { display: true, text: "Predicted" } } } },
  }));

  // ---- loss curves
  const h = run.training_history || {};
  const longest = Math.max(...Object.values(h).map((x) => x.loss?.length || 0), 0);
  createChart(document.getElementById("c-loss"), () => ({
    type: "line",
    data: {
      labels: Array.from({ length: longest }, (_, i) => i + 1),
      datasets: [
        { label: "Hybrid train", data: h.ceemdan_se_lstm?.loss, borderColor: color("primary"), pointRadius: 0, borderWidth: 2 },
        { label: "Hybrid val", data: h.ceemdan_se_lstm?.val_loss, borderColor: color("primary", 0.5), borderDash: [5, 4], pointRadius: 0, borderWidth: 2 },
        { label: "LSTM train", data: h.lstm?.loss, borderColor: color("accent"), pointRadius: 0, borderWidth: 2 },
        { label: "LSTM val", data: h.lstm?.val_loss, borderColor: color("accent", 0.5), borderDash: [5, 4], pointRadius: 0, borderWidth: 2 },
      ],
    },
    options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      scales: { x: { ...baseScales().x, title: { display: true, text: "Epoch" }, ticks: { maxTicksLimit: 8 } }, y: { ...baseScales().y, type: "logarithmic", beginAtZero: false } },
      plugins: { legend: { position: "top", align: "end" } } },
  }));

  // ---- decomposition explorer
  const ent = run.entropy_report || [];
  const dsel = document.querySelector("[data-decomp-select]");
  dsel.innerHTML = ent.map((e, i) => `<option value="${i}">${escapeHtml(e.series)}</option>`).join("");
  let decompChart = null;
  const drawDecomp = () => {
    const e = ent[+dsel.value || 0];
    if (!e) return;
    document.querySelector("[data-entropy-body]").innerHTML = e.report.map((r) => `<tr><td>${escapeHtml(r.component)}</td>
      <td class="text-right tabular">${fmt.num(r.entropy, 4)}</td><td class="text-right">${r.selected ? '<span class="badge badge-primary">Yes</span>' : '<span class="text-muted">No</span>'}</td></tr>`).join("");
    const colors = palette();
    const factory = () => ({
      type: "line",
      data: { labels: e.periods, datasets: e.components.map((c, i) => ({
        label: e.report[i]?.component || `C${i + 1}`, data: c, borderColor: e.report[i]?.selected ? colors[i % 6] : color("muted", 0.35),
        borderWidth: e.report[i]?.selected ? 2 : 1, pointRadius: 0, tension: 0.2,
      })) },
      options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        scales: { x: { ...baseScales().x, ticks: { maxTicksLimit: 6 } }, y: { ...baseScales().y, beginAtZero: false } },
        plugins: { legend: { position: "bottom", labels: { boxWidth: 6, font: { size: 11 } } } } },
    });
    if (decompChart) { decompChart.$factory = factory; decompChart.data = factory().data; decompChart.update(); }
    else decompChart = createChart(document.getElementById("c-decomp"), factory);
  };
  dsel.addEventListener("change", drawDecomp);
  drawDecomp();
}
