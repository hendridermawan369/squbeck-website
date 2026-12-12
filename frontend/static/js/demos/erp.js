/* ERP demo: requisitions → PO → receipt → invoice, three-way match decisions, payment proposal, receivables,
   journal, trial balance, statements and the period close (/api/v1/demos/erp). State lives in sessionStorage. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, money, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-rq-table]")) return;
  const API = "/api/v1/demos/erp", store = D.session("sqb-erp"), studio = D.session("sqb-studio");
  const usd = (v) => "$" + CH.fmtShort(v);
  const m2 = (v) => (v < 0 ? "−" + money(-v, 2) : money(v, 2));
  const short = (path) => path.replace(/Department head/g, "Dept head").replace(/Finance manager/g, "Finance mgr").replace(/Chief financial officer/g, "CFO");
  const tiles = (el, list) => (el.innerHTML = list.map(([label, value, sub, tone], i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(label)}</span><span class="tile__value">${esc(value)}</span><span class="tile__sub">${tone ? '<span class="delta delta--warn">review</span> ' : ""}${esc(sub || "")}</span></div>`).join(""));
  let R = null, jpage = 1;

  const savedRoutes = () => (studio.get().workflows || []).filter((w) => w.definition?.document === "purchase_requisition");
  const state = () => {
    const s = store.get(), route = savedRoutes().find((w) => w.id === s.route);
    return { tolerance_pct: s.tolerance ?? 2, decisions: s.decisions || {}, pay_window_days: s.window ?? 14, include_payroll: s.payroll !== false,
             workflow: route ? route.definition : null };
  };

  async function run() {
    try {
      R = await api(`${API}/run`, { method: "POST", body: JSON.stringify(state()) });
    } catch (err) {
      if (err.status === 422 && store.get().route) { store.set("route", ""); SQB.toast({ title: "Saved route ignored", body: err.message }); return run(); }
      $("[data-rq-tiles]").innerHTML = SQB.errorBox(err); return;
    }
    $("[data-erp-state]").textContent = store.get().closed?.fingerprint === R.fingerprint ? "September 2026 · closed" : "September 2026 · open";
    $('[data-count="match"]').textContent = R.kpis.held || "";
    requisitions(); match(); payments(); receivables(); trial(); statements(); close();
  }

  /* ------------------------------------------------------------- requisitions */
  function requisitions() {
    const sel = $("[data-rq-route]"), cur = store.get().route || "";
    sel.innerHTML = '<option value="">Default approval matrix</option>' + savedRoutes().map((w) => `<option value="${esc(w.id)}" ${w.id === cur ? "selected" : ""}>${esc(w.name)} (saved in Studio)</option>`).join("");
    const p = R.pipeline, q = ($("[data-rq-q]").value || "").toLowerCase();
    const approved = p.filter((x) => x.status === "Approved");
    tiles($("[data-rq-tiles]"), [["Requisitions, September", num(p.length), money(p.reduce((a, x) => a + x.amount, 0))],
      ["Approved and ordered", num(approved.length), `${p.filter((x) => x.status === "Pending approval").length} pending, ${p.filter((x) => x.status === "Rejected").length} rejected`],
      ["Received in full", num(p.filter((x) => x.receipt === "Received").length), `${p.filter((x) => x.receipt === "Partly received").length} partly received`],
      ["Average approval time", `${(p.reduce((a, x) => a + x.route_hours, 0) / (p.length || 1)).toFixed(1)} h`, "sum of business-hour targets on the route"]]);
    const paths = {};
    p.forEach((x) => { const k = short(x.route.join(" → ")) || "No approval"; paths[k] = (paths[k] || 0) + 1; });
    CH.hbars($("[data-rq-paths]"), { label: "Requisitions per approval path", items: Object.entries(paths).sort((a, b) => b[1] - a[1]).map(([label, value]) => ({ label, value })), format: (v) => String(v) });
    const stage = { "Pending approval": 0, Rejected: 0, "Ordered, not received": 0, "Received, not invoiced": 0, "Invoice on hold": 0, Invoiced: 0 };
    p.forEach((x) => {
      if (x.status !== "Approved") stage[x.status] += 1;
      else if (x.receipt === "Not received") stage["Ordered, not received"] += 1;
      else if (x.invoice === "Not invoiced") stage["Received, not invoiced"] += 1;
      else if (/hold|receipt|tolerance/i.test(x.invoice)) stage["Invoice on hold"] += 1;
      else stage.Invoiced += 1;
    });
    CH.hbars($("[data-rq-stage]"), { label: "Requisitions by stage", items: Object.entries(stage).map(([label, value]) => ({ label, value, color: /hold|Rejected/.test(label) ? CH.C.warn : undefined })), format: (v) => String(v) });
    const rows = p.filter((x) => !q || [x.pr_id, x.department, x.supplier, x.po_id, x.requester].join(" ").toLowerCase().includes(q));
    $("[data-rq-table]").innerHTML = D.table([{ label: "Requisition", render: (x) => `<strong>${esc(x.pr_id)}</strong><br><span class="small muted">${date(x.pr_date)} · ${esc(x.department)}</span>` },
      { label: "Amount", num: true, render: (x) => `${money(x.amount)}<br>${x.budget_status === "Over budget" ? D.chip("Over budget") : '<span class="small muted">within budget</span>'}` },
      { label: "Approval route", render: (x) => `<span class="small">${esc(short(x.route.join(" → ")))}</span>` },
      { label: "Progress", render: (x) => `<span class="prog">${D.chip(x.status)}${x.po_id ? ` <span class="small">${esc(x.po_id)} · ${esc(x.supplier)}</span>` : ""}</span>${x.po_id ? `<span class="prog">${D.chip(x.receipt)} ${x.invoice === "Not invoiced" ? D.chip("Not invoiced") : D.chip(x.invoice)}</span>` : ""}` }], rows, { caption: "Requisitions" });
  }

  /* ------------------------------------------------------------- three-way match */
  function match() {
    const decisions = store.get().decisions || {}, show = $("[data-mt-show]").value;
    const c = R.match_counts;
    tiles($("[data-mt-tiles]"), [["Supplier invoices", num(R.match.length), `${(c.Matched || 0) + (c["Within tolerance"] || 0)} posted automatically`],
      ["Needs a decision", num(R.kpis.held), money(R.kpis.held_value, 2), R.kpis.held > 0],
      ["Approved variances", num(c["Variance approved"] || 0), "expensed to purchase price variance"], ["Rejected", num(c.Rejected || 0), "returned to the supplier"]]);
    const rows = R.match.filter((m) => !show || m.hold || decisions[m.invoice_id]);
    $("[data-mt-table]").innerHTML = D.table([{ label: "Invoice", render: (m) => `<button class="link-btn" type="button" data-inv="${esc(m.invoice_id)}">${esc(m.invoice_id)}</button>` },
      { key: "supplier", label: "Supplier" }, { key: "po_id", label: "PO" }, { label: "Date", render: (m) => date(m.invoice_date) },
      { label: "Gross", num: true, render: (m) => m2(m.gross) }, { label: "Variance", num: true, render: (m) => (Math.abs(m.variance) >= 0.005 ? m2(m.variance) : "–") },
      { label: "Status", render: (m) => D.chip(m.status) },
      { label: "Decision", render: (m) => (decisions[m.invoice_id] ? `<button class="btn btn--ghost btn--small" type="button" data-dec="" data-id="${esc(m.invoice_id)}">Undo</button>`
        : m.hold ? `<span class="btn-row">${m.can_approve ? `<button class="btn btn--secondary btn--small" type="button" data-dec="approve" data-id="${esc(m.invoice_id)}">Approve variance</button>` : ""}
          <button class="btn btn--ghost btn--small" type="button" data-dec="reject" data-id="${esc(m.invoice_id)}">Reject</button></span>` : "–") }],
      rows, { caption: "Supplier invoices", empty: "No invoice needs a decision." });
  }
  async function decide(id, d) {
    const s = store.get().decisions || {};
    if (d) s[id] = d; else delete s[id];
    store.set("decisions", s);
    await run();
    SQB.toast({ title: d === "approve" ? "Variance approved and posted" : d === "reject" ? "Invoice rejected" : "Decision undone", body: id });
  }
  function invoiceDialog(id) {
    const m = R.match.find((x) => x.invoice_id === id); if (!m) return;
    $("[data-inv-body]").innerHTML = `<p><strong>${esc(m.supplier)}</strong> · ${esc(m.supplier_ref)} · PO ${esc(m.po_id)} · ${date(m.invoice_date)}, due ${date(m.due_date)}</p>${m.note ? `<p class="small muted">${esc(m.note)}</p>` : ""}` +
      D.table([{ key: "sku", label: "SKU" }, { label: "Invoiced", num: true, render: (l) => num(l.quantity) }, { label: "Available to invoice", num: true, render: (l) => num(l.received) },
        { label: "PO price", num: true, render: (l) => m2(l.po_price) }, { label: "Invoice price", num: true, render: (l) => m2(l.invoice_price) },
        { label: "Difference", num: true, render: (l) => `${l.price_diff_pct > 0 ? "+" : ""}${l.price_diff_pct.toFixed(2)}%` }, { label: "Issue", render: (l) => (l.issue ? D.chip(l.issue) : "–") }], m.lines) +
      `<div class="quote-line"><span>Net</span><strong>${m2(m.net)}</strong></div><div class="quote-line"><span>VAT 11%</span><span>${m2(m.gross - m.net)}</span></div><div class="quote-line"><span>Gross</span><strong>${m2(m.gross)}</strong></div>`;
    $("[data-inv-dialog]").showModal();
  }

  /* ------------------------------------------------------------- payments */
  function payments() {
    const p = R.payment_proposal;
    $("[data-py-win]").value = String(p.window_days);
    tiles($("[data-py-tiles]"), [["Proposed payments", money(p.total, 2), `${p.rows.length} suppliers, due by +${p.window_days} days`],
      ["Cash at bank", money(p.cash), p.total > p.cash ? "not enough to pay all" : `${(p.total / p.cash * 100).toFixed(0)}% of cash`, p.total > p.cash],
      ["Held back", num(p.excluded.length), money(p.excluded.reduce((a, x) => a + x.amount, 0), 2), p.excluded.length > 0],
      ["Accounts payable open", money(R.kpis.ap_open), "posted invoices and opening bills"]]);
    $("[data-py-table]").innerHTML = D.table([{ key: "supplier", label: "Supplier" }, { label: "Items", num: true, render: (r) => num(r.items) }, { label: "Earliest due", render: (r) => date(r.earliest_due) },
      { label: "Amount", num: true, render: (r) => m2(r.amount) }, { label: "Approvals needed", render: (r) => `<span class="small">${esc(r.approvers.join(" → "))}</span>` }], p.rows, { caption: "Proposed payments", empty: "Nothing falls due in this window." });
    $("[data-py-excluded]").innerHTML = D.table([{ key: "supplier", label: "Supplier" }, { key: "ref", label: "Document" }, { label: "Due", render: (r) => date(r.due_date) },
      { label: "Amount", num: true, render: (r) => m2(r.amount) }, { label: "Reason", render: (r) => D.chip("Held") + ` <span class="small">${esc(r.reason)}</span>` }], p.excluded, { caption: "Held back", empty: "Nothing held back." });
  }

  /* ------------------------------------------------------------- receivables */
  function receivables() {
    const a = R.ar_items, total = a.reduce((s, x) => s + x.amount, 0);
    tiles($("[data-ar-tiles]"), [["Open receivables", money(total), `${a.length} invoices`], ["Overdue", money(R.kpis.ar_overdue), `${a.filter((x) => x.days_overdue > 0).length} invoices`, R.kpis.ar_overdue > 0],
      ["Partly paid", num(a.filter((x) => x.partial).length), "short payments to follow up"], ["Revenue, September", money(R.kpis.revenue), "net of VAT"]]);
    const buckets = ["Current", "1–30", "31–60", "61–90", "Over 90"];
    CH.hbars($("[data-ar-aging]"), { label: "Receivables aging", items: buckets.map((b) => ({ label: b, value: a.filter((x) => x.bucket === b).reduce((s, x) => s + x.amount, 0), color: b === "Current" ? CH.C.forest : CH.C.warn })), format: usd });
    const byc = {};
    a.forEach((x) => (byc[x.customer] = (byc[x.customer] || 0) + x.amount));
    CH.hbars($("[data-ar-top]"), { label: "Largest balances", items: Object.entries(byc).sort((x, y) => y[1] - x[1]).slice(0, 8).map(([label, value]) => ({ label, value })), format: usd });
    $("[data-ar-table]").innerHTML = D.table([{ key: "ref", label: "Invoice" }, { key: "customer", label: "Customer" }, { label: "Date", render: (x) => date(x.date) }, { label: "Due", render: (x) => date(x.due_date) },
      { label: "Open", num: true, render: (x) => m2(x.amount) }, { label: "Days past due", num: true, render: (x) => (x.days_overdue > 0 ? num(x.days_overdue) : "–") },
      { label: "Aging", render: (x) => D.chip(x.bucket === "Current" ? "On time" : x.partial ? "Partial · overdue" : "Overdue") }], [...a].sort((x, y) => y.days_overdue - x.days_overdue).slice(0, 80), { caption: "Open receivables" }) +
      '<p class="small muted">Up to 80 items shown, most overdue first.</p>';
  }

  /* ------------------------------------------------------------- journal */
  async function journal(page = 1) {
    jpage = page;
    const f = Object.fromEntries(new FormData($("[data-jn-form]")));
    try {
      const j = await api(`${API}/journal`, { method: "POST", body: JSON.stringify({ ...state(), source: f.source || null, account: f.account || null, q: f.q || null, page, size: 20 }) });
      if ($("#jn-src").options.length === 1) {
        $("#jn-src").insertAdjacentHTML("beforeend", j.sources.map((s) => `<option>${esc(s)}</option>`).join(""));
        $("#jn-acc").insertAdjacentHTML("beforeend", j.accounts.map((a) => `<option value="${a.account}">${a.account} · ${esc(a.name)}</option>`).join(""));
      }
      tiles($("[data-jn-tiles]"), [["Journal entries", num(R.journal_sources.reduce((a, s) => a + s.entries, 0)), "all balanced to the cent"],
        ...R.journal_sources.filter((s) => ["Sales invoice", "Vendor invoice", "Goods receipt"].includes(s.source)).map((s) => [s.source + "s", num(s.entries), money(s.amount)])]);
      $("[data-jn-table]").innerHTML = j.items.length ? `<div class="table-wrap"><table class="data"><caption class="sr-only">Journal entries</caption><thead><tr><th scope="col">Entry</th><th scope="col">Date</th><th scope="col">Source</th><th scope="col">Account</th><th scope="col" class="n">Debit</th><th scope="col" class="n">Credit</th></tr></thead><tbody>` +
        j.items.map((e) => e.lines.map((l, i) => `<tr class="${i === 0 ? "je-first" : ""}"><td>${i === 0 ? `<strong>${esc(e.je_id)}</strong><br><span class="small muted">${esc(e.memo)}</span>` : ""}</td><td>${i === 0 ? date(e.date) : ""}</td><td>${i === 0 ? esc(e.source) : ""}</td>
          <td>${esc(l.account)} · ${esc(l.name)}</td><td class="n">${l.debit ? m2(l.debit) : ""}</td><td class="n">${l.credit ? m2(l.credit) : ""}</td></tr>`).join("")).join("") + "</tbody></table></div>" : '<div class="empty">No entries match.</div>';
      const pg = $("[data-jn-pager]"); pg.innerHTML = ""; pg.appendChild(D.pager(j.total, j.page, j.size, journal));
    } catch (err) { $("[data-jn-table]").innerHTML = SQB.errorBox(err); }
  }

  /* ------------------------------------------------------------- trial balance, statements */
  function trial() {
    const t = R.trial_balance;
    $("[data-tb-table]").innerHTML = D.table([{ key: "account", label: "Account" }, { key: "name", label: "Name" }, { label: "Type", render: (r) => esc(r.type[0].toUpperCase() + r.type.slice(1)) },
      { label: "Opening", num: true, render: (r) => m2(r.opening) }, { label: "Debit", num: true, render: (r) => m2(r.debit) }, { label: "Credit", num: true, render: (r) => m2(r.credit) },
      { label: "Closing", num: true, render: (r) => `<strong>${m2(r.closing)}</strong>` }], t, { caption: "Trial balance" }) +
      `<div class="quote-line"><span>Total debits / credits, September</span><strong>${m2(R.totals.debit)} / ${m2(R.totals.credit)}</strong></div>`;
  }
  const lines = (items, total, label) => items.filter((x) => Math.abs(x.amount) >= 0.005).map((x) => `<div class="quote-line"><span>${esc(x.account ? x.account + " · " : "")}${esc(x.name)}</span><span>${m2(x.amount)}</span></div>`).join("") +
    `<div class="quote-line total-line"><strong>${esc(label)}</strong><strong>${m2(total)}</strong></div>`;
  function statements() {
    const p = R.pnl, b = R.balance_sheet;
    tiles($("[data-st-tiles]"), [["Revenue", money(p.total_revenue), "September 2026"], ["Gross margin", money(p.gross_margin), `${(p.gross_margin / p.total_revenue * 100).toFixed(1)}% of revenue`],
      ["Profit for the month", money(p.profit), "after payroll, rent and depreciation", p.profit < 0], ["Total assets", money(b.total_assets), "= liabilities + equity"]]);
    $("[data-st-pnl]").innerHTML = lines(p.revenue, p.total_revenue, "Revenue") + lines(p.expenses, p.total_expenses, "Expenses") + `<div class="quote-line total-line"><strong>Profit</strong><strong>${m2(p.profit)}</strong></div>`;
    $("[data-st-bs]").innerHTML = lines(b.assets, b.total_assets, "Total assets") + lines(b.liabilities, b.total_liabilities, "Total liabilities") + lines(b.equity, b.total_equity, "Total equity") +
      `<div class="quote-line total-line"><strong>Liabilities and equity</strong><strong>${m2(b.total_liabilities + b.total_equity)}</strong></div>`;
  }

  /* ------------------------------------------------------------- close */
  function narrativeHtml(n) {
    return `<p><strong>${esc(n.headline)}</strong></p>${n.paragraph ? `<p>${esc(n.paragraph)}</p>` : `<ul class="checklist">${n.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>`}
      <p class="small muted">${esc(n.note || "Written by rules from the closing figures; every number comes from the ledger above.")}</p>`;
  }
  function close() {
    $("[data-cl-recon]").innerHTML = D.table([{ key: "account", label: "Account" }, { key: "name", label: "Control account" }, { label: "Subledger", num: true, render: (r) => m2(r.subledger) },
      { label: "Ledger", num: true, render: (r) => m2(r.ledger) }, { label: "Difference", num: true, render: (r) => m2(r.difference) }, { label: "", render: (r) => D.chip(r.ok ? "Matched" : "Investigate") }], R.recon, { caption: "Reconciliations" });
    $("[data-cl-checks]").innerHTML = D.table([{ key: "check", label: "Check" }, { label: "Result", render: (c) => D.chip(c.ok ? "OK" : c.blocking ? "Blocked" : "Watch") },
      { label: "Detail", render: (c) => `<span class="small">${esc(c.detail)}</span>` }, { label: "Blocks close", render: (c) => (c.blocking ? "Yes" : "No") }], R.checks, { caption: "Close checks" });
    $("[data-cl-payroll]").checked = state().include_payroll;
    $("[data-cl-narrative]").innerHTML = narrativeHtml(R.narrative);
    $("[data-nv-method]").textContent = R.narrative.method === "ai" ? "AI-written, numbers checked" : "Rules-based";
    const slot = $("[data-cl-slot]"), closed = store.get().closed;
    if (closed && closed.fingerprint === R.fingerprint) {
      slot.className = ""; slot.innerHTML = ""; $("[data-cl-msg]").innerHTML = `<div class="alert alert--ok">Closed by ${esc(closed.by)}. Signature ${esc(closed.signature.slice(0, 16))}…</div>`;
    } else if (R.can_close) {
      $("[data-cl-msg]").innerHTML = "";
      SQB.slideConfirm(slot, "Slide to close September", doClose);
    } else {
      slot.className = ""; slot.innerHTML = "";
      const failed = R.checks.filter((c) => c.blocking && !c.ok).map((c) => c.check);
      $("[data-cl-msg]").innerHTML = `<div class="alert alert--warn">Not ready: ${esc(failed.join("; "))}.</div>`;
    }
  }
  async function doClose() {
    try {
      const r = await api(`${API}/close`, { method: "POST", body: JSON.stringify({ ...state(), approver: $("#cl-by").value.trim(), fingerprint: R.fingerprint }) });
      store.set("closed", { fingerprint: R.fingerprint, signature: r.signature, by: r.closed_by });
      $("[data-erp-state]").textContent = "September 2026 · closed";
      close();
      SQB.toast({ title: "September closed", body: `Profit ${money(r.profit, 2)}` });
    } catch (err) { await run(); $("[data-cl-msg]").innerHTML = SQB.errorBox(err); }
  }

  /* ------------------------------------------------------------- events */
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-dec]"); if (b) decide(b.dataset.id, b.dataset.dec);
    const i = e.target.closest("[data-inv]"); if (i && i.tagName === "BUTTON") invoiceDialog(i.dataset.inv);
  });
  $("[data-inv-close]").addEventListener("click", () => $("[data-inv-dialog]").close());
  $("[data-tol-form]").addEventListener("submit", (e) => { e.preventDefault(); store.set("tolerance", Number($("#mt-tol").value)); run(); });
  $("[data-mt-show]").addEventListener("change", match);
  $("[data-py-win]").addEventListener("change", (e) => { store.set("window", Number(e.target.value)); run(); });
  $("[data-rq-q]").addEventListener("input", requisitions);
  $("[data-rq-route]").addEventListener("change", (e) => { store.set("route", e.target.value); run(); });
  $("[data-cl-payroll]").addEventListener("change", (e) => { store.set("payroll", e.target.checked); run(); });
  let t = null;
  $("[data-jn-form]").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => journal(1), 250); });
  $("[data-jn-form]").addEventListener("submit", (e) => e.preventDefault());
  $("[data-reset]").addEventListener("click", async () => { store.clear(); $("#mt-tol").value = 2; await run(); journal(1); SQB.toast({ title: "Demo reset" }); });
  SQBApp.onView((v) => { if (v === "journal") journal(jpage); });
  $("#mt-tol").value = state().tolerance_pct;
  run().then(() => SQBApp.start());
})();
