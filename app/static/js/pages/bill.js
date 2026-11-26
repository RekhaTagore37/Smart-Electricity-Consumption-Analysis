import { api } from "../api.js";
import { enhanceForm, serialize, showFormError, validateForm } from "../forms.js";
import { debounce, escapeHtml, fmt } from "../ui.js";

export function init() {
  const form = document.getElementById("bill-form");
  if (!form) return;
  enhanceForm(form);
  const range = form.querySelector("[data-units-range]");
  const unitsInput = form.elements.units;
  range.value = unitsInput.value;

  const render = (bill) => {
    document.querySelector("[data-total]").textContent = fmt.inr(bill.total);
    document.querySelector("[data-band]").textContent = `${bill.band} · ${fmt.num(bill.units)} units`;
    const rows = bill.lines.map((l) => `<tr><td>${escapeHtml(l.range)}</td><td class="text-right tabular">${fmt.num(l.units)}</td>
      <td class="text-right tabular">${fmt.num(l.rate, 2)}</td><td class="text-right tabular">${fmt.inr(l.amount)}</td></tr>`).join("");
    document.querySelector("[data-lines]").innerHTML = rows + `
      <tr><td colspan="3" class="text-muted">Energy charge</td><td class="text-right tabular">${fmt.inr(bill.energy_charge)}</td></tr>
      <tr><td colspan="3" class="text-muted">Customer charge</td><td class="text-right tabular">${fmt.inr(bill.customer_charge)}</td></tr>
      <tr><td colspan="3" class="text-muted">Electricity duty</td><td class="text-right tabular">${fmt.inr(bill.duty)}</td></tr>
      <tr><td colspan="3" class="font-semibold">Total</td><td class="text-right font-semibold tabular">${fmt.inr(bill.total)}</td></tr>`;
    document.querySelector("[data-plan-note]").textContent = bill.plan;
  };

  const calculate = async () => {
    if (!validateForm(form)) return;
    try { render((await api.post("/api/bill/estimate", serialize(form))).bill); }
    catch (err) { showFormError(form, err); }
  };
  const live = debounce(calculate, 200);

  form.addEventListener("submit", (e) => { e.preventDefault(); calculate(); });
  range.addEventListener("input", () => { unitsInput.value = range.value; live(); });
  unitsInput.addEventListener("input", () => { range.value = unitsInput.value; live(); });
  form.elements.plan_id.addEventListener("change", calculate);
  calculate();
}
