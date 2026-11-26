// Renders a prediction (from /api/forecast or /api/predictions) as a rich result card.
import { escapeHtml, fmt, levelBadge } from "../ui.js";

const LEVEL_BAR = { safe: "bg-success", approaching: "bg-warning", exceeded: "bg-danger" };
const INSIGHT_DOT = { warning: "bg-warning", success: "bg-success", info: "bg-primary", tip: "bg-accent" };

export function forecastCard(p, warningRatio = 0.9) {
  const pct = Math.min(100, (p.predicted_units / p.threshold_units) * 100);
  const bill = p.bill_breakdown || {};
  const d = p.decomposition || {};
  const over = p.remaining_units < 0;

  const billRows = (bill.lines || []).map((l) => `<tr><td>${escapeHtml(l.range)}</td><td class="text-right tabular">${fmt.num(l.units)}</td>
      <td class="text-right tabular">₹${fmt.num(l.rate, 2)}</td><td class="text-right tabular">${fmt.inr(l.amount)}</td></tr>`).join("");

  const entropyRows = (d.report || []).map((r) => `<tr>
      <td>${escapeHtml(r.component)}</td><td class="text-right tabular">${fmt.num(r.entropy, 4)}</td>
      <td class="text-right">${r.selected ? '<span class="badge badge-primary">Selected</span>' : '<span class="text-caption text-muted">Dropped</span>'}</td></tr>`).join("");

  const insights = (p.insights || []).map((i) => `<li class="flex gap-3" data-reveal-child>
      <span class="mt-0.5 h-2 w-2 shrink-0 translate-y-1.5 rounded-full ${INSIGHT_DOT[i.type] || "bg-muted"}"></span>
      <div><p class="text-sm font-semibold">${escapeHtml(i.title)}</p><p class="text-sm text-muted">${escapeHtml(i.text)}</p></div></li>`).join("");

  return `
  <div class="card spotlight overflow-hidden">
    <div class="card-pad">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div><p class="eyebrow">Forecast for ${escapeHtml(p.target_label)}</p>
          <p class="mt-1 text-caption text-muted">${escapeHtml(p.variant_label)} · model run #${p.model_run_id ?? "—"} · ${fmt.date(p.created_at)}</p></div>
        ${levelBadge(p.alert_level)}
      </div>
      <div class="mt-6 grid gap-6 sm:grid-cols-3">
        <div data-reveal-child><p class="text-caption text-muted">Predicted consumption</p>
          <p class="mt-1 font-display text-[2.75rem] font-semibold leading-none tracking-tight tabular">${fmt.num(p.predicted_units)}<span class="ml-1 text-base font-medium text-muted">units</span></p></div>
        <div data-reveal-child><p class="text-caption text-muted">Estimated bill</p>
          <p class="mt-1 text-2xl font-semibold tabular">${fmt.inr(p.estimated_bill)}</p><p class="text-caption text-muted">${escapeHtml(bill.band || "")}</p></div>
        <div data-reveal-child><p class="text-caption text-muted">${over ? "Over the limit by" : "Remaining before limit"}</p>
          <p class="mt-1 text-2xl font-semibold tabular ${over ? "text-danger" : ""}">${fmt.num(Math.abs(p.remaining_units))} units</p>
          <p class="text-caption text-muted">Limit ${fmt.num(p.threshold_units, 0)} units</p></div>
      </div>
      <div class="mt-6" data-reveal-child>
        <div class="relative h-3 overflow-hidden rounded-full bg-surface-2">
          <div class="absolute inset-y-0 left-0 origin-left rounded-full ${LEVEL_BAR[p.alert_level]}" style="width:${pct}%" data-fc-bar></div>
          <div class="absolute inset-y-0 w-px bg-ink/40" style="left:${warningRatio * 100}%"></div>
        </div>
        <p class="mt-2 text-caption text-muted tabular">${fmt.num(pct, 0)}% of your limit</p>
      </div>
      ${p.actual_units != null ? `<p class="banner banner-info mt-5">Actual reading for this month: <strong class="tabular">${fmt.num(p.actual_units)} units</strong> (error ${p.error > 0 ? "+" : ""}${fmt.num(p.error)}).</p>` : ""}
      ${d.needs_for_hybrid > 0 ? `<p class="banner banner-warning mt-5">Plain LSTM used. Add ${d.needs_for_hybrid} more month(s) of readings to use the hybrid MCEEMDAN-SE-LSTM model.</p>` : ""}
    </div>

    <div class="grid border-t border-line lg:grid-cols-2">
      <div class="card-pad lg:border-r lg:border-line">
        <h3 class="section-title">Insights</h3>
        <ul class="mt-4 space-y-4">${insights || '<li class="text-sm text-muted">No insights.</li>'}</ul>
      </div>
      <div class="card-pad">
        <h3 class="section-title">Bill breakdown</h3>
        ${billRows ? `<div class="table-wrap mt-3"><table class="table !min-w-0 text-[0.8125rem]">
          <thead><tr><th>Slab</th><th class="text-right">Units</th><th class="text-right">Rate</th><th class="text-right">Amount</th></tr></thead>
          <tbody>${billRows}
            <tr><td colspan="3" class="text-muted">Customer charge</td><td class="text-right tabular">${fmt.inr(bill.customer_charge)}</td></tr>
            <tr><td colspan="3" class="text-muted">Electricity duty</td><td class="text-right tabular">${fmt.inr(bill.duty)}</td></tr>
            <tr><td colspan="3" class="font-semibold">Total</td><td class="text-right font-semibold tabular">${fmt.inr(bill.total)}</td></tr>
          </tbody></table></div>
          <p class="mt-2 text-caption text-muted">${escapeHtml(bill.plan || "")}</p>` : '<p class="mt-3 text-sm text-muted">No tariff configured.</p>'}
      </div>
    </div>

    ${entropyRows ? `<details class="group border-t border-line">
      <summary class="flex cursor-pointer items-center justify-between px-5 py-4 text-sm font-semibold sm:px-6">
        How the hybrid model saw your history <span class="text-muted transition group-open:rotate-180">▾</span></summary>
      <div class="px-5 pb-6 sm:px-6">
        <p class="text-sm text-muted">Your last ${d.history_months} months were decomposed with MCEEMDAN. Components with the lowest Shannon entropy (most predictable) plus the residue were fed to the LSTM.</p>
        <div class="table-wrap mt-3"><table class="table !min-w-0 text-[0.8125rem]"><thead><tr><th>Component</th><th class="text-right">Shannon entropy</th><th class="text-right">Status</th></tr></thead><tbody>${entropyRows}</tbody></table></div>
      </div></details>` : ""}
  </div>`;
}
