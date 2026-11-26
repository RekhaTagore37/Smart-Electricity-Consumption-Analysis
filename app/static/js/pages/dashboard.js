import { areaGradient, baseScales, color, createChart, thresholdLine } from "../charts.js";
import { prefersReducedMotion } from "../motion.js";
import { fmt } from "../ui.js";

export function init() {
  const raw = document.getElementById("dashboard-data");
  const data = raw ? JSON.parse(raw.textContent) : null;

  document.querySelectorAll("[data-datetime]").forEach((el) => (el.textContent = fmt.date(el.dataset.datetime)));

  if (!prefersReducedMotion()) {
    gsap.from("[data-bar]", { scaleX: 0, duration: 1.2, ease: "expo.out", stagger: 0.06, delay: 0.3 });
  }

  const canvas = document.getElementById("usage-chart");
  if (!data || !canvas) return;
  const { labels, actual, forecast, threshold } = data.chart;

  // Merge forecast months that extend beyond the last actual reading onto the x-axis.
  const allLabels = [...labels];
  forecast.forEach((f) => { if (!allLabels.includes(f.label)) allLabels.push(f.label); });
  const actualSeries = allLabels.map((l) => { const i = labels.indexOf(l); return i >= 0 ? actual[i] : null; });
  const forecastSeries = allLabels.map((l) => forecast.find((f) => f.label === l)?.value ?? null);

  createChart(canvas, () => ({
    type: "bar",
    data: {
      labels: allLabels,
      datasets: [
        {
          type: "bar", label: "Actual units", data: actualSeries, borderRadius: 6, maxBarThickness: 26,
          backgroundColor: (ctx) => (ctx.raw != null && ctx.raw >= threshold ? color("danger", 0.75) : color("primary", 0.8)),
        },
        {
          type: "line", label: "Forecast", data: forecastSeries, spanGaps: true, tension: 0.35,
          borderColor: color("accent"), borderWidth: 2.5, pointRadius: 4, pointHoverRadius: 6,
          pointBackgroundColor: color("surface"), pointBorderColor: color("accent"), pointBorderWidth: 2,
          fill: false, backgroundColor: (ctx) => areaGradient(ctx, "accent"),
        },
      ],
    },
    options: {
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: { ...baseScales("Units (kWh)"), y: { ...baseScales().y, suggestedMax: threshold * 1.15 } },
      plugins: {
        legend: { position: "top", align: "end" },
        tooltip: { callbacks: { label: (c) => (c.raw == null ? null : `${c.dataset.label}: ${fmt.num(c.raw)} units`) } },
      },
    },
    plugins: [thresholdLine(threshold, `Limit ${threshold}`)],
  }));
}
