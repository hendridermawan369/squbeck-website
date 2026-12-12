/* TimeOps demo: rules and corrections live in sessionStorage and are posted with every recalculation (/api/v1/demos/timeops). */
(() => {
  "use strict";
  const { $, $$, api, esc, num, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-to-tiles]")) return;
  const API = "/api/v1/demos/timeops", store = D.session("sqb-timeops");
  let meta = null, last = null;
  const rules = () => store.get().rules || meta.rules;
  const corrections = () => store.get().corrections || [];
  const body = () => JSON.stringify({ rules: rules(), corrections: corrections() });
  const hm = (iso) => (iso ? iso.slice(11, 16) : "–");
  const page = { ex: 1, em: 1 };

  async function recalc() {
    last = await api(`${API}/run`, { method: "POST", body: body() });
    $("[data-to-tiles]").innerHTML = last.tiles.map((x, i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(x.label)}</span><span class="tile__value">${esc(x.value)}</span><span class="tile__sub">${x.tone === "warn" ? '<span class="delta delta--warn">review</span> ' : ""}${esc(x.sub)}</span></div>`).join("");
    CH.hbars($("[data-to-chart0]"), { label: "Exceptions by type", items: last.charts[0].items.map((x) => ({ ...x, color: CH.C.warn })) });
    CH.hbars($("[data-to-chart1]"), { label: "Paid overtime hours by site", items: last.charts[1].items.map((x) => ({ ...x, color: CH.C.forest })), format: (v) => num(v, 1) + " h" });
    $('[data-count="exceptions"]').textContent = last.exceptions.length || "";
    const n = corrections().length;
    $("[data-to-corr-note]").textContent = n ? `${n} correction(s) from this session are applied.` : "No corrections applied yet.";
    const types = [...new Set(last.exceptions.map((e) => e.type))].sort();
    const sel = $("[data-ex-type]"), cur = sel.value;
    sel.innerHTML = '<option value="">All types</option>' + types.map((t) => `<option ${t === cur ? "selected" : ""}>${esc(t)}</option>`).join("");
    const sites = [...new Set(last.employees.map((e) => e.site))].sort(), ss = $("[data-em-site]"), cs = ss.value;
    ss.innerHTML = '<option value="">All sites</option>' + sites.map((t) => `<option ${t === cs ? "selected" : ""}>${esc(t)}</option>`).join("");
    exceptions(); employees(); corrList();
    const v = location.hash.slice(1); if (v === "timecard") timecard(); if (v === "export") exportState();
  }

  function action(e) {
    const a = { "Missing punch": ["Enter time", "punch"], "Late arrival": ["Excuse", "excuse_late"], "Overtime without approval": ["Approve", "approve_ot"],
      "Absent without record": ["Mark as leave", "mark_leave"], "Early leave": ["Timecard", "open"], "Unmapped device user": ["Raw punches", "raw"] }[e.type];
    return a ? `<button class="btn btn--secondary btn--small" type="button" data-act="${a[1]}" data-emp="${esc(e.employee_id || "")}" data-day="${esc(e.work_date || "")}">${a[0]}</button>` : "";
  }
  function exceptions() {
    const t = $("[data-ex-type]").value, q = $("[data-ex-q]").value.toLowerCase();
    const rows = last.exceptions.filter((e) => (!t || e.type === t) && (!q || `${e.employee_id} ${e.full_name}`.toLowerCase().includes(q)));
    const el = $("[data-ex-table]");
    el.innerHTML = D.table([{ label: "Type", render: (e) => D.chip(e.type) }, { label: "Employee", render: (e) => (e.employee_id ? `<button class="rowlink" type="button" data-tc="${esc(e.employee_id)}">${esc(e.employee_id)}</button> ${esc(e.full_name)}` : esc(e.full_name)) },
      { label: "Date", render: (e) => (e.work_date ? date(e.work_date) : "–") }, { key: "shift", label: "Shift" }, { label: "In", render: (e) => hm(e.clock_in) }, { label: "Out", render: (e) => hm(e.clock_out) },
      { key: "detail", label: "Detail" }, { label: "", render: action }], rows.slice((page.ex - 1) * 15, page.ex * 15), { empty: "No exceptions with these filters.", caption: "Exceptions" });
    el.append(D.pager(rows.length, page.ex, 15, (p) => { page.ex = p; exceptions(); }));
  }
  function employees() {
    const s = $("[data-em-site]").value, q = $("[data-em-q]").value.toLowerCase();
    const rows = last.employees.filter((e) => (!s || e.site === s) && (!q || `${e.employee_id} ${e.full_name}`.toLowerCase().includes(q)));
    const el = $("[data-em-table]");
    el.innerHTML = D.table([{ label: "ID", render: (e) => `<button class="rowlink" type="button" data-tc="${esc(e.employee_id)}">${esc(e.employee_id)}</button>` }, { key: "full_name", label: "Name" },
      { key: "site", label: "Site" }, { key: "roster_group", label: "Roster" }, { label: "Scheduled", num: true, render: (e) => e.scheduled_days }, { label: "Present", num: true, render: (e) => e.present_days },
      { label: "Leave", num: true, render: (e) => e.leave_days }, { label: "Absent", num: true, render: (e) => e.absent_days }, { label: "Late", num: true, render: (e) => e.late_count },
      { label: "Missing", num: true, render: (e) => e.missing_punches }, { label: "OT h", num: true, render: (e) => num(e.ot_hours, 1) }, { label: "Rest-day h", num: true, render: (e) => num(e.rest_day_hours, 1) },
      { label: "Held back h", num: true, render: (e) => (e.ot_unapproved_hours ? D.chip(num(e.ot_unapproved_hours, 1)) : "0") }], rows.slice((page.em - 1) * 15, page.em * 15), { caption: "Employee totals" });
    el.append(D.pager(rows.length, page.em, 15, (p) => { page.em = p; employees(); }));
  }
  function corrList() {
    const c = corrections(), label = { set_in: "Clock-in set to", set_out: "Clock-out set to", excuse_late: "Late excused", approve_ot: "Overtime approved (h)", mark_leave: "Marked as leave" };
    $("[data-corr-list]").innerHTML = D.table([{ key: "employee_id", label: "Employee" }, { label: "Date", render: (x) => date(x.work_date) }, { label: "Correction", render: (x) => `${label[x.kind]} ${x.value ?? ""}` },
      { label: "", render: (x, i) => `<button class="btn btn--ghost btn--small" type="button" data-undo="${c.indexOf(x)}">Undo</button>` }], c, { empty: "No corrections yet." });
  }
  async function addCorrection(cs) {
    store.set("corrections", [...corrections(), ...cs]);
    try { await recalc(); SQB.toast({ title: "Recalculated", body: `${cs.length} correction(s) applied` }); }
    catch (err) { store.set("corrections", corrections().slice(0, -cs.length)); SQB.toast({ title: "Correction refused", body: err.message }); }
  }

  /* correction dialog */
  const dlg = $("[data-fix]"); let target = null;
  $("[data-fix-close]").addEventListener("click", () => dlg.close());
  document.addEventListener("click", async (ev) => {
    const tc = ev.target.closest("[data-tc]"); if (tc) { $("[data-tc-emp]").value = tc.dataset.tc; SQBApp.show("timecard", true); timecard(); return; }
    const u = ev.target.closest("[data-undo]"); if (u) { const c = corrections(); c.splice(Number(u.dataset.undo), 1); store.set("corrections", c); recalc(); return; }
    const b = ev.target.closest("[data-act]"); if (!b) return;
    const e = last.exceptions.find((x) => x.employee_id === b.dataset.emp && x.work_date === b.dataset.day && action(x).includes(`data-act="${b.dataset.act}"`));
    if (b.dataset.act === "raw") { SQBApp.show("raw", true); return; }
    if (b.dataset.act === "open") { $("[data-tc-emp]").value = b.dataset.emp; SQBApp.show("timecard", true); timecard(); return; }
    if (b.dataset.act === "excuse_late" || b.dataset.act === "mark_leave") { addCorrection([{ employee_id: b.dataset.emp, work_date: b.dataset.day, kind: b.dataset.act }]); return; }
    target = { e, act: b.dataset.act };
    $("[data-fix-what]").textContent = `${e.full_name} · ${date(e.work_date)} · ${e.shift} · ${e.detail}`;
    $("[data-fix-fields]").innerHTML = b.dataset.act === "punch"
      ? `<div class="form-row">${!e.clock_in ? '<div class="field"><label for="fx-in">Clock-in (HH:MM)</label><input id="fx-in" type="time" required></div>' : ""}${!e.clock_out ? '<div class="field"><label for="fx-out">Clock-out (HH:MM)</label><input id="fx-out" type="time" required></div>' : ""}</div><p class="small muted">Use the time on the supervisor's attendance sheet.</p>`
      : `<div class="field"><label for="fx-ot">Approved hours</label><input id="fx-ot" type="number" min="0.25" max="12" step="0.25" required value="${(e.detail.match(/([\d.]+) h worked/) || [, 1])[1]}"></div><p class="small muted">Record who approved it in the overtime request system.</p>`;
    dlg.showModal();
  });
  $("[data-fix-form]").addEventListener("submit", (ev) => {
    ev.preventDefault(); const e = target.e, cs = [];
    if (target.act === "punch") {
      if ($("#fx-in")) cs.push({ employee_id: e.employee_id, work_date: e.work_date, kind: "set_in", value: $("#fx-in").value });
      if ($("#fx-out")) cs.push({ employee_id: e.employee_id, work_date: e.work_date, kind: "set_out", value: $("#fx-out").value });
    } else cs.push({ employee_id: e.employee_id, work_date: e.work_date, kind: "approve_ot", value: Number($("#fx-ot").value) });
    dlg.close(); addCorrection(cs);
  });
  $("[data-corr-clear]").addEventListener("click", () => { const before = corrections(); store.set("corrections", []); recalc(); SQB.toast({ title: "Corrections cleared", undo: () => { store.set("corrections", before); recalc(); } }); });

  async function timecard() {
    const id = $("[data-tc-emp]").value; if (!id) return;
    try {
      const d = await api(`${API}/timecard/${encodeURIComponent(id)}`, { method: "POST", body: body() });
      const tot = d.cards.reduce((a, c) => ({ w: a.w + c.worked_hours, o: a.o + c.ot_hours + c.rest_day_hours, l: a.l + (c.late_minutes ? 1 : 0) }), { w: 0, o: 0, l: 0 });
      $("[data-tc-tiles]").innerHTML = [["Employee", d.employee.full_name, `${d.employee.department} · ${d.employee.location}`], ["Worked hours", num(tot.w, 1), "complete shifts"], ["Paid overtime", num(tot.o, 1) + " h", "incl. rest days"], ["Late arrivals", tot.l, "after grace"]]
        .map(([l, v, s], i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${l}</span><span class="tile__value">${esc(v)}</span><span class="tile__sub">${esc(s)}</span></div>`).join("");
      $("[data-tc-table]").innerHTML = D.table([{ label: "Date", render: (c) => date(c.work_date) }, { key: "shift_name", label: "Shift" }, { label: "In", render: (c) => hm(c.clock_in) }, { label: "Out", render: (c) => hm(c.clock_out) },
        { label: "Worked", num: true, render: (c) => num(c.worked_hours, 2) }, { label: "OT", num: true, render: (c) => num(c.ot_hours + c.rest_day_hours, 2) },
        { label: "Status", render: (c) => D.chip(c.status) }, { label: "Notes", render: (c) => esc(c.flags.join(" · ") || "") }], d.cards, { caption: "Daily timecard" });
      $("[data-tc-raw]").innerHTML = D.table([{ label: "Punched at", render: (p) => `${date(p.punched_at.slice(0, 10))} ${p.punched_at.slice(11, 19)}` }, { key: "device_id", label: "Device" }, { label: "Key", render: (p) => (p.raw_status === 0 ? "In" : "Out") }], d.raw, { caption: "Raw punches" });
    } catch (err) { $("[data-tc-table]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; }
  }
  function exportState() {
    const open = last.exceptions.length;
    $("[data-export-state]").innerHTML = open ? `<div class="alert alert--warn">${open} exception(s) are still open. You can download the file, but payroll should wait until they are resolved or accepted.</div>` : '<div class="alert alert--ok">No open exceptions. The file is ready for payroll.</div>';
  }
  $("[data-export]").addEventListener("click", async () => {
    const r = await fetch(`${API}/export.csv`, { method: "POST", headers: { "Content-Type": "application/json" }, body: body() });
    if (!r.ok) return SQB.toast({ title: "Export failed" });
    const url = URL.createObjectURL(await r.blob()), a = document.createElement("a");
    a.href = url; a.download = "timeops-payroll-input-2026-09-14-to-27.csv"; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000);
  });

  /* rules form */
  const form = $("[data-rules-form]");
  const fill = () => { const r = rules(); Object.entries(r).forEach(([k, v]) => { const el = form.elements[k]; if (!el) return; if (el.type === "checkbox") el.checked = v; else el.value = v; }); };
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault(); const r = {};
    Object.keys(meta.rules).forEach((k) => { const el = form.elements[k]; r[k] = el.type === "checkbox" ? el.checked : Number(el.value); });
    const before = store.get().rules; store.set("rules", r);
    try { await recalc(); $("[data-msg]", form).innerHTML = '<div class="alert alert--ok">Recalculated with the new rules.</div>'; }
    catch (err) { store.set("rules", before); $("[data-msg]", form).innerHTML = SQB.errorBox(err); }
  });
  $("[data-rules-reset]").addEventListener("click", async () => { store.set("rules", null); fill(); await recalc(); SQB.toast({ title: "Default rules restored" }); });
  ["[data-ex-type]", "[data-ex-q]"].forEach((s) => $(s).addEventListener("input", () => { page.ex = 1; exceptions(); }));
  ["[data-em-site]", "[data-em-q]"].forEach((s) => $(s).addEventListener("input", () => { page.em = 1; employees(); }));
  $("[data-tc-emp]").addEventListener("change", timecard);
  $("[data-reset]").addEventListener("click", async () => { store.clear(); fill(); window.SQBDatasets?.reset(); await recalc(); SQB.toast({ title: "Demo reset", body: "Rules and corrections restored." }); });
  SQBApp.onView((v) => { if (v === "timecard") timecard(); if (v === "export" && last) exportState(); });

  api(`${API}/meta`).then(async (m) => {
    meta = m;
    $("[data-window]").textContent = `Pay period ${date(m.window[0])} – ${date(m.window[1])}`;
    $("[data-tc-emp]").innerHTML = m.employees.map((e) => `<option value="${esc(e.employee_id)}">${esc(e.employee_id)} · ${esc(e.full_name)} (${esc(e.site)})</option>`).join("");
    $("[data-shifts]").innerHTML = D.table([{ key: "code", label: "Code" }, { key: "name", label: "Shift" }, { key: "start", label: "Start" }, { key: "end", label: "End" }],
      Object.entries(m.shifts).map(([code, s]) => ({ code, ...s })), { caption: "Shifts" });
    fill(); await recalc(); SQBApp.start();
  }).catch((err) => { $("[data-to-tiles]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
