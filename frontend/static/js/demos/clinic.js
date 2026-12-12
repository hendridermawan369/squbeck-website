/* Clinic & pharmacy demo: FEFO pick list and reorder proposal (/api/v1/demos/clinic/pharmacy/*). Dataset views come from datasets.js. */
(() => {
  "use strict";
  const { $, api, esc, num, money, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-fefo-form]")) return;
  const API = "/api/v1/demos/clinic/pharmacy";
  const values = (f) => Object.fromEntries([...new FormData(f)].map(([k, v]) => [k, k === "sku" ? v : Number(v)]));

  $("[data-fefo-form]").addEventListener("submit", async (e) => {
    e.preventDefault(); const box = $("[data-fe-result]");
    try {
      const d = await api(`${API}/fefo`, { method: "POST", body: JSON.stringify(values(e.target)) });
      box.innerHTML = `<p class="small"><strong>${esc(d.product.name)}</strong> · ${esc(d.product.form)} · ${esc(d.product.storage)}</p>
        ${d.short ? `<div class="alert alert--warn">Only ${num(d.allocated)} of ${num(d.requested)} units can be issued from usable stock. ${num(d.short)} short: check open orders or substitute only on the pharmacist's decision.</div>` : `<div class="alert alert--ok">All ${num(d.requested)} units allocated from ${d.picks.length} lot(s).</div>`}
        ${D.table([{ label: "#", render: () => "" }, { key: "lot_id", label: "Lot" }, { key: "bin", label: "Bin" }, { label: "Expiry", render: (p) => date(p.expiry_date) }, { label: "Days left", num: true, render: (p) => p.days_left }, { label: "Take", num: true, render: (p) => `<strong>${num(p.take)}</strong>` }, { label: "In lot", num: true, render: (p) => num(p.quantity) }], d.picks, { empty: "No usable lot.", caption: "Pick list" })}
        ${d.skipped.length ? `<h3 class="h3-size">Skipped lots</h3>${D.table([{ key: "lot_id", label: "Lot" }, { key: "bin", label: "Bin" }, { label: "Expiry", render: (p) => date(p.expiry_date) }, { label: "Units", num: true, render: (p) => num(p.quantity) }, { label: "Why", render: (p) => D.chip(p.reason) }], d.skipped, { caption: "Skipped lots" })}` : ""}`;
      box.querySelectorAll("tbody tr").forEach((tr, i) => { const c = tr.querySelector("td"); if (c && !c.textContent) c.textContent = String(i + 1); });
    } catch (err) { box.innerHTML = SQB.errorBox(err); }
  });

  async function reorder(e) {
    e?.preventDefault();
    const d = await api(`${API}/reorder`, { method: "POST", body: JSON.stringify(values($("[data-re-form]"))) });
    const counts = d.items.reduce((a, r) => ((a[r.status] = (a[r.status] || 0) + 1), a), {});
    $("[data-re-tiles]").innerHTML = [["Order now", counts["Order now"] || 0, "below reorder point"], ["Watch", counts.Watch || 0, "cover close to lead time"], ["Proposed lines", d.order_lines, "after rounding to packs"], ["Proposed value", money(d.order_value, 0), "at unit cost"]]
      .map(([l, v, s], i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${l}</span><span class="tile__value">${esc(v)}</span><span class="tile__sub">${esc(s)}</span></div>`).join("");
    $('[data-count="reorder"]').textContent = counts["Order now"] || "";
    $("[data-re-table]").innerHTML = D.table([{ key: "name", label: "Product" }, { key: "vendor_name", label: "Vendor" }, { label: "Lead (d)", num: true, render: (r) => r.lead_days },
      { label: "Use/day", num: true, render: (r) => num(r.daily_use, 1) }, { label: "Usable", num: true, render: (r) => num(r.usable) }, { label: "Not usable", num: true, render: (r) => (r.not_usable ? D.chip(num(r.not_usable)) : "0") },
      { label: "On order", num: true, render: (r) => num(r.on_order) }, { label: "Cover (d)", num: true, render: (r) => (r.days_cover == null ? "–" : num(r.days_cover, 1)) },
      { label: "Reorder at", num: true, render: (r) => num(r.reorder_point) }, { label: "Propose", num: true, render: (r) => (r.suggested ? `<strong>${num(r.suggested)}</strong>` : "–") }, { label: "Status", render: (r) => D.chip(r.status) }],
      d.items, { caption: "Reorder proposal" });
    CH.hbars($("[data-re-chart]"), { label: "Order value by vendor", items: d.by_vendor.map((x) => ({ ...x, color: CH.C.forest })), format: (v) => "$" + CH.fmtShort(v) });
  }
  $("[data-re-form]").addEventListener("submit", (e) => reorder(e).catch((err) => ($("[data-re-table]").innerHTML = SQB.errorBox(err))));
  $("[data-reset]").addEventListener("click", () => { window.SQBDatasets?.reset(); $("[data-re-form]").reset(); $("[data-fefo-form]").reset(); $("[data-fe-result]").innerHTML = '<p class="sub">Choose a product and quantity.</p>'; reorder(); SQB.toast({ title: "Demo reset" }); });
  SQBApp.onView((v) => { if (v === "reorder") reorder().catch(() => {}); });
  api(`${API}/products`).then((d) => {
    $("[data-fe-sku]").innerHTML = d.items.map((p) => `<option value="${esc(p.sku)}">${esc(p.name)} · ${esc(p.form)}</option>`).join("");
    SQBApp.start();
  });
})();
