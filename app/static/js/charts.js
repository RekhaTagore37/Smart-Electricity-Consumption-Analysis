// Chart.js helpers themed from the CSS design tokens; charts re-theme on dark-mode toggle.
import { prefersReducedMotion } from "./motion.js";

const registry = new Set();

export const color = (name, alpha = 1) => {
  const rgb = getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim().split(/\s+/).join(",");
  return `rgba(${rgb},${alpha})`;
};

export const palette = () => [color("primary"), color("accent"), color("success"), color("danger"), color("muted"), color("warning")];

function applyDefaults() {
  const C = window.Chart;
  C.defaults.font.family = "Inter, system-ui, sans-serif";
  C.defaults.font.size = 12;
  C.defaults.color = color("muted");
  C.defaults.borderColor = color("line");
  C.defaults.animation = prefersReducedMotion() ? false : { duration: 900, easing: "easeOutQuart" };
  C.defaults.plugins.legend.labels.usePointStyle = true;
  C.defaults.plugins.legend.labels.boxWidth = 8;
  C.defaults.plugins.legend.labels.boxHeight = 8;
  C.defaults.plugins.tooltip.backgroundColor = color("ink", 0.92);
  C.defaults.plugins.tooltip.titleColor = color("bg");
  C.defaults.plugins.tooltip.bodyColor = color("bg");
  C.defaults.plugins.tooltip.padding = 10;
  C.defaults.plugins.tooltip.cornerRadius = 10;
  C.defaults.plugins.tooltip.displayColors = true;
  C.defaults.plugins.tooltip.boxPadding = 4;
}

export function createChart(canvas, configFactory) {
  if (!canvas || !window.Chart) return null;
  applyDefaults();
  const chart = new window.Chart(canvas, configFactory());
  chart.$factory = configFactory;
  registry.add(chart);
  return chart;
}

export function destroyChart(chart) {
  if (!chart) return;
  registry.delete(chart);
  chart.destroy();
}

window.addEventListener("themechange", () => {
  applyDefaults();
  registry.forEach((chart) => {
    const fresh = chart.$factory();
    chart.data = fresh.data;
    chart.options = fresh.options;
    chart.update("none");
  });
});

export const baseScales = (yTitle) => ({
  x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 12 } },
  y: {
    beginAtZero: true, grid: { color: color("line", 0.7) }, border: { display: false },
    title: yTitle ? { display: true, text: yTitle, color: color("muted") } : undefined,
    ticks: { callback: (v) => new Intl.NumberFormat("en-IN", { notation: "compact" }).format(v) },
  },
});

export function areaGradient(ctx, name) {
  const { chartArea, ctx: c } = ctx.chart;
  if (!chartArea) return color(name, 0.12);
  const g = c.createLinearGradient(0, chartArea.top, 0, chartArea.bottom);
  g.addColorStop(0, color(name, 0.22));
  g.addColorStop(1, color(name, 0));
  return g;
}

/** Horizontal dashed line plugin (used for the 200-unit threshold). */
export const thresholdLine = (value, label) => ({
  id: "threshold",
  afterDatasetsDraw(chart) {
    const { ctx, chartArea, scales } = chart;
    if (value == null || !scales.y) return;
    const y = scales.y.getPixelForValue(value);
    if (y < chartArea.top || y > chartArea.bottom) return;
    ctx.save();
    ctx.strokeStyle = color("danger", 0.8);
    ctx.setLineDash([6, 5]);
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(chartArea.left, y);
    ctx.lineTo(chartArea.right, y);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = color("danger");
    ctx.font = "600 11px Inter, sans-serif";
    ctx.textAlign = "right";
    ctx.fillText(label, chartArea.right - 4, y - 6);
    ctx.restore();
  },
});
