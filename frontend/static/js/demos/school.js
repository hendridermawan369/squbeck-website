/* School fee demo: overview, unidentified payments, arrears and reminder drafts (/api/v1/demos/school). Session-only decisions. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, money, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-sc-tiles]")) return;
  const API = "/api/v1/demos/school", store = D.session("sqb-school");
  const assignments = () => store.get().assign || {};
  const log = () => store.get().log || [];
  const post = (url, extra = {}) => api(url, { method: "POST", body: JSON.stringify({ assignments: assignments(), ...extra }) });
  let unData = null, current = null, arrearsMeta = null;

  async function overview() {
    const d = await post(`${API}/overview`);
    $("[data-sc-tiles]").innerHTML = d.tiles.map((x, i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(x.label)}</span><span class="tile__value">${esc(x.value)}</span><span class="tile__sub">${x.tone === "warn" ? '<span class="delta delta--warn">review</span> ' : ""}${esc(x.sub)}</span></div>`).join("");
    $("[data-sc-c0]").textContent = d.charts[0].title; $("[data-sc-c1]").textContent = d.charts[1].title;
    CH.bars($("[data-sc-chart0]"), { label: d.charts[0].title, labels: d.charts[0].labels, series: d.charts[0].series.map((s, i) => ({ ...s, color: i ? CH.C.forest : CH.C.lime })), format: (v) => "$" + CH.fmtShort(v), height: 240 });
    CH.hbars($("[data-sc-chart1]"), { label: d.charts[1].title, items: d.charts[1].items.map((x) => ({ ...x, color: CH.C.warn })), format: (v) => "$" + CH.fmtShort(v) });
  }

  async function unidentified() {
    unData = await post(`${API}/unidentified`);
    $('[data-count="unidentified"]').textContent = unData.total || "";
    $("[data-un-sub]").textContent = `${unData.total} payment(s) · ${Object.keys(assignments()).length} assigned in this session`;
    $("[data-un-list]").innerHTML = unData.items.length ? unData.items.map((p) => `<li><button type="button" data-pay="${esc(p.payment_id)}" aria-pressed="${current === p.payment_id}">
      <strong>${esc(p.payer_name || "Unknown payer")}</strong><span class="num">${money(p.amount, 2)}</span><span class="meta">${date(p.paid_date)} · VA ${esc(p.va_number)} · ${p.candidates.length} candidate(s)</span></button></li>`).join("")
      : '<li class="empty">Every payment is assigned.</li>';
    if (current) cands(current);
  }
  function cands(id) {
    current = id; const p = unData.items.find((x) => x.payment_id === id); const box = $("[data-un-cands]");
    $$("[data-pay]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.pay === id)));
    if (!p) { box.innerHTML = '<p class="sub">Select a payment.</p>'; return; }
    box.innerHTML = `<p class="small">${esc(p.payment_id)} · ${money(p.amount, 2)} from ${esc(p.payer_name)} on ${date(p.paid_date)} to unknown VA ${esc(p.va_number)}.</p>` +
      (p.candidates.length ? p.candidates.map((c) => `<div class="cand"><div><strong>${esc(c.student_name)}</strong> <span class="meta">${esc(c.student_id)} · ${esc(c.class_name)} · guardian ${esc(c.guardian_name)}</span>
        <span class="meta">${esc(c.reason)} · open ${money(c.open, 2)}</span></div><button class="btn btn--primary btn--small" type="button" data-assign="${esc(c.student_id)}">Assign</button></div>`).join("")
        : '<div class="alert alert--warn">No student matches the payer name or an open balance. Ask the bank for the sender details before assigning.</div>');
  }
  document.addEventListener("click", async (e) => {
    const pb = e.target.closest("[data-pay]"); if (pb) { cands(pb.dataset.pay); return; }
    const ab = e.target.closest("[data-assign]");
    if (ab) {
      const before = { ...assignments() }; store.set("assign", { ...before, [current]: ab.dataset.assign });
      const id = current; current = null; await unidentified(); overview(); window.SQBDatasets?.reload("students");
      SQB.toast({ title: "Payment assigned", body: `${id} → ${ab.dataset.assign}`, undo: async () => { store.set("assign", before); await unidentified(); overview(); } });
      return;
    }
    const sb = e.target.closest('[data-ref-kind="student_id"], [data-student]');
    if (sb) { statement(sb.dataset.ref || sb.dataset.student); return; }
    const rb = e.target.closest("[data-remind]"); if (rb) { reminderOpen(rb.dataset.remind); }
  });

  async function arrears() {
    const d = await post(`${API}/arrears`, { min_days: Number($("[data-ar-days]").value || 1), level: $("[data-ar-level]").value || null, campus: $("[data-ar-campus]").value || null });
    if (!arrearsMeta) {
      arrearsMeta = d;
      $("[data-ar-level]").insertAdjacentHTML("beforeend", d.levels.map((l) => `<option>${esc(l)}</option>`).join(""));
      $("[data-ar-campus]").insertAdjacentHTML("beforeend", d.campuses.map((l) => `<option>${esc(l)}</option>`).join(""));
    }
    const sent = new Set(log().map((x) => x.student_id));
    $("[data-ar-tiles]").innerHTML = [["Students in arrears", num(d.total), "with these filters"], ...Object.entries(d.by_stage).map(([k, v]) => [k, num(v), "reminder stage"])]
      .map(([l, v, s], i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(l)}</span><span class="tile__value">${v}</span><span class="tile__sub">${esc(s)}</span></div>`).join("");
    $('[data-count="arrears"]').textContent = d.total || "";
    const el = $("[data-ar-table]");
    const rows = d.items.slice(0, 200);
    el.innerHTML = D.table([{ label: "Student", render: (r) => `<button class="rowlink" type="button" data-student="${esc(r.student_id)}">${esc(r.student_id)}</button>` }, { key: "student_name", label: "Name" },
      { key: "class_name", label: "Class" }, { key: "campus", label: "Campus" }, { key: "guardian_name", label: "Guardian" }, { label: "Months", render: (r) => esc(r.months.join(", ")) },
      { label: "Overdue", num: true, render: (r) => money(r.overdue, 2) }, { label: "Days", num: true, render: (r) => r.days_overdue }, { label: "Stage", render: (r) => D.chip(r.stage) },
      { label: "", render: (r) => (sent.has(r.student_id) ? D.chip("Reminder sent") : `<button class="btn btn--secondary btn--small" type="button" data-remind="${esc(r.student_id)}">Draft reminder</button>`) }],
      rows, { empty: "No students in arrears with these filters.", caption: "Arrears" }) + (d.total > 200 ? `<p class="small muted">Showing the 200 oldest of ${num(d.total)}.</p>` : "");
  }

  const rem = $("[data-rem]"); let remStudent = null, remStage = "";
  async function reminderOpen(id, lang = "en") {
    remStudent = id;
    const d = await api(`${API}/reminder/${encodeURIComponent(id)}?lang=${lang}`);
    remStage = d.stage; $("[data-rem-stage]").textContent = `${d.stage} · ${id}`; $("[data-rem-text]").value = d.text;
    $$("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
    if (!rem.open) rem.showModal();
  }
  $$("[data-lang]").forEach((b) => b.addEventListener("click", () => reminderOpen(remStudent, b.dataset.lang)));
  $("[data-rem-close]").addEventListener("click", () => rem.close());
  $("[data-rem-copy]").addEventListener("click", async () => { try { await navigator.clipboard.writeText($("[data-rem-text]").value); SQB.toast({ title: "Copied" }); } catch { $("[data-rem-text]").select(); } });
  $("[data-rem-sent]").addEventListener("click", () => {
    store.set("log", [{ student_id: remStudent, stage: remStage, at: new Date().toISOString(), lang: $$("[data-lang]").find((b) => b.getAttribute("aria-pressed") === "true").dataset.lang, text: $("[data-rem-text]").value.slice(0, 80) }, ...log()]);
    rem.close(); arrears(); remLog(); SQB.toast({ title: "Marked as sent", body: "Recorded in the reminder log (not actually sent)." });
  });
  function remLog() {
    const l = log(); $('[data-count="reminders"]').textContent = l.length || "";
    $("[data-rem-log]").innerHTML = D.table([{ label: "When", render: (x) => new Date(x.at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) }, { label: "Student", render: (x) => `<button class="rowlink" type="button" data-student="${esc(x.student_id)}">${esc(x.student_id)}</button>` },
      { label: "Stage", render: (x) => D.chip(x.stage) }, { label: "Language", render: (x) => (x.lang === "id" ? "Bahasa Indonesia" : "English") }, { label: "Start of message", render: (x) => esc(x.text) + "…" }], l, { empty: "No reminders marked as sent yet.", caption: "Reminder log" });
  }

  const st = $("[data-st]");
  $("[data-st-close]").addEventListener("click", () => st.close());
  async function statement(id) {
    const body = $("[data-st-body]"); body.innerHTML = '<p class="loading">Loading…</p>'; st.showModal();
    try {
      const d = await api(`${API}/student/${encodeURIComponent(id)}`), s = d.student, b = d.balance;
      $("#st-t").textContent = `${s.student_name} · ${s.class_name}`;
      body.innerHTML = `<div class="pf-head"><span class="avatar avatar--lg" aria-hidden="true">${esc(s.student_name.split(" ").map((x) => x[0]).join(""))}</span><div><strong>${esc(s.level)} · ${esc(s.campus)}</strong>
        <span>Guardian ${esc(s.guardian_name)} · VA ${esc(s.va_number)} · ${esc(s.admission)}</span><span>Discount: scholarship ${s.scholarship_pct}% · sibling ${s.sibling_pct}%</span></div>${D.chip(b.overdue > 0 ? "In arrears" : "Up to date")}</div>
        <div class="tiles">${[["Billed", money(b.billed, 2)], ["Paid", money(b.paid, 2)], ["Overdue", money(b.overdue, 2)], ["Credit", money(b.credit, 2)]].map(([l, v], i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${l}</span><span class="tile__value">${v}</span></div>`).join("")}</div>
        <div class="pf-grid"><div><h3 class="h3-size">Invoices</h3>${D.table([{ key: "item", label: "Item" }, { key: "period", label: "Period" }, { label: "Due", render: (i) => date(i.due_date) }, { label: "Amount", num: true, render: (i) => money(i.amount, 2) }, { label: "Balance", num: true, render: (i) => money(i.balance, 2) }, { label: "Status", render: (i) => D.chip(i.status) }], d.invoices)}</div>
        <div><h3 class="h3-size">Payments</h3>${D.table([{ label: "Date", render: (p) => date(p.paid_date) }, { key: "channel", label: "Channel" }, { label: "Amount", num: true, render: (p) => money(p.amount, 2) }], d.payments, { empty: "No payments yet." })}</div></div>`;
    } catch (err) { body.innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; }
  }

  let t; ["[data-ar-days]", "[data-ar-level]", "[data-ar-campus]"].forEach((s) => $(s).addEventListener("input", () => { clearTimeout(t); t = setTimeout(arrears, 250); }));
  $("[data-reset]").addEventListener("click", async () => { store.clear(); current = null; window.SQBDatasets?.reset(); await Promise.all([overview(), unidentified()]); remLog(); SQB.toast({ title: "Demo reset" }); });
  SQBApp.onView((v) => { if (v === "unidentified") unidentified(); if (v === "arrears") arrears(); if (v === "reminders") remLog(); if (v === "overview") overview(); });
  Promise.all([overview(), unidentified()]).then(() => { remLog(); SQBApp.start(); }).catch((err) => { $("[data-sc-tiles]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
