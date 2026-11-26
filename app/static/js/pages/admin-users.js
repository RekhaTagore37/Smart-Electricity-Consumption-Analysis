import { api } from "../api.js";
import { DataTable } from "../components/data-table.js";
import { confirmDialog, escapeHtml, fmt, toast } from "../ui.js";

export function init() {
  const root = document.getElementById("users-table");
  const users = new Map();
  const table = new DataTable(root, {
    url: "/api/admin/users",
    filters: { role: root.querySelector('[data-filter="role"]') },
    onLoad: (res) => res.items.forEach((u) => users.set(u.id, u)),
    renderRow: (u) => {
      const self = u.id === window.CURRENT_USER_ID;
      return `<tr>
        <td><p class="font-semibold">${escapeHtml(u.name)}${self ? ' <span class="badge badge-neutral ml-1">You</span>' : ""}</p><p class="text-caption text-muted">${escapeHtml(u.email)}</p></td>
        <td><span class="badge ${u.role === "admin" ? "badge-primary" : "badge-neutral"}">${escapeHtml(u.role)}</span></td>
        <td><span class="badge badge-dot ${u.active ? "badge-success" : "badge-danger"}">${u.active ? "Active" : "Deactivated"}</span></td>
        <td class="text-right tabular">${u.household_count}</td>
        <td class="text-muted">${fmt.date(u.created_at)}</td>
        <td class="text-right">${self ? "" : `
          <button type="button" class="btn btn-ghost btn-sm" data-role="${u.id}">${u.role === "admin" ? "Make user" : "Make admin"}</button>
          <button type="button" class="btn btn-ghost btn-sm" data-active="${u.id}">${u.active ? "Deactivate" : "Activate"}</button>
          <button type="button" class="btn btn-danger-ghost btn-sm" data-delete="${u.id}">Delete</button>`}</td></tr>`;
    },
  });
  table.load();

  root.addEventListener("click", async (e) => {
    const t = e.target.closest("button[data-role], button[data-active], button[data-delete]");
    if (!t) return;
    try {
      if (t.dataset.role) {
        const u = users.get(+t.dataset.role);
        toast((await api.patch(`/api/admin/users/${u.id}`, { role: u.role === "admin" ? "user" : "admin" })).message);
      } else if (t.dataset.active) {
        const u = users.get(+t.dataset.active);
        toast((await api.patch(`/api/admin/users/${u.id}`, { active: !u.active })).message);
      } else {
        const u = users.get(+t.dataset.delete);
        if (!(await confirmDialog(`Permanently delete ${u.name} and all their households, readings and forecasts?`))) return;
        toast((await api.del(`/api/admin/users/${u.id}`)).message);
      }
      table.load();
    } catch (err) { toast(err.message, "error"); }
  });
}
