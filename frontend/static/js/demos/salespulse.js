/* SalesPulse demo: target vs actual and the pipeline forecast (/api/v1/demos/salespulse). Other views come from datasets.js. */
(() => {
  "use strict";
  const { $, api, esc, money, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-sp-tiles]")) return;
  const API = "/api/v1/demos/salespulse", usd = (v) => "$" + CH.fmtShort(v);
  const DEF = { Qualified: 10, "Site survey": 25, "Proposal sent": 45, Negotiation: 70, "Verbal commit": 90 };
  const tiles = (el, list) => (el.innerHTML = list.map((x, i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(x.label)}</span><span class="tile__value">${esc(x.value)}</span><span class="tile__sub">${x.tone === "warn" ? '<span class="delta delta--warn">review</span> ' : ""}${esc(x.sub)}</span></div>`).join(""));

  async function overview() {
    const d = await api(`${API}/overview`);
    tiles($("[data-sp-tiles]"), d.tiles);
    $("[data-sp-c0]").textContent = d.charts[0].title; $("[data-sp-c1]").textContent = d.charts[1].title;
    CH.bars($("[data-sp-chart0]"), { label: d.charts[0].title, labels: d.charts[0].labels, series: [{ ...d.charts[0].series[0], color: CH.C.grey }, { ...d.charts[0].series[1], color: CH.C.forest }], format: usd, height: 260 });
    CH.hbars($("[data-sp-chart1]"), { label: d.charts[1].title, items: d.charts[1].items.map((x) => ({ ...x, color: x.value < 100 ? CH.C.warn : CH.C.forest })), format: (v) => v + "%" });
  }
  const form = $("[data-prob]");
  Object.entries(DEF).forEach(([k, v]) => (form.elements[k].value = v));
  let t;
  async function pipeline() {
    const probabilities = Object.fromEntries(Object.keys(DEF).map((k) => [k, Number(form.elements[k].value || 0)]));
    try {
      const d = await api(`${API}/pipeline`, { method: "POST", body: JSON.stringify({ probabilities, stale_days: Number(form.elements.stale_days.value || 21) }) });
      tiles($("[data-pi-tiles]"), d.tiles);
      CH.hbars($("[data-pi-funnel]"), { label: "Open pipeline by stage", items: d.funnel.map((x) => ({ ...x, color: CH.C.forest })), format: usd });
      CH.bars($("[data-pi-month]"), { label: "Weighted pipeline by close month", labels: d.by_month.map((x) => x.label), series: [{ name: "Weighted", values: d.by_month.map((x) => x.value), color: CH.C.lime }], format: usd, height: 220 });
      CH.hbars($("[data-pi-lost]"), { label: "Lost value by reason", items: d.lost.map((x) => ({ ...x, color: CH.C.warn })), format: usd });
      $('[data-count="pipeline"]').textContent = d.stale.length || "";
      $("[data-pi-stale]").innerHTML = D.table([{ key: "opportunity_id", label: "Opportunity" }, { key: "customer", label: "Customer" }, { key: "rep", label: "Rep" }, { key: "product_line", label: "Product line" },
        { label: "Stage", render: (o) => D.chip(o.stage) }, { label: "Value", num: true, render: (o) => money(o.amount, 0) }, { label: "Close", render: (o) => date(o.close_date) },
        { label: "Idle (days)", num: true, render: (o) => o.days_idle }], d.stale, { empty: "No stale opportunities.", caption: "Stale opportunities" });
    } catch (err) { $("[data-pi-tiles]").innerHTML = SQB.errorBox(err); }
  }
  form.addEventListener("input", () => { clearTimeout(t); t = setTimeout(pipeline, 250); });
  form.addEventListener("submit", (e) => e.preventDefault());
  $("[data-reset]").addEventListener("click", () => { Object.entries(DEF).forEach(([k, v]) => (form.elements[k].value = v)); form.elements.stale_days.value = 21; window.SQBDatasets?.reset(); pipeline(); SQB.toast({ title: "Demo reset" }); });
  SQBApp.onView((v) => { if (v === "pipeline") pipeline(); });
  overview().then(() => { pipeline(); SQBApp.start(); }).catch((err) => { $("[data-sp-tiles]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
