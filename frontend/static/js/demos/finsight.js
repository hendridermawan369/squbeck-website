/* FinSight demo: cash position and the 13-week forecast scenario (/api/v1/demos/finsight). Other views come from datasets.js. */
(() => {
  "use strict";
  const { $, $$, api, esc, num } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-fs-tiles]")) return;
  const API = "/api/v1/demos/finsight", usd = (v) => "$" + CH.fmtShort(v);
  const tiles = (el, list) => (el.innerHTML = list.map((x, i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(x.label)}</span><span class="tile__value">${esc(x.value)}</span><span class="tile__sub">${x.tone === "warn" ? '<span class="delta delta--warn">review</span> ' : ""}${esc(x.sub)}</span></div>`).join(""));

  async function summary() {
    const d = await api(`${API}/summary`);
    tiles($("[data-fs-tiles]"), d.tiles);
    $("[data-fs-c0]").textContent = d.charts[0].title; $("[data-fs-c1]").textContent = d.charts[1].title;
    CH.area($("[data-fs-chart0]"), { label: d.charts[0].title, labels: d.charts[0].labels, series: [{ ...d.charts[0].series[0], color: CH.C.forest }], format: usd, height: 260 });
    CH.hbars($("[data-fs-chart1]"), { label: d.charts[1].title, items: d.charts[1].items.map((x) => ({ ...x, color: CH.C.forest })), format: usd });
  }

  const form = $("[data-fc-form]");
  const params = () => ({ collection_delay_days: Number(form.collection_delay_days.value), defer_payables_days: Number(form.defer_payables_days.value),
    min_cash: Number(form.min_cash.value || 0), include_run_rate: form.include_run_rate.checked });
  let t;
  async function forecast() {
    const p = params();
    $$("[data-out]", form).forEach((o) => (o.textContent = p[o.dataset.out] > 0 && o.dataset.out === "collection_delay_days" ? "+" + p[o.dataset.out] : p[o.dataset.out]));
    try {
      const d = await api(`${API}/forecast`, { method: "POST", body: JSON.stringify(p) });
      tiles($("[data-fc-tiles]"), [{ label: "Opening cash", value: "USD " + num(d.opening), sub: "30 Sep 2026" }, { label: "Cash after 13 weeks", value: "USD " + num(d.closing), sub: `${d.closing >= d.opening ? "+" : "−"}USD ${num(Math.abs(d.closing - d.opening))}` },
        { label: "Lowest week", value: "USD " + num(d.lowest.closing), sub: d.lowest.week, tone: d.lowest.closing < p.min_cash ? "warn" : "" },
        { label: "Weeks below minimum", value: String(d.breaches.length), sub: d.breaches.length ? `first: ${d.breaches[0]}` : `minimum USD ${num(p.min_cash)}`, tone: d.breaches.length ? "warn" : "" }]);
      const labels = d.weeks.map((w) => w.week.split(" – ")[0]);
      CH.area($("[data-fc-chart0]"), { label: "Closing cash vs minimum", labels, series: [{ name: "Closing cash", values: d.weeks.map((w) => w.closing), color: CH.C.forest }, { name: "Minimum", values: d.weeks.map(() => p.min_cash), color: CH.C.warn }], format: usd, height: 240 });
      CH.bars($("[data-fc-chart1]"), { label: "Cash in and out per week", labels, series: [{ name: "In", values: d.weeks.map((w) => w.in_ar + w.in_run), color: CH.C.lime }, { name: "Out", values: d.weeks.map((w) => w.out_ap + w.out_payroll + w.out_tax + w.out_run), color: CH.C.forest }], format: usd, height: 240 });
      $("[data-fc-table]").innerHTML = D.table([{ key: "week", label: "Week" }, { label: "Opening", num: true, render: (w) => num(w.opening) }, { label: "Customers (open)", num: true, render: (w) => num(w.in_ar) },
        { label: "Customers (new)", num: true, render: (w) => num(w.in_run) }, { label: "Suppliers", num: true, render: (w) => num(w.out_ap + w.out_run) }, { label: "Payroll", num: true, render: (w) => num(w.out_payroll) },
        { label: "Tax", num: true, render: (w) => num(w.out_tax) }, { label: "Closing", num: true, render: (w) => `<strong>${num(w.closing)}</strong>` }, { label: "", render: (w) => D.chip(w.status) }], d.weeks, { caption: "13-week forecast" });
      const a = d.assumptions;
      $("[data-fc-assume]").textContent = `Assumptions: payroll USD ${num(a.payroll)} on the 24th, tax USD ${num(a.tax)} on the 12th; new business collected at USD ${num(a.run_rate_in)} a week${a.run_rate_in_from_week ? ` from week ${a.run_rate_in_from_week}` : " (excluded)"}; new supplier bills paid at USD ${num(a.run_rate_out)} a week.`;
    } catch (err) { $("[data-fc-tiles]").innerHTML = SQB.errorBox(err); }
  }
  form.addEventListener("input", () => { clearTimeout(t); t = setTimeout(forecast, 200); });
  form.addEventListener("submit", (e) => e.preventDefault());
  $("[data-reset]").addEventListener("click", () => { form.reset(); window.SQBDatasets?.reset(); forecast(); summary(); SQB.toast({ title: "Demo reset" }); });
  SQBApp.onView((v) => { if (v === "forecast") forecast(); if (v === "overview") summary(); });
  summary().then(() => SQBApp.start()).catch((err) => { $("[data-fs-tiles]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
