/* HRIS modules: one generic renderer for every dataset view + the employee profile dialog. Server: /api/v1/demos/hris/* */
(() => {
  "use strict";
  const { $, $$, api, esc, num, money, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-dataset]")) return;
  const API = "/api/v1/demos/hris";
  const state = {};
  const isDate = (k) => /date|_at$/.test(k);
  const cell = (c, r) => {
    const v = r[c.key];
    if (c.key === "employee_id") return `<button class="rowlink" type="button" data-emp="${esc(v)}">${esc(v)}</button>`;
    if (c.key === "status" || c.key === "calibration_status") return D.chip(v);
    if (v == null || v === "") return "–";
    if (c.num) return typeof v === "number" ? (Number.isInteger(v) ? num(v) : /pay|gross|net|amount|base|allow|deduct|cost|principal|outstanding|install|balance/i.test(c.key) ? num(v, 2) : num(v, 1)) : esc(v);
    return isDate(c.key) ? date(v) : esc(v);
  };

  async function load(name) {
    const root = $(`[data-dataset="${name}"]`);
    const st = (state[name] ||= { page: 1, q: "", department: "", status: "", period: "" });
    const p = new URLSearchParams(Object.entries({ page: st.page, size: 15, q: st.q, department: st.department, status: st.status, period: st.period }).filter(([, v]) => v));
    try {
      const d = await api(`${API}/${name}?${p}`);
      const f = $("[data-ds-filters]", root);
      if (!f.dataset.ready) {
        const depts = [...new Set((await api("/api/v1/demos/workforce/filters")).departments)];
        f.innerHTML = (d.periods ? `<div class="field"><label for="${name}-per">Period</label><select id="${name}-per" data-k="period">${d.periods.map((x) => `<option>${x}</option>`).join("")}</select></div>` : "") +
          (name === "providers" ? "" : `<div class="field"><label for="${name}-dep">Department</label><select id="${name}-dep" data-k="department"><option value="">All departments</option>${depts.map((x) => `<option>${esc(x)}</option>`).join("")}</select></div>`) +
          (d.statuses.length ? `<div class="field"><label for="${name}-st">Status</label><select id="${name}-st" data-k="status"><option value="">All statuses</option>${d.statuses.map((x) => `<option>${esc(x)}</option>`).join("")}</select></div>` : "") +
          `<div class="field"><label for="${name}-q">Search</label><input id="${name}-q" type="search" placeholder="${name === "providers" ? "Name, ID, city, type…" : "Name, ID, title…"}" data-k="q"></div>`;
        f.dataset.ready = "1";
        let t;
        $$("[data-k]", f).forEach((el) => el.addEventListener(el.tagName === "INPUT" ? "input" : "change", () => {
          clearTimeout(t); t = setTimeout(() => { st[el.dataset.k] = el.value; st.page = 1; load(name); }, el.tagName === "INPUT" ? 250 : 0);
        }));
      }
      $("[data-ds-tiles]", root).innerHTML = d.tiles.map((x, i) => `<div class="tile ${x.tone === "lime" || i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(x.label)}</span><span class="tile__value">${esc(x.value)}</span><span class="tile__sub">${x.tone === "warn" ? '<span class="delta delta--warn">review</span> ' : ""}${esc(x.sub)}</span></div>`).join("");
      d.charts.slice(0, 2).forEach((c, i) => {
        $(`[data-ds-c${i}]`, root).textContent = c.title;
        const el = $(`[data-ds-chart${i}]`, root);
        const usd = /USD/.test(c.title), fmt = usd ? (v) => "$" + CH.fmtShort(v) : (v) => (Number.isInteger(v) ? num(v) : num(v, 1));
        if (c.type === "bars") CH.bars(el, { label: c.title, labels: c.labels, series: c.series.map((s) => ({ ...s, color: CH.C.lime })), format: fmt, height: 240 });
        else CH.hbars(el, { label: c.title, items: c.items.map((x) => ({ ...x, color: /exception|reject|needs|no show|absent|pending|waiting/i.test(x.label) ? CH.C.warn : CH.C.forest })), format: fmt });
      });
      const tbl = $("[data-ds-table]", root);
      tbl.innerHTML = D.table(d.columns.map((c) => ({ label: c.label, num: c.num, render: (r) => cell(c, r) })), d.items, { caption: name });
      tbl.append(D.pager(d.total, d.page, d.size, (pg) => { st.page = pg; load(name); }));
    } catch (err) { $("[data-ds-tiles]", root).innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; }
  }

  /* ---------- employee profile */
  const dlg = $("[data-profile]");
  $("[data-pf-close]").addEventListener("click", () => dlg.close());
  const mini = (title, cols, rows) => `<div><h3 class="h3-size">${title}</h3>${D.table(cols, rows, { empty: "No records." })}</div>`;
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-emp]"); if (!b) return;
    const body = $("[data-pf-body]"); body.innerHTML = '<p class="loading">Loading…</p>'; dlg.showModal();
    try {
      const d = await api(`${API}/employee/${encodeURIComponent(b.dataset.emp)}`), p = d.profile;
      $("#pf-title").textContent = p.full_name;
      body.innerHTML = `<div class="pf-head"><span class="avatar avatar--lg" aria-hidden="true">${esc(p.full_name.split(" ").map((x) => x[0]).slice(0, 2).join(""))}</span>
          <div><strong>${esc(p.job_title)}</strong><span>${esc(p.department)} · ${esc(p.group_name)} · ${esc(p.location)} (${esc(p.region)})</span><span>${esc(p.employee_id)} · grade ${esc(p.grade)} · ${esc(p.employment_type)} · joined ${date(p.join_date)}</span></div>${D.chip(d.status)}</div>
        <div class="pf-grid">
          ${mini("Leave history (5 years)", [{ key: "year", label: "Year" }, { key: "entitlement", label: "Entitled", num: true }, { key: "carried_in", label: "Carried in", num: true }, { key: "used", label: "Used", num: true }, { key: "expired", label: "Expired", num: true }, { key: "closing", label: "Closing", num: true, render: (r) => r.closing < 0 ? D.chip(r.closing + " (E1)") : r.closing }], d.leave_history)}
          ${mini("Attendance, last 6 months", [{ key: "period", label: "Month" }, { key: "present_days", label: "Present", num: true }, { key: "leave_days", label: "Leave", num: true }, { key: "late_count", label: "Late", num: true }, { key: "overtime_hours", label: "OT h", num: true }], d.attendance)}
          ${mini("Payroll, last 3 periods", [{ key: "period", label: "Period" }, { label: "Gross", num: true, render: (r) => money(r.gross_pay, 2) }, { label: "Net", num: true, render: (r) => money(r.net_pay, 2) }, { label: "Status", render: (r) => D.chip(r.status) }], d.payroll)}
          ${mini("Training", [{ key: "title", label: "Course" }, { key: "training_type", label: "Format" }, { label: "Date", render: (r) => date(r.start_date) }, { label: "Status", render: (r) => D.chip(r.status) }], d.training)}
          ${mini("Claims & loans", [{ label: "Item", render: (r) => esc(r.category || r.loan_type) }, { label: "Date", render: (r) => date(r.claim_date || r.start_date) }, { label: "Amount", num: true, render: (r) => money(r.amount ?? r.principal, 2) }, { label: "Status", render: (r) => D.chip(r.status) }], [...d.claims, ...d.loans])}
          ${mini("Performance & career", [{ label: "Record", render: (r) => esc(r.cycle ? "Review " + r.cycle : r.event_type) }, { label: "Detail", render: (r) => esc(r.cycle ? `manager ${r.manager_rating}/5 · self ${r.self_rating}/5` : date(r.effective_date)) }], [...d.performance, ...d.career])}
        </div>`;
    } catch (err) { body.innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; }
  });

  $("[data-reset]").addEventListener("click", () => {
    Object.keys(state).forEach((k) => delete state[k]);
    $$("[data-ds-filters]").forEach((f) => { f.innerHTML = ""; delete f.dataset.ready; });
    const v = location.hash.slice(1); if (datasets.has(v)) load(v);
  });
  const datasets = new Set($$("[data-dataset]").map((x) => x.dataset.dataset));
  SQBApp.onView((v) => {
    $("[data-wf-toolbar]").hidden = !(v === "overview" || v === "people");
    if (datasets.has(v)) load(v);
  });
})();
