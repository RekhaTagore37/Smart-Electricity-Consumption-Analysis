import { DataTable } from "../components/data-table.js";
import { escapeHtml, fmt } from "../ui.js";

export function init() {
  const root = document.getElementById("records-table");
  const imputed = root.querySelector("[data-imputed]");
  const table = new DataTable(root, {
    url: `/api/admin/datasets/${window.DATASET_ID}/records`,
    perPage: 15,
    extraParams: () => ({ imputed: imputed.checked ? "1" : "" }),
    renderRow: (r) => `<tr><td class="font-medium">${escapeHtml(r.region)}</td><td class="tabular">${escapeHtml(r.period)}</td>
      <td class="text-right tabular">${fmt.num(r.units, 2)}</td>
      <td>${r.imputed ? '<span class="badge badge-warning">Imputed</span>' : '<span class="text-caption text-muted">Original</span>'}</td></tr>`,
  });
  imputed.addEventListener("change", () => table.reload());
  table.load();
}
