// Reusable server-driven table: search (debounced), filters, pagination,
// skeleton loading, empty and error states. Rows are rendered by a callback.
import { api } from "../api.js";
import { prefersReducedMotion } from "../motion.js";
import { debounce } from "../ui.js";

export class DataTable {
  /**
   * @param {HTMLElement} root   element produced by the `table_shell` macro
   * @param {object} opts        { url, renderRow(item) -> html, filters: {name: element}, perPage, onLoad(res) }
   */
  constructor(root, { url, renderRow, filters = {}, perPage = 10, onLoad, extraParams } = {}) {
    this.root = root;
    this.url = url;
    this.renderRow = renderRow;
    this.filters = filters;
    this.perPage = perPage;
    this.onLoad = onLoad;
    this.extraParams = extraParams;
    this.page = 1;
    this.meta = null;
    this.body = root.querySelector("[data-table-body]");
    this.cols = root.querySelectorAll("thead th").length;
    this.search = root.querySelector("[data-table-search]");
    this.requestId = 0;

    this.search?.addEventListener("input", debounce(() => this.reload(), 300));
    Object.values(filters).forEach((el) => el.addEventListener("change", () => this.reload()));
    root.querySelector('[data-page="prev"]').addEventListener("click", () => this.go(this.page - 1));
    root.querySelector('[data-page="next"]').addEventListener("click", () => this.go(this.page + 1));
    root.querySelector("[data-table-retry]")?.addEventListener("click", () => this.load());
  }

  params() {
    const p = { page: this.page, per_page: this.perPage, q: this.search?.value.trim() || "" };
    for (const [k, el] of Object.entries(this.filters)) p[k] = el.value;
    return { ...p, ...(this.extraParams?.() || {}) };
  }

  reload() { this.page = 1; return this.load(); }

  go(page) {
    if (!this.meta || page < 1 || page > this.meta.pages) return;
    this.page = page;
    this.load();
  }

  skeleton() {
    const cell = '<td><div class="skeleton h-4 w-3/4"></div></td>';
    this.body.innerHTML = Array.from({ length: 4 }, () => `<tr>${cell.repeat(this.cols)}</tr>`).join("");
  }

  state(name) {
    this.root.querySelector("[data-table-empty]").hidden = name !== "empty";
    this.root.querySelector("[data-table-error]").hidden = name !== "error";
    this.root.querySelector("table").hidden = name === "empty" || name === "error";
    this.root.querySelector("[data-table-pager]").hidden = name !== "rows" || !this.meta;
  }

  async load() {
    const id = ++this.requestId;
    this.state("loading");
    this.skeleton();
    try {
      const res = await api.get(this.url, this.params());
      if (id !== this.requestId) return; // a newer request superseded this one
      this.meta = res.meta || null;
      const items = res.items || [];
      this.onLoad?.(res);
      if (!items.length) return this.state("empty");
      this.body.innerHTML = items.map((item) => this.renderRow(item)).join("");
      this.state("rows");
      if (this.meta) {
        const start = (this.meta.page - 1) * this.meta.per_page + 1;
        const end = start + items.length - 1;
        this.root.querySelector("[data-table-summary]").textContent = `${start}–${end} of ${this.meta.total}`;
        this.root.querySelector('[data-page="prev"]').disabled = this.meta.page <= 1;
        this.root.querySelector('[data-page="next"]').disabled = this.meta.page >= this.meta.pages;
      }
      if (!prefersReducedMotion()) {
        gsap.fromTo(this.body.children, { opacity: 0, y: 6 }, { opacity: 1, y: 0, duration: 0.35, stagger: 0.025, ease: "power2.out", clearProps: "transform" });
      }
    } catch (err) {
      if (id !== this.requestId) return;
      this.root.querySelector("[data-table-error-text]").textContent = err.message;
      this.state("error");
    }
  }
}
