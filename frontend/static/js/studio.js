/* Studio: dashboard, report and workflow builders. Used by the public demo (definitions in sessionStorage) and by the
   Client Portal (definitions saved per organization through /api/v1/portal/views). Root: [data-studio] with
   data-studio-api (query endpoints) and data-studio-store ("session" | "server"); data-can-edit="false" for viewers. */
(() => {
  "use strict";
  const { $, $$, api, esc, num } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  const root = $("[data-studio]"); if (!root) return;
  const API = root.dataset.studioApi, server = root.dataset.studioStore === "server", canEdit = root.dataset.canEdit !== "false";
  const headers = () => (window.SQBPortal?.csrf ? { "X-CSRF-Token": window.SQBPortal.csrf } : {});
  const call = (path, body) => api(API + path, { method: body ? "POST" : "GET", body: body ? JSON.stringify(body) : undefined, headers: headers() });
  const PLURAL = { dashboard: "dashboards", report: "reports", workflow: "workflows" };
  const OPL = { eq: "is", neq: "is not", in: "is one of", contains: "contains", gt: ">", gte: "≥", lt: "<", lte: "≤", is: "is" };
  const AGG = { count: "Count", sum: "Total", avg: "Average", min: "Minimum", max: "Maximum", count_distinct: "Count distinct" };
  const PALETTE = [CH.C.forest, CH.C.lime, CH.C.warn, CH.C.ink, CH.C.grey, CH.C.bad];
  let S = null; // schema
  const cur = { dashboard: null, report: null, workflow: null };

  /* ------------------------------------------------------------------ storage adapters */
  const session = D.session("sqb-studio");
  const Store = server ? {
    cache: null,
    async list(kind) { if (!this.cache) this.cache = (await api("/api/v1/portal/views")).items; return this.cache.filter((v) => v.kind === kind); },
    async save(kind, item) {
      const body = JSON.stringify({ kind, name: item.name, definition: item.definition });
      const v = item.id ? await api(`/api/v1/portal/views/${item.id}`, { method: "PUT", body, headers: headers() }) : await api("/api/v1/portal/views", { method: "POST", body, headers: headers() });
      this.cache = null; return v;
    },
    async remove(kind, id) { await api(`/api/v1/portal/views/${id}`, { method: "DELETE", headers: headers() }); this.cache = null; },
  } : {
    async list(kind) { return session.get()[PLURAL[kind]] || []; },
    async save(kind, item) {
      const all = session.get()[PLURAL[kind]] || [], it = { ...item, id: item.id || "s" + Date.now().toString(36) };
      const i = all.findIndex((x) => x.id === it.id); if (i >= 0) all[i] = it; else all.push(it);
      session.set(PLURAL[kind], all); return it;
    },
    async remove(kind, id) { session.set(PLURAL[kind], (session.get()[PLURAL[kind]] || []).filter((x) => x.id !== id)); },
  };
  const msg = (sel, html) => { const el = $(sel); if (el) el.innerHTML = html; };
  const ok = (sel, text) => msg(sel, `<div class="alert alert--ok">${esc(text)}</div>`);
  const fail = (sel) => (err) => msg(sel, SQB.errorBox(err));

  async function refreshPick(kind) {
    const sel = $(`[data-saved="${kind}"]`), items = await Store.list(kind), c = cur[kind];
    sel.innerHTML = (c && !c.id ? `<option value="">${esc(c.name)} (not saved)</option>` : "") + items.map((v) => `<option value="${esc(v.id)}" ${c && String(c.id) === String(v.id) ? "selected" : ""}>${esc(v.name)}</option>`).join("");
    if (!sel.options.length) sel.innerHTML = '<option value="">Nothing saved yet</option>';
    $(`[data-name="${kind}"]`).value = c ? c.name : "";
    return items;
  }
  async function save(kind) {
    const c = cur[kind]; c.name = $(`[data-name="${kind}"]`).value.trim() || c.name;
    if (kind === "report") c.definition = { spec: reportSpec() };
    if (kind === "workflow") c.definition = collectWorkflow();
    try {
      const v = await Store.save(kind, c); cur[kind] = { id: v.id, name: v.name, definition: v.definition };
      await refreshPick(kind); SQB.toast({ title: "Saved", body: v.name });
      msg(`[data-${{ dashboard: "db", report: "rb", workflow: "wf" }[kind]}-msg]`, "");
    } catch (err) { fail(`[data-${{ dashboard: "db", report: "rb", workflow: "wf" }[kind]}-msg]`)(err); }
  }
  async function remove(kind) {
    const c = cur[kind]; if (!c?.id) return SQB.toast({ title: "Nothing to delete", body: "This one is not saved." });
    try { await Store.remove(kind, c.id); SQB.toast({ title: "Deleted", body: c.name }); await load(kind, null); } catch (err) { SQB.toast({ title: "Not deleted", body: err.message }); }
  }
  async function load(kind, id) {
    const items = await Store.list(kind), v = items.find((x) => String(x.id) === String(id)) || (id === null ? items[0] : null);
    cur[kind] = v ? { id: v.id, name: v.name, definition: JSON.parse(JSON.stringify(v.definition)) } : fresh(kind);
    await refreshPick(kind);
    ({ dashboard: renderDashboard, report: loadReport, workflow: loadWorkflow })[kind]();
  }
  function fresh(kind) {
    if (kind === "dashboard") return { id: null, name: "Operations overview", definition: { widgets: JSON.parse(JSON.stringify(S.starter)) } };
    if (kind === "report") return { id: null, name: "Purchase orders by supplier", definition: { spec: { source: "purchase_orders", columns: ["po_id", "po_date", "supplier", "department", "item", "quantity", "amount"], filters: [], sort: [{ field: "amount", dir: "desc" }], subtotal_by: "supplier" } } };
    return { id: null, name: S.workflow.defaults.purchase_requisition.name, definition: JSON.parse(JSON.stringify(S.workflow.defaults.purchase_requisition)) };
  }
  function exportDef(kind) {
    const c = cur[kind]; if (kind === "report") c.definition = { spec: reportSpec() }; if (kind === "workflow") c.definition = collectWorkflow();
    SQB.download(`${c.name.replace(/[^\w -]/g, "").replace(/\s+/g, "-") || kind}.json`, JSON.stringify({ kind, name: c.name, definition: c.definition }, null, 2), "application/json");
  }
  async function importDef(kind, file) {
    try {
      const d = JSON.parse(await file.text());
      if (d.kind !== kind || !d.definition) throw new Error(`This file is not a ${kind} definition.`);
      cur[kind] = { id: null, name: String(d.name || "Imported").slice(0, 80), definition: d.definition };
      await refreshPick(kind); ({ dashboard: renderDashboard, report: loadReport, workflow: loadWorkflow })[kind]();
      SQB.toast({ title: "Imported", body: "Check it, then save." });
    } catch (err) { SQB.toast({ title: "Not imported", body: err.message }); }
  }

  /* ------------------------------------------------------------------ fields, filters */
  const fields = (src) => S.sources[src].fields;
  const ftype = (src, f) => (fields(src).find((x) => x.key === f) || {}).type;
  const opts = (list, sel) => list.map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(sel ?? "") ? "selected" : ""}>${esc(l)}</option>`).join("");
  function filterRow(host, src, f = {}) {
    const row = document.createElement("div"); row.className = "filter-row";
    const fl = fields(src), field = f.field || fl[0].key;
    row.innerHTML = `<select aria-label="Field" data-f="field">${opts(fl.map((x) => [x.key, x.label]), field)}</select>
      <select aria-label="Operator" data-f="op"></select><input aria-label="Value" data-f="value" type="text" value="${esc(Array.isArray(f.value) ? f.value.join(", ") : f.value ?? "")}">
      <button class="icon-btn" type="button" data-f="remove" aria-label="Remove filter">×</button>`;
    const sync = (keepOp) => {
      const t = ftype(src, $("[data-f=field]", row).value);
      $("[data-f=op]", row).innerHTML = opts(S.ops[t].map((o) => [o, OPL[o]]), keepOp);
      $("[data-f=value]", row).type = t === "date" ? "date" : t === "money" || t === "num" ? "number" : "text";
    };
    sync(f.op);
    $("[data-f=field]", row).addEventListener("change", () => sync());
    $("[data-f=remove]", row).addEventListener("click", () => row.remove());
    host.appendChild(row);
  }
  const readFilters = (host) => $$(".filter-row", host).map((r) => {
    const op = $("[data-f=op]", r).value, v = $("[data-f=value]", r).value;
    return { field: $("[data-f=field]", r).value, op, value: op === "in" ? v.split(",").map((x) => x.trim()).filter(Boolean) : v };
  }).filter((f) => f.value !== "" && !(Array.isArray(f.value) && !f.value.length));

  /* ------------------------------------------------------------------ widgets */
  const fmtOf = (col) => (col.type === "money" ? (v) => "$" + CH.fmtShort(v) : (v) => CH.fmtShort(v));
  function draw(el, w, r) {
    const ms = r.columns.filter((c) => /^m\d$/.test(c.key)), gs = r.columns.filter((c) => !/^m\d$/.test(c.key));
    const fmt = fmtOf(ms[0]);
    const note = r.truncated ? `<p class="small muted">Showing ${r.rows.length} of ${r.groups} groups.</p>` : "";
    if (w.type === "kpi" || !gs.length) {
      el.innerHTML = `<div class="kpi-big"><span class="kpi-big__value">${esc(r.totals.m0 == null ? "–" : (ms[0].type === "money" ? "USD " + CH.fmtShort(r.totals.m0) : num(r.totals.m0, r.totals.m0 % 1 ? 1 : 0)))}</span>
        <span class="small muted">${esc(ms[0].label)} · ${num(r.records)} records</span>${ms[1] ? `<span class="small">${esc(ms[1].label)}: ${esc(fmtOf(ms[1])(r.totals.m1 ?? 0))}</span>` : ""}</div>`;
      return;
    }
    if (w.type === "table") {
      el.innerHTML = D.table(r.columns.map((c) => ({ label: c.label, num: !!c.agg, render: (x) => (c.agg ? (x[c.key] == null ? "–" : c.type === "money" ? SQB.money(x[c.key]) : num(x[c.key], x[c.key] % 1 ? 1 : 0)) : esc(x[c.key])) })), r.rows, { caption: w.title }) + note;
      return;
    }
    if (w.type === "hbar") {
      CH.hbars(el, { label: w.title, items: r.rows.map((x) => ({ label: gs.map((g) => x[g.key]).join(" · "), value: x.m0 || 0 })), format: fmt });
      if (note) el.insertAdjacentHTML("beforeend", note);
      return;
    }
    const g0 = gs[0].key;
    if (w.type === "line" || gs.length === 1) {
      const rows = w.type === "line" ? [...r.rows].sort((a, b) => String(a[g0]).localeCompare(String(b[g0]))) : r.rows;
      const labels = rows.map((x) => String(x[g0]));
      const series = ms.map((m, i) => ({ name: m.label, values: rows.map((x) => x[m.key] || 0), color: PALETTE[i] }));
      if (w.type === "line" && gs.length === 1) CH.area(el, { label: w.title, labels, series, format: fmt });
      else CH.bars(el, { label: w.title, labels, series, format: fmt });
      return;
    }
    const g1 = gs[1].key, labels = [...new Set(r.rows.map((x) => String(x[g0])))], names = [...new Set(r.rows.map((x) => String(x[g1])))].slice(0, 6);
    const series = names.map((n, i) => ({ name: n, color: PALETTE[i], values: labels.map((l) => (r.rows.find((x) => String(x[g0]) === l && String(x[g1]) === n) || {}).m0 || 0) }));
    CH.bars(el, { label: w.title, labels, series, format: fmt });
    el.insertAdjacentHTML("beforeend", `<p class="legend">${series.map((s) => `<span><i data-c="${s.color}"></i>${esc(s.name)}</span>`).join("")}</p>`);
    $$("i[data-c]", el).forEach((i) => (i.style.background = i.dataset.c));
  }
  async function renderWidget(card, w) {
    const body = $(".widget__body", card);
    try { draw(body, w, await call("/query", { spec: w.spec })); } catch (err) { body.innerHTML = SQB.errorBox(err); }
  }
  function renderDashboard() {
    const host = $("[data-dash]"), ws = cur.dashboard.definition.widgets;
    $("[data-summary]").hidden = true;
    if (!ws.length) { host.innerHTML = `<div class="empty">${canEdit ? "No widgets yet. Use Add widget." : "This dashboard has no widgets."}</div>`; return; }
    host.innerHTML = ws.map((w, i) => `<article class="card widget widget--${w.width === 2 ? "wide" : "narrow"} widget--${w.type}" data-w="${i}"><div class="card__head"><h2>${esc(w.title)}</h2>
      ${canEdit ? `<span class="widget__tools"><button class="icon-btn" type="button" data-wedit="${i}" aria-label="Edit ${esc(w.title)}">✎</button><button class="icon-btn" type="button" data-wmove="${i}:-1" aria-label="Move ${esc(w.title)} earlier" ${i === 0 ? "disabled" : ""}>‹</button>
      <button class="icon-btn" type="button" data-wmove="${i}:1" aria-label="Move ${esc(w.title)} later" ${i === ws.length - 1 ? "disabled" : ""}>›</button><button class="icon-btn" type="button" data-wdel="${i}" aria-label="Remove ${esc(w.title)}">×</button></span>` : ""}</div>
      <div class="widget__body"><p class="loading">Loading…</p></div><p class="small muted widget__src">${esc(S.sources[w.spec.source]?.label || "")}</p></article>`).join("");
    $$("[data-w]", host).forEach((card) => renderWidget(card, ws[Number(card.dataset.w)]));
  }

  /* widget editor */
  const dlg = $("[data-wdlg]"), wf = $("[data-wform]");
  let editing = -1;
  function fillMeasure(aggSel, fieldSel, src, agg, field, optional) {
    aggSel.innerHTML = (optional ? '<option value="">None</option>' : "") + opts(Object.entries(AGG), agg);
    const a = aggSel.value, fl = fields(src);
    const list = !a ? [] : a === "count" ? [["*", "All records"]] : a === "count_distinct" ? fl.filter((f) => f.type === "text").map((f) => [f.key, f.label]) : fl.filter((f) => f.type === "money" || f.type === "num").map((f) => [f.key, f.label]);
    fieldSel.innerHTML = opts(list, field); fieldSel.disabled = !a;
  }
  function fillWidgetForm(w) {
    const src = w.spec.source, m = w.spec.measures || [{ field: "*", agg: "count" }];
    wf.title.value = w.title; wf.type.value = w.type; wf.width.value = String(w.width || 1);
    $("#wf-src").innerHTML = opts(Object.entries(S.sources).map(([k, v]) => [k, v.label]), src);
    fillMeasure(wf.agg, wf.mfield, src, m[0].agg, m[0].field, false);
    fillMeasure(wf.agg2, wf.mfield2, src, m[1]?.agg || "", m[1]?.field, true);
    const groupable = [["", "Nothing"], ...fields(src).filter((f) => f.type === "text" || f.type === "date").map((f) => [f.key, f.label])];
    wf.g1.innerHTML = opts(groupable, (w.spec.group_by || [])[0] || ""); wf.g2.innerHTML = opts(groupable, (w.spec.group_by || [])[1] || "");
    wf.grain.value = w.spec.grain || "month";
    wf.sort.value = w.spec.sort?.by === "label" ? "label" : w.spec.sort?.dir === "asc" ? "value-asc" : "value";
    wf.limit.value = w.spec.limit || 12;
    const fh = $("[data-w-filters]"); fh.innerHTML = ""; (w.spec.filters || []).forEach((f) => filterRow(fh, src, f));
  }
  function widgetFromForm() {
    const src = $("#wf-src").value, measures = [{ field: wf.mfield.value, agg: wf.agg.value }];
    if (wf.agg2.value) measures.push({ field: wf.mfield2.value, agg: wf.agg2.value });
    const group_by = [wf.g1.value, wf.g2.value].filter(Boolean);
    const sort = wf.sort.value === "label" ? { by: "label", dir: "asc" } : { by: "value", dir: wf.sort.value === "value-asc" ? "asc" : "desc" };
    return { id: editing >= 0 ? cur.dashboard.definition.widgets[editing].id : "w" + Date.now().toString(36), title: wf.title.value.trim() || "Untitled", type: wf.type.value, width: Number(wf.width.value),
             spec: { source: src, measures, group_by, grain: wf.grain.value, filters: readFilters($("[data-w-filters]")), sort, limit: Number(wf.limit.value) || 12 } };
  }
  async function preview() {
    const w = widgetFromForm();
    try { msg("[data-wmsg]", ""); draw($("[data-wprev]"), w, await call("/query", { spec: w.spec })); return true; } catch (err) { msg("[data-wmsg]", SQB.errorBox(err)); return false; }
  }
  function openEditor(i) {
    editing = i;
    fillWidgetForm(i >= 0 ? cur.dashboard.definition.widgets[i] : { title: "New widget", type: "hbar", width: 1, spec: { source: "sales_orders", measures: [{ field: "amount", agg: "sum" }], group_by: ["product_line"] } });
    $("#wdlg-t").textContent = i >= 0 ? "Edit widget" : "Add widget"; msg("[data-wmsg]", "");
    dlg.showModal(); preview();
  }
  wf.addEventListener("change", (e) => {
    const src = $("#wf-src").value;
    if (e.target.id === "wf-src") { fillWidgetForm({ ...widgetFromForm(), spec: { source: src, measures: [{ field: "*", agg: "count" }], group_by: [] } }); }
    else if (e.target.name === "agg") fillMeasure(wf.agg, wf.mfield, src, wf.agg.value, null, false);
    else if (e.target.name === "agg2") fillMeasure(wf.agg2, wf.mfield2, src, wf.agg2.value, null, true);
  });
  wf.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!(await preview())) return;
    const w = widgetFromForm(), ws = cur.dashboard.definition.widgets;
    if (editing >= 0) ws[editing] = w; else ws.push(w);
    dlg.close(); renderDashboard(); SQB.toast({ title: editing >= 0 ? "Widget updated" : "Widget added", body: "Save the dashboard to keep it." });
  });
  $("[data-wpreview]").addEventListener("click", preview);
  $("[data-wdlg-close]").addEventListener("click", () => dlg.close());
  $("[data-add-filter=w]").addEventListener("click", () => filterRow($("[data-w-filters]"), $("#wf-src").value));

  /* ------------------------------------------------------------------ report builder */
  const rf = $("[data-rb-form]");
  let rpage = 1;
  function loadReport() {
    const sp = cur.report.definition.spec;
    $("#rb-src").innerHTML = opts(Object.entries(S.sources).map(([k, v]) => [k, v.label]), sp.source);
    reportSource(sp);
    preview2(1);
  }
  function reportSource(sp) {
    const src = $("#rb-src").value, fl = fields(src);
    $("[data-src-desc]").textContent = S.sources[src].description;
    $("[data-rb-cols]").innerHTML = fl.map((f) => `<label class="choice"><input type="checkbox" value="${esc(f.key)}" ${sp?.columns?.includes(f.key) ? "checked" : ""}><span>${esc(f.label)}</span></label>`).join("");
    rf.sort.innerHTML = opts(fl.map((f) => [f.key, f.label]), sp?.sort?.[0]?.field); rf.dir.value = sp?.sort?.[0]?.dir || "desc";
    const fh = $("[data-rb-filters]"); fh.innerHTML = ""; (sp?.filters || []).forEach((f) => filterRow(fh, src, f));
    subOptions(sp?.subtotal_by);
  }
  function subOptions(sel) {
    const src = $("#rb-src").value, cols = $$("[data-rb-cols] input:checked").map((i) => i.value);
    rf.subtotal_by.innerHTML = '<option value="">No subtotals</option>' + opts(fields(src).filter((f) => cols.includes(f.key) && f.type !== "money" && f.type !== "num").map((f) => [f.key, f.label]), sel ?? rf.subtotal_by.value);
  }
  function reportSpec() {
    return { source: $("#rb-src").value, columns: $$("[data-rb-cols] input:checked").map((i) => i.value), filters: readFilters($("[data-rb-filters]")),
             sort: [{ field: rf.sort.value, dir: rf.dir.value }], subtotal_by: rf.subtotal_by.value || null };
  }
  async function preview2(page = 1) {
    rpage = page;
    try {
      const r = await call("/report", { spec: reportSpec(), page, size: 15 });
      msg("[data-rb-msg]", ""); $("[data-rb-title]").textContent = `${$("[data-name=report]").value || "Preview"} · ${num(r.total)} rows`;
      $("[data-rb-table]").innerHTML = D.table(r.columns.map((c) => ({ label: c.label, num: c.type === "money" || c.type === "num", render: (x) => (c.type === "money" ? SQB.money(x[c.key], 2) : c.type === "num" ? num(x[c.key]) : c.type === "date" ? SQB.date(x[c.key]) : esc(x[c.key])) })), r.rows, { caption: "Report preview" });
      const pg = $("[data-rb-pager]"); pg.innerHTML = ""; pg.appendChild(D.pager(r.total, r.page, r.size, preview2));
      $("[data-rb-subcard]").hidden = !r.subtotals.length;
      if (r.subtotals.length) {
        const lab = Object.fromEntries(r.columns.map((c) => [c.key, c.label]));
        $("[data-rb-sub]").innerHTML = D.table([{ key: "group", label: lab[r.subtotal_by] }, { label: "Rows", num: true, render: (s) => num(s.records) },
          ...r.numeric.map((k) => ({ label: lab[k], num: true, render: (s) => (r.columns.find((c) => c.key === k).type === "money" ? SQB.money(s[k], 2) : num(s[k])) }))],
          [...r.subtotals, { group: "Total", records: r.total, ...r.grand }], { caption: "Subtotals" });
      }
    } catch (err) { fail("[data-rb-msg]")(err); }
  }
  async function exportReport(fmt) {
    const res = await fetch(`${API}/report.${fmt}`, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", ...headers() },
      body: JSON.stringify({ spec: reportSpec(), title: $("[data-name=report]").value || "Report" }) });
    if (!res.ok) { const e = await res.json().catch(() => ({})); return msg("[data-rb-msg]", SQB.errorBox({ message: e.detail || "Export failed", errors: e.errors })); }
    const name = (res.headers.get("content-disposition") || "").match(/filename="([^"]+)"/)?.[1] || `report.${fmt}`;
    SQB.download(name, await res.blob());
  }
  rf.addEventListener("submit", (e) => { e.preventDefault(); preview2(1); });
  $("#rb-src").addEventListener("change", () => reportSource({ columns: fields($("#rb-src").value).slice(0, 5).map((f) => f.key) }));
  $("[data-rb-cols]").addEventListener("change", () => subOptions());
  $("[data-add-filter=rb]").addEventListener("click", () => filterRow($("[data-rb-filters]"), $("#rb-src").value));
  $("[data-rb-xlsx]").addEventListener("click", () => exportReport("xlsx"));
  $("[data-rb-csv]").addEventListener("click", () => exportReport("csv"));

  /* ------------------------------------------------------------------ workflow builder */
  const W = () => S.workflow;
  function condRow(host, doc, c = {}) {
    const fl = Object.entries(W().documents[doc].fields), row = document.createElement("div"); row.className = "filter-row";
    const field = c.field || fl[0][0];
    row.innerHTML = `<select aria-label="Field" data-c="field">${opts(fl.map(([k, f]) => [k, f.label]), field)}</select><select aria-label="Operator" data-c="op"></select>
      <span data-c="vwrap"></span><button class="icon-btn" type="button" data-c="remove" aria-label="Remove condition">×</button>`;
    const sync = (keep) => {
      const f = W().documents[doc].fields[$("[data-c=field]", row).value];
      $("[data-c=op]", row).innerHTML = opts(W().ops[f.kind].map((o) => [o, OPL[o]]), keep?.op);
      const v = keep?.value;
      $("[data-c=vwrap]", row).innerHTML = f.kind === "bool" ? `<select aria-label="Value" data-c="value">${opts([["true", "yes"], ["false", "no"]], String(v ?? true))}</select>`
        : f.options ? `<select aria-label="Value" data-c="value">${opts(f.options.map((o) => [o, o]), Array.isArray(v) ? v[0] : v)}</select>`
        : `<input aria-label="Value" data-c="value" type="${f.kind === "num" ? "number" : "text"}" value="${esc(Array.isArray(v) ? v.join(", ") : v ?? "")}">`;
    };
    sync(c);
    $("[data-c=field]", row).addEventListener("change", () => sync());
    $("[data-c=remove]", row).addEventListener("click", () => row.remove());
    host.appendChild(row);
  }
  function stepItem(doc, s) {
    const roles = W().documents[doc].roles, li = document.createElement("li"); li.className = "wf-step card";
    li.innerHTML = `<div class="form-row"><div class="field"><label>Step name</label><input data-s="name" type="text" maxlength="60" value="${esc(s.name || "")}"></div>
        <div class="field"><label>Approver</label><select data-s="role">${opts(roles.map((r) => [r, r]), s.role)}</select></div>
        <div class="field"><label>Respond within (business h)</label><input data-s="sla" type="number" min="1" max="120" value="${esc(s.sla_hours ?? 8)}"></div>
        <div class="field"><label>Escalate to</label><select data-s="esc">${opts([["", "Nobody"], ...roles.map((r) => [r, r])], s.escalate_to || "")}</select></div></div>
      <div class="field"><span class="label-like">Applies when <select data-s="match" aria-label="Condition matching">${opts([["all", "all"], ["any", "any"]], s.match || "all")}</select> of these hold (no condition = always)</span><div data-s="conds"></div>
        <button class="btn btn--ghost btn--small" type="button" data-s="addc">Add condition</button></div>
      <div class="btn-row wf-step__tools"><button class="btn btn--ghost btn--small" type="button" data-s="up">Move up</button><button class="btn btn--ghost btn--small" type="button" data-s="down">Move down</button><button class="btn btn--ghost btn--small" type="button" data-s="del">Remove step</button></div>`;
    $$("label", li).forEach((l, i) => { const ctl = l.nextElementSibling; if (ctl && !ctl.id) { ctl.id = `wf-${Math.random().toString(36).slice(2, 8)}-${i}`; l.htmlFor = ctl.id; } });
    (s.when || []).forEach((c) => condRow($("[data-s=conds]", li), doc, c));
    $("[data-s=addc]", li).addEventListener("click", () => condRow($("[data-s=conds]", li), doc));
    $("[data-s=del]", li).addEventListener("click", () => li.remove());
    $("[data-s=up]", li).addEventListener("click", () => li.previousElementSibling && li.parentElement.insertBefore(li, li.previousElementSibling));
    $("[data-s=down]", li).addEventListener("click", () => li.nextElementSibling && li.parentElement.insertBefore(li.nextElementSibling, li));
    return li;
  }
  function collectWorkflow() {
    const doc = $("[data-wf-doc]").value;
    return { name: $("#wf-name").value.trim(), document: doc, steps: $$(".wf-step").map((li) => ({
      name: $("[data-s=name]", li).value.trim(), role: $("[data-s=role]", li).value, sla_hours: Number($("[data-s=sla]", li).value), escalate_to: $("[data-s=esc]", li).value || null,
      match: $("[data-s=match]", li).value,
      when: $$("[data-s=conds] .filter-row", li).map((r) => ({ field: $("[data-c=field]", r).value, op: $("[data-c=op]", r).value, value: $("[data-c=value]", r).value })) })) };
  }
  function loadWorkflow() {
    const d = cur.workflow.definition;
    $("[data-wf-doc]").innerHTML = opts(Object.entries(W().documents).map(([k, v]) => [k, v.label]), d.document);
    $("#wf-name").value = d.name || cur.workflow.name;
    const host = $("[data-wf-steps]"); host.innerHTML = "";
    d.steps.forEach((s) => host.appendChild(stepItem(d.document, s)));
    testFields(d.document);
    simulate();
  }
  function testFields(doc) {
    $("[data-wf-test-fields]").innerHTML = Object.entries(W().documents[doc].fields).map(([k, f]) => `<div class="field"><label for="wt-${k}">${esc(f.label)}</label>${f.kind === "bool"
      ? `<select id="wt-${k}" name="${k}"><option value="false">no</option><option value="true">yes</option></select>`
      : f.options ? `<select id="wt-${k}" name="${k}">${f.options.map((o) => `<option>${esc(o)}</option>`).join("")}</select>` : `<input id="wt-${k}" name="${k}" type="${f.kind === "num" ? "number" : "text"}" value="${f.kind === "num" ? 5000 : ""}">`}</div>`).join("");
  }
  async function simulate(record) {
    try {
      const r = await call("/workflow/simulate", { definition: collectWorkflow(), record });
      msg("[data-wf-msg]", r.warnings.length ? `<div class="alert alert--warn"><ul>${r.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>` : '<div class="alert alert--ok">Every sample record gets at least one approver, and every step is used.</div>');
      $("[data-wf-tiles]").innerHTML = [["Sample records", num(r.records), W().documents[r.definition.document].label.toLowerCase() + "s from the demo data"], ["Approvals per record", r.avg_steps.toFixed(2), `${r.load.map((l) => `${l.role} ${l.approvals}`).join(", ")}`],
        ["Response time on the route", `${r.avg_hours} h`, `average; longest ${r.max_hours} h`], ["Pass without approval", num(r.uncovered), r.uncovered ? "add an unconditional step" : "none"]]
        .map(([l, v, s], i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(l)}</span><span class="tile__value">${esc(v)}</span><span class="tile__sub">${esc(s)}</span></div>`).join("");
      const short = (t) => t.replace(/Department head/g, "Dept head").replace(/Finance manager/g, "Finance mgr").replace(/Chief financial officer/g, "CFO").replace(/Department manager/g, "Dept manager");
      CH.hbars($("[data-wf-paths]"), { label: "Records per approval path", items: r.paths.map((p) => ({ label: short(p.path), value: p.count, color: p.path === "No approval" ? CH.C.bad : undefined })), format: (v) => String(v) });
      $("[data-wf-stepstats]").innerHTML = D.table([{ key: "name", label: "Step" }, { key: "role", label: "Approver" }, { label: "Applies when", render: (s) => `<span class="small">${esc(s.condition)}</span>` },
        { label: "Within", num: true, render: (s) => `${s.sla_hours} h` }, { label: "Escalates to", render: (s) => esc(s.escalate_to || "–") }, { label: "Share of records", num: true, render: (s) => `${s.share}%` }], r.steps, { caption: "Step statistics" });
      if (r.test) $("[data-wf-test-out]").innerHTML = r.test.route.length ? `<p class="flow-chips">${r.test.route.map((x) => `<span class="chip chip--info">${esc(x.role)} · ${x.sla_hours} h</span>`).join(" → ")}</p>` : '<div class="alert alert--warn">No step applies: this record would pass without approval.</div>';
      return true;
    } catch (err) { fail("[data-wf-msg]")(err); return false; }
  }
  $("[data-wf-form]").addEventListener("submit", (e) => { e.preventDefault(); simulate(); });
  $("[data-wf-add]").addEventListener("click", () => { const doc = $("[data-wf-doc]").value, roles = W().documents[doc].roles; $("[data-wf-steps]").appendChild(stepItem(doc, { name: `Step ${$$(".wf-step").length + 1}`, role: roles[0], sla_hours: 8, when: [] })); });
  $("[data-wf-doc]").addEventListener("change", (e) => { const d = JSON.parse(JSON.stringify(W().defaults[e.target.value])); cur.workflow.definition = d; cur.workflow.name = d.name; $("[data-name=workflow]").value = d.name; loadWorkflow(); });
  $("[data-wf-test]").addEventListener("submit", (e) => {
    e.preventDefault();
    const f = W().documents[$("[data-wf-doc]").value].fields, rec = {};
    new FormData(e.target).forEach((v, k) => (rec[k] = f[k].kind === "num" ? Number(v) : f[k].kind === "bool" ? v === "true" : v));
    simulate(rec);
  });

  /* ------------------------------------------------------------------ shared buttons */
  root.addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.save) save(b.dataset.save);
    else if (b.dataset.new) { cur[b.dataset.new] = b.dataset.new === "dashboard" ? { id: null, name: "New dashboard", definition: { widgets: [] } } : fresh(b.dataset.new); if (b.dataset.new !== "dashboard") cur[b.dataset.new].id = null; refreshPick(b.dataset.new); ({ dashboard: renderDashboard, report: loadReport, workflow: loadWorkflow })[b.dataset.new](); }
    else if (b.dataset.delete) remove(b.dataset.delete);
    else if (b.dataset.exportDef) exportDef(b.dataset.exportDef);
    else if (b.dataset.addWidget !== undefined) openEditor(-1);
    else if (b.dataset.wedit) openEditor(Number(b.dataset.wedit));
    else if (b.dataset.wdel) { cur.dashboard.definition.widgets.splice(Number(b.dataset.wdel), 1); renderDashboard(); }
    else if (b.dataset.wmove) { const [i, d] = b.dataset.wmove.split(":").map(Number), ws = cur.dashboard.definition.widgets; [ws[i], ws[i + d]] = [ws[i + d], ws[i]]; renderDashboard(); }
    else if (b.dataset.summarise !== undefined) summarise();
  });
  $$("[data-saved]").forEach((s) => s.addEventListener("change", () => s.value && load(s.dataset.saved, s.value)));
  $$("[data-name]").forEach((i) => i.addEventListener("input", () => { if (cur[i.dataset.name]) cur[i.dataset.name].name = i.value; }));
  $$("[data-import-def]").forEach((i) => i.addEventListener("change", () => { if (i.files[0]) importDef(i.dataset.importDef, i.files[0]); i.value = ""; }));
  async function summarise() {
    const ws = cur.dashboard.definition.widgets; if (!ws.length) return;
    try {
      const n = await call("/narrative", { title: cur.dashboard.name.slice(0, 80) || "Dashboard summary", widgets: ws.map((w) => ({ title: w.title, type: w.type, spec: w.spec })) });
      $("[data-summary]").hidden = false; $("[data-summary-method]").textContent = n.method === "ai" ? "AI-written, numbers checked" : "Rules-based";
      $("[data-summary-body]").innerHTML = `<p><strong>${esc(n.headline)}</strong></p>${n.paragraph ? `<p>${esc(n.paragraph)}</p>` : `<ul class="checklist">${n.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>`}<p class="small muted">${esc(n.note || "Written by rules from the widget figures; nothing is sent to an AI model.")}</p>`;
    } catch (err) { msg("[data-db-msg]", SQB.errorBox(err)); }
  }
  if (!canEdit) $$("[data-save],[data-new],[data-delete],[data-add-widget],[data-import-def],[data-wf-add]").forEach((x) => (x.closest("label") || x).setAttribute("hidden", ""));
  $("[data-reset]")?.addEventListener("click", async () => { session.clear(); await Promise.all(["dashboard", "report", "workflow"].map((k) => load(k, null))); SQB.toast({ title: "Demo reset" }); });

  (async () => {
    try {
      S = await call("/schema");
      if (!server && !(await Store.list("dashboard")).length) await Store.save("dashboard", fresh("dashboard"));
      await Promise.all(["dashboard", "report", "workflow"].map((k) => load(k, null)));
    } catch (err) { $("[data-dash]").innerHTML = SQB.errorBox(err); }
    window.SQBApp?.start();
  })();
})();
