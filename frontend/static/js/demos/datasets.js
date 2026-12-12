/* Generic module view for the Phase 5 demos. Markup:
   <section class="view" id="v-NAME" data-ds="NAME" data-api="/api/v1/demos/xyz"> … [data-ds-filters] [data-ds-tiles] [data-ds-chart0] [data-ds-chart1] [data-ds-table]
   The server decides tiles, charts, columns and filters (backend/modules/datasets.py). A column of kind "ref" renders a button
   with data-ref="<value>" and data-ref-kind="<key>" that page scripts can listen for. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, money, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  const views = $$("[data-ds][data-api]");
  if (!views.length) return;
  const state = {};
  const cell = (c, r) => {
    const v = r[c.key];
    if (v == null || v === "") return "–";
    switch (c.kind) {
      case "ref": return `<button class="rowlink" type="button" data-ref="${esc(v)}" data-ref-kind="${esc(c.key)}">${esc(v)}</button>`;
      case "status": return D.chip(v);
      case "money": return money(v, 2);
      case "num": return typeof v === "number" ? (Number.isInteger(v) ? num(v) : num(v, 1)) : esc(v);
      case "date": return date(String(v).slice(0, 10)) + (String(v).length > 10 ? " " + String(v).slice(11, 16) : "");
      default: return esc(v);
    }
  };
  const color = (c, v) => (c.tone === "warn" ? CH.C.warn : c.tone === "invert" ? (v > 0 ? CH.C.warn : CH.C.forest) : v < 0 ? CH.C.warn : CH.C.forest);
  function chart(el, c) {
    const usd = /USD/.test(c.title), sign = (v) => (v < 0 ? "−" : "");
    const fmt = usd ? (v) => sign(v) + "$" + CH.fmtShort(Math.abs(v)) : (v) => sign(v) + (Number.isInteger(v) ? num(Math.abs(v)) : num(Math.abs(v), 1));
    if (c.type === "bars") CH.bars(el, { label: c.title, labels: c.labels, series: c.series.map((s, i) => ({ ...s, color: s.color || [CH.C.lime, CH.C.forest, CH.C.warn][i % 3] })), format: fmt, height: 240 });
    else if (c.type === "area") CH.area(el, { label: c.title, labels: c.labels, series: c.series.map((s, i) => ({ ...s, color: s.color || [CH.C.forest, CH.C.warn][i % 2] })), format: fmt, height: 240 });
    else CH.hbars(el, { label: c.title, items: c.items.map((x) => ({ ...x, color: color(c, x.value) })), format: fmt });
  }
  async function load(root) {
    const name = root.dataset.ds, base = root.dataset.api;
    const st = (state[name] ||= { page: 1, q: "", group: "", status: "", period: "" });
    const p = new URLSearchParams(Object.entries({ page: st.page, size: 15, q: st.q, group: st.group, status: st.status, period: st.period }).filter(([, v]) => v));
    const f = $("[data-ds-filters]", root);
    try {
      const d = await api(`${base}/${name}?${p}`);
      if (!f.dataset.ready) {
        f.innerHTML = (d.periods ? `<div class="field"><label for="${name}-per">Period</label><select id="${name}-per" data-k="period">${d.periods.map((x) => `<option>${esc(x)}</option>`).join("")}</select></div>` : "") +
          (d.group ? `<div class="field"><label for="${name}-grp">${esc(d.group.label)}</label><select id="${name}-grp" data-k="group"><option value="">All</option>${d.group.options.map((x) => `<option>${esc(x)}</option>`).join("")}</select></div>` : "") +
          (d.statuses.length ? `<div class="field"><label for="${name}-st">Status</label><select id="${name}-st" data-k="status"><option value="">All statuses</option>${d.statuses.map((x) => `<option>${esc(x)}</option>`).join("")}</select></div>` : "") +
          `<div class="field"><label for="${name}-q">Search</label><input id="${name}-q" type="search" placeholder="Search…" data-k="q"></div>`;
        f.dataset.ready = "1";
        let t;
        $$("[data-k]", f).forEach((el) => el.addEventListener(el.tagName === "INPUT" ? "input" : "change", () => {
          clearTimeout(t); t = setTimeout(() => { st[el.dataset.k] = el.value; st.page = 1; load(root); }, el.tagName === "INPUT" ? 250 : 0);
        }));
      }
      $("[data-ds-tiles]", root).innerHTML = d.tiles.map((x, i) => `<div class="tile ${x.tone === "lime" || i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(x.label)}</span><span class="tile__value">${esc(x.value)}</span><span class="tile__sub">${x.tone === "warn" ? '<span class="delta delta--warn">review</span> ' : ""}${esc(x.sub)}</span></div>`).join("");
      d.charts.slice(0, 2).forEach((c, i) => { $(`[data-ds-c${i}]`, root).textContent = c.title; chart($(`[data-ds-chart${i}]`, root), c); });
      const tbl = $("[data-ds-table]", root);
      tbl.innerHTML = D.table(d.columns.map((c) => ({ label: c.label, num: c.num, render: (r) => cell(c, r) })), d.items, { caption: root.querySelector("h1")?.textContent || name });
      tbl.append(D.pager(d.total, d.page, d.size, (pg) => { st.page = pg; load(root); }));
      root.dispatchEvent(new CustomEvent("ds:loaded", { detail: d }));
    } catch (err) { $("[data-ds-tiles]", root).innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; }
  }
  const byName = Object.fromEntries(views.map((v) => [v.id.replace("v-", ""), v]));
  window.SQBDatasets = { reload: (name) => byName[name] && load(byName[name]), reset: () => { Object.keys(state).forEach((k) => delete state[k]); views.forEach((v) => { const f = $("[data-ds-filters]", v); f.innerHTML = ""; delete f.dataset.ready; }); } };
  SQBApp.onView((v) => { if (byName[v]) load(byName[v]); });
})();
