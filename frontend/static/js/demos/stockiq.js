/* StockIQ demo: stock position, ABC/XYZ matrix and the reorder-and-transfer plan (/api/v1/demos/stockiq). */
(() => {
  "use strict";
  const { $, api, esc, num, money } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-si-tiles]")) return;
  const API = "/api/v1/demos/stockiq", usd = (v) => "$" + CH.fmtShort(v);
  const tiles = (el, list) => (el.innerHTML = list.map((x, i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(x.label)}</span><span class="tile__value">${esc(x.value)}</span><span class="tile__sub">${x.tone === "warn" ? '<span class="delta delta--warn">review</span> ' : ""}${esc(x.sub)}</span></div>`).join(""));
  let plan = null;

  async function overview() {
    const d = await api(`${API}/overview`);
    tiles($("[data-si-tiles]"), d.tiles);
    d.charts.forEach((c, i) => { $(`[data-si-c${i}]`).textContent = c.title; CH.hbars($(`[data-si-chart${i}]`), { label: c.title, items: c.items.map((x) => ({ ...x, color: /180/.test(x.label) ? CH.C.warn : CH.C.forest })), format: usd }); });
  }
  const params = () => Object.fromEntries([...new FormData($("[data-plan-form]"))].map(([k, v]) => [k, Number(v)]));
  async function run(e) {
    e?.preventDefault();
    try {
      plan = await api(`${API}/plan`, { method: "POST", body: JSON.stringify(params()) });
      tiles($("[data-pl-tiles]"), plan.tiles);
      $('[data-count="plan"]').textContent = plan.rows.filter((r) => r.order_qty).length || "";
      $("[data-pl-transfers]").innerHTML = D.table([{ key: "sku", label: "SKU" }, { key: "name", label: "Product" }, { key: "from", label: "From" }, { key: "to", label: "To" },
        { label: "Units", num: true, render: (t) => num(t.quantity) }, { label: "Value", num: true, render: (t) => money(t.value, 2) }], plan.transfers.slice(0, 40), { empty: "No transfers needed.", caption: "Transfers" }) +
        (plan.transfers.length > 40 ? `<p class="small muted">First 40 of ${plan.transfers.length} transfers.</p>` : "");
      positions(); matrix();
    } catch (err) { $("[data-pl-tiles]").innerHTML = SQB.errorBox(err); }
  }
  function positions() {
    const show = $("[data-pl-show]").value;
    const rows = plan.rows.filter((r) => !show || r.status !== "OK").slice(0, 120);
    $("[data-pl-table]").innerHTML = D.table([{ key: "sku", label: "SKU" }, { key: "name", label: "Product" }, { key: "warehouse", label: "DC" }, { key: "class", label: "Class" },
      { label: "Weekly", num: true, render: (r) => num(r.weekly, 1) }, { label: "Safety", num: true, render: (r) => num(r.safety) }, { label: "Reorder at", num: true, render: (r) => num(r.rop) },
      { label: "Max", num: true, render: (r) => num(r.max) }, { label: "On hand", num: true, render: (r) => num(r.on_hand) }, { label: "On order", num: true, render: (r) => num(r.on_order) },
      { label: "Order", num: true, render: (r) => (r.order_qty ? `<strong>${num(r.order_qty)}</strong>` : "–") }, { label: "Status", render: (r) => D.chip(r.status) }], rows, { caption: "Positions" }) +
      '<p class="small muted">Up to 120 positions shown, most urgent first.</p>';
  }
  function matrix() {
    const m = plan.matrix, total = Object.values(m).reduce((a, x) => a + x.value, 0) || 1;
    const cell = (k) => `<td class="mx mx-${k}"><strong>${m[k].count}</strong> SKUs<br><span class="small">${(m[k].value / total * 100).toFixed(1)}% of value</span></td>`;
    $("[data-matrix]").innerHTML = `<div class="table-wrap"><table class="data abc"><caption class="sr-only">ABC/XYZ matrix</caption><thead><tr><th scope="col"></th><th scope="col">X · steady</th><th scope="col">Y · variable</th><th scope="col">Z · erratic</th></tr></thead><tbody>
      ${["A", "B", "C"].map((a) => `<tr><th scope="row">${a} · ${{ A: "top value", B: "middle", C: "long tail" }[a]}</th>${["X", "Y", "Z"].map((x) => cell(a + x)).join("")}</tr>`).join("")}</tbody></table></div>
      <p class="small muted">Thresholds come from the planning form (A up to ${params().abc_a}% of cumulative value, B up to ${params().abc_b}%). A SKU takes its most erratic pattern across the three DCs.</p>`;
  }
  $("[data-plan-form]").addEventListener("submit", run);
  $("[data-pl-show]").addEventListener("change", positions);
  $("[data-reset]").addEventListener("click", () => { $("[data-plan-form]").reset(); window.SQBDatasets?.reset(); run(); SQB.toast({ title: "Demo reset" }); });
  Promise.all([overview(), run()]).then(() => SQBApp.start()).catch((err) => { $("[data-si-tiles]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
