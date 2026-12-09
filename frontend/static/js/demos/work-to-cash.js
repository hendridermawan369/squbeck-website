/* Work order to cash demo. Server: /api/v1/demos/work-to-cash/*. Reviewer actions live in sessionStorage only. */
(() => {
  "use strict";
  const { $, $$, api, esc, money, num, date } = window.SQB;
  const D = window.SQBDemo;
  if (!$("[data-wtc]")) return;
  const API = "/api/v1/demos/work-to-cash";
  const S = D.session("sqb-demo-wtc");
  const state = { region: "", job_type: "", allPage: 1, billPage: 1, excPage: 1, line: null };
  const qs = (extra = {}) => { const p = new URLSearchParams(); Object.entries({ region: state.region, job_type: state.job_type, ...extra }).forEach(([k, v]) => v !== "" && v != null && p.set(k, v)); return p.toString(); };
  const fail = (el, err) => { el.innerHTML = `<div class="alert alert--error" role="alert">${esc(err.message)} <button class="btn btn--ghost btn--small" type="button" data-retry>Retry</button></div>`; $("[data-retry]", el)?.addEventListener("click", refresh); };

  /* ---------- session summary */
  const renderSession = () => {
    const s = S.get(), drafts = Object.keys(s.drafts || {}).length, matches = Object.keys(s.matches || {}).length, decisions = Object.keys(s.decisions || {}).length;
    const box = $("[data-session]");
    box.hidden = !(drafts || matches || decisions);
    box.innerHTML = `<strong>Your session:</strong> ${drafts} invoice draft(s), ${matches} receipt match(es), ${decisions} exception decision(s). Stored in this browser tab only.`;
  };

  /* ---------- overview */
  const kpi = (label, value, sub, cls = "") => `<div class="kpi ${cls}"><span class="kpi__label">${esc(label)}</span><span class="kpi__value">${value}</span><span class="kpi__sub">${sub}</span></div>`;
  const overview = async () => {
    const kpis = $("[data-kpis]");
    try {
      const d = await api(`${API}/summary?${qs()}`);
      const k = d.kpis;
      $("[data-asof]").textContent = "as of " + date(d.as_of);
      kpis.innerHTML = [
        kpi("Days from completion to invoice", k.median_days_completion_to_invoice == null ? "–" : num(k.median_days_completion_to_invoice, 0), `median of ${num(k.invoices_in_window)} invoices, last 90 days`),
        kpi("Approved, not invoiced", money(k.approved_unbilled_value), `${num(k.approved_unbilled_count)} jobs · ${num(k.approved_unbilled_over_14d)} waiting over 14 days`, k.approved_unbilled_over_14d ? "kpi--warn" : ""),
        kpi("Open receivables", money(k.open_receivables_value), `${money(k.overdue_receivables_value)} past due`),
        kpi("Payment exceptions", num(k.exceptions_count), `${money(k.exceptions_value, 2)} difference to classify`, k.exceptions_count ? "kpi--bad" : ""),
        kpi("Unidentified receipts", num(k.unidentified_count), `${money(k.unidentified_value)} received without reference`, k.unidentified_count ? "kpi--warn" : ""),
      ].join("");
      $('[data-count="billing"]').textContent = num(k.approved_unbilled_count);
      $('[data-count="exceptions"]').textContent = num(k.exceptions_count);
      const months = d.monthly.map((m) => m.month);
      D.chart("c-monthly", { type: "bar", data: { labels: months.map((m) => new Date(m + "-01T00:00:00").toLocaleDateString("en-GB", { month: "short", year: "2-digit" })), datasets: [
        { label: "Invoiced (USD)", data: d.monthly.map((m) => m.invoiced), backgroundColor: D.COLORS.petrol, yAxisID: "y", order: 2 },
        { label: "Collected (USD)", data: d.monthly.map((m) => m.collected), backgroundColor: D.COLORS.slate, yAxisID: "y", order: 3 },
        { label: "Median days to invoice", data: d.monthly.map((m) => m.median_lag), type: "line", borderColor: D.COLORS.warn, backgroundColor: D.COLORS.warn, yAxisID: "y1", tension: .25, pointRadius: 2, order: 1 }] },
        options: { scales: { y: { beginAtZero: true, grid: { color: D.COLORS.grid }, ticks: { callback: (v) => "$" + (v / 1000) + "k" } }, y1: { beginAtZero: true, position: "right", grid: { display: false }, title: { display: true, text: "days" } }, x: { grid: { display: false } } } } });
      $('[data-table="monthly"]').innerHTML = D.table([{ key: "month", label: "Month" }, { label: "Invoiced", num: true, render: (r) => money(r.invoiced) }, { label: "Collected", num: true, render: (r) => money(r.collected) }, { label: "Median days", num: true, render: (r) => r.median_lag ?? "–" }], d.monthly);
      const aging = Object.entries(d.unbilled_aging).map(([label, value]) => ({ label, value }));
      D.chart("c-aging", { type: "bar", data: { labels: aging.map((a) => a.label), datasets: [{ label: "Unbilled value (USD)", data: aging.map((a) => a.value), backgroundColor: aging.map((a, i) => i >= 2 ? D.COLORS.warn : D.COLORS.petrol) }] },
        options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, grid: { color: D.COLORS.grid }, ticks: { callback: (v) => "$" + (v / 1000) + "k" } }, y: { grid: { display: false } } } } });
      $('[data-table="aging"]').innerHTML = D.table([{ key: "label", label: "Age since acceptance" }, { label: "Value", num: true, render: (r) => money(r.value, 2) }], aging);
      D.bars($("[data-stages]"), Object.entries(d.stages).map(([label, count]) => ({ label, count })));
    } catch (err) { fail(kpis, err); }
  };

  /* ---------- ready to bill */
  const billing = async () => {
    const el = $("[data-billing]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      const d = await api(`${API}/work-orders?${qs({ stage: "Ready to bill", sort: "age", direction: "desc", page: state.billPage, size: 15 })}`);
      const drafts = S.get().drafts || {};
      el.innerHTML = D.table([
        { label: "Work order", render: (r) => `<button class="rowlink" type="button" data-wo="${esc(r.work_order_id)}">${esc(r.work_order_id)}</button>` },
        { key: "customer_name", label: "Customer" }, { key: "job_type", label: "Job type" },
        { label: "Accepted", render: (r) => date(r.acceptance_date) },
        { label: "Waiting", num: true, render: (r) => `${r.unbilled_age_days} d` },
        { label: "Amount", num: true, render: (r) => money(r.invoice_amount, 2) },
        { label: "Action", render: (r) => drafts[r.work_order_id] ? D.chip("Invoice draft created") : `<button class="btn btn--secondary btn--small" type="button" data-draft="${esc(r.work_order_id)}">Create invoice draft</button>` },
      ], d.items, { caption: "Accepted work not yet invoiced", empty: "Nothing waiting. Every accepted job has an invoice." });
      el.append(D.pager(d.total, d.page, d.size, (p) => { state.billPage = p; billing(); }));
      $$("[data-draft]", el).forEach((b) => b.addEventListener("click", () => {
        const s = S.get().drafts || {}; s[b.dataset.draft] = new Date().toISOString(); S.set("drafts", s); renderSession(); billing();
      }));
    } catch (err) { fail(el, err); }
  };

  /* ---------- unidentified receipts */
  const matching = async () => {
    const list = $("[data-lines]");
    try {
      const d = await api(`${API}/unidentified`);
      const matches = S.get().matches || {};
      $('[data-count="matching"]').textContent = num(d.total - Object.keys(matches).length);
      $("[data-lines-sub]").textContent = `${d.total} receipts without reference · ${Object.keys(matches).length} matched in this session`;
      list.innerHTML = d.items.map((l) => `<li><button type="button" aria-pressed="${state.line === l.bank_line_id}" data-line="${esc(l.bank_line_id)}">
        <strong>${esc(l.payer)}</strong><span class="num">${money(l.amount, 2)}</span>
        <span class="meta">${esc(l.bank_line_id)} · ${date(l.statement_date)} · “${esc(l.reference)}” ${matches[l.bank_line_id] ? "· matched to " + esc(matches[l.bank_line_id]) : ""}</span></button></li>`).join("");
      $$("[data-line]", list).forEach((b) => b.addEventListener("click", () => { state.line = b.dataset.line; $$("[data-line]", list).forEach((x) => x.setAttribute("aria-pressed", String(x === b))); candidates(); }));
    } catch (err) { fail(list, err); }
  };
  const candidates = async () => {
    const box = $("[data-candidates]"); box.innerHTML = '<p class="loading">Ranking open invoices…</p>';
    try {
      const d = await api(`${API}/unidentified/${encodeURIComponent(state.line)}/candidates`);
      const matched = (S.get().matches || {})[state.line];
      const head = `<p class="sub">${esc(d.line.bank_line_id)} · ${money(d.line.amount, 2)} from ${esc(d.line.payer)} on ${date(d.line.statement_date)}</p>`;
      if (!d.candidates.length) { box.innerHTML = head + '<div class="empty">No open invoice fits this receipt. Escalate to the customer for a remittance advice.</div>'; return; }
      box.innerHTML = head + d.candidates.map((c, i) => `<div class="cand"><strong>${esc(c.ar_invoice_id)} · ${esc(c.work_order_id)}</strong><span class="score">${Math.round(c.score * 100)}%</span>
        <p>${esc(c.reason)}. Invoice ${money(c.invoice_amount, 2)} dated ${date(c.invoice_date)}; difference ${money(c.difference, 2)}.</p>
        <div class="btn-row">${matched === c.ar_invoice_id ? D.chip("Matched in your session") : `<button class="btn ${i === 0 ? "btn--primary" : "btn--secondary"} btn--small" type="button" data-confirm="${esc(c.ar_invoice_id)}">Confirm match</button>`}
        <button class="btn btn--ghost btn--small" type="button" data-wo="${esc(c.work_order_id)}">Trace job</button></div></div>`).join("") +
        '<p class="sub">Score: exact amount 100%; invoice less 2% withholding on labour 90%; short up to USD 50 (bank charge) 80%; about half (partial payment) 55%; minus up to 20 points for older invoices.</p>';
      $$("[data-confirm]", box).forEach((b) => b.addEventListener("click", () => { const m = S.get().matches || {}; m[state.line] = b.dataset.confirm; S.set("matches", m); renderSession(); matching(); candidates(); }));
    } catch (err) { fail(box, err); }
  };

  /* ---------- exceptions */
  const DECISIONS = ["", "Accept bank charge (write off difference)", "Request balance from customer", "Withholding certificate received", "Escalate to finance manager"];
  const exceptions = async () => {
    const el = $("[data-exceptions]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      const d = await api(`${API}/work-orders?${qs({ stage: "Payment exception", sort: "completion_date", direction: "desc", page: state.excPage, size: 15 })}`);
      const dec = S.get().decisions || {};
      el.innerHTML = D.table([
        { label: "Invoice", render: (r) => `<button class="rowlink" type="button" data-wo="${esc(r.work_order_id)}">${esc(r.ar_invoice_id)}</button>` },
        { key: "customer_name", label: "Customer" }, { label: "Type", render: (r) => D.chip(r.match_status) },
        { label: "Invoiced", num: true, render: (r) => money(r.invoice_amount, 2) }, { label: "Received", num: true, render: (r) => money(r.payment_amount, 2) },
        { label: "Difference", num: true, render: (r) => money((r.difference_amount || 0) + (r.withholding_amount || 0), 2) },
        { label: "Decision", render: (r) => `<label class="sr-only" for="dec-${esc(r.work_order_id)}">Decision for ${esc(r.ar_invoice_id)}</label><select id="dec-${esc(r.work_order_id)}" data-decide="${esc(r.work_order_id)}">${DECISIONS.map((o) => `<option ${dec[r.work_order_id] === o ? "selected" : ""} value="${esc(o)}">${o ? esc(o) : "Choose…"}</option>`).join("")}</select>` },
      ], d.items, { caption: "Payment exceptions" });
      el.append(D.pager(d.total, d.page, d.size, (p) => { state.excPage = p; exceptions(); }));
      $$("[data-decide]", el).forEach((s) => s.addEventListener("change", () => { const m = S.get().decisions || {}; if (s.value) m[s.dataset.decide] = s.value; else delete m[s.dataset.decide]; S.set("decisions", m); renderSession(); }));
    } catch (err) { fail(el, err); }
  };

  /* ---------- all work orders */
  const all = async () => {
    const el = $("[data-all]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      const d = await api(`${API}/work-orders?${qs({ stage: $("[data-all-stage]").value, q: $("[data-all-q]").value.trim(), page: state.allPage, size: 20 })}`);
      el.innerHTML = D.table([
        { label: "Work order", render: (r) => `<button class="rowlink" type="button" data-wo="${esc(r.work_order_id)}">${esc(r.work_order_id)}</button>` },
        { key: "customer_name", label: "Customer" }, { key: "region", label: "Region" }, { key: "job_type", label: "Job type" },
        { label: "Completed", render: (r) => date(r.completion_date) }, { label: "Stage", render: (r) => D.chip(r.stage) },
        { label: "Amount", num: true, render: (r) => money(r.invoice_amount, 2) },
      ], d.items, { caption: "All work orders" });
      el.append(D.pager(d.total, d.page, d.size, (p) => { state.allPage = p; all(); }));
    } catch (err) { fail(el, err); }
  };

  /* ---------- trace dialog */
  const dlg = $("[data-dialog]");
  $("[data-close]").addEventListener("click", () => dlg.close());
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-wo]"); if (!b) return;
    const body = $("[data-dialog-body]"); body.innerHTML = '<p class="loading">Loading…</p>'; $("#dlg-title").textContent = b.dataset.wo; dlg.showModal();
    try {
      const r = await api(`${API}/work-orders/${encodeURIComponent(b.dataset.wo)}`);
      body.innerHTML = `<p>${D.chip(r.stage)} ${r.match_status ? D.chip(r.match_status) : ""}</p>
        <dl class="def"><dt>Customer</dt><dd>${esc(r.customer_name)} · ${esc(r.site_code)} (${esc(r.region)})</dd>
        <dt>Job</dt><dd>${esc(r.job_type)} on ${esc(r.asset_type)} ${esc(r.asset_code)} · technician ${esc(r.technician_id)}</dd>
        <dt>Evidence</dt><dd>${esc(r.evidence_status)} · coordinator: ${esc(r.coordinator_review)} · customer: ${esc(r.customer_acceptance)}</dd>
        <dt>Value</dt><dd class="num">${num(r.labour_hours, 1)} h × ${money(r.labour_rate)} + parts ${money(r.parts_cost, 2)} × 1.15 = ${money(r.invoice_amount, 2)}</dd>
        ${r.ar_invoice_id ? `<dt>Invoice</dt><dd>${esc(r.ar_invoice_id)} · due ${date(r.due_date)}</dd>` : ""}
        ${r.bank_line ? `<dt>Receipt</dt><dd>${esc(r.bank_line.bank_line_id)} · ${money(r.bank_line.amount, 2)} · ref “${esc(r.bank_line.reference)}”</dd>` : ""}
        ${r.unbilled_age_days != null ? `<dt>Waiting</dt><dd>${r.unbilled_age_days} days since acceptance</dd>` : ""}</dl>
        <h3 class="h3-size">Timeline</h3><ol class="timeline">${r.timeline.map((t) => `<li>${esc(t.label)}<span class="mono">${date(t.date)}</span></li>`).join("")}</ol>`;
    } catch (err) { body.innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; }
  });

  /* ---------- wiring */
  const loaders = { overview, billing, matching, exceptions, all };
  let current = "overview";
  const refresh = () => { overview(); matching(); if (current !== "overview" && current !== "matching") loaders[current](); };
  D.tabs((name) => { current = name; if (name !== "overview") loaders[name](); });
  $$("[data-filter]").forEach((s) => s.addEventListener("change", () => { state[s.dataset.filter] = s.value; state.allPage = state.billPage = state.excPage = 1; refresh(); }));
  let t; $("[data-all-q]").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { state.allPage = 1; all(); }, 250); });
  $("[data-all-stage]").addEventListener("change", () => { state.allPage = 1; all(); });
  $$("[data-export]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); location.href = `${API}/export.csv?${qs({ view: a.dataset.export })}`; }));
  $("[data-reset]").addEventListener("click", () => { S.clear(); state.line = null; $("[data-candidates]").innerHTML = '<p class="sub">Select a bank line.</p>'; renderSession(); refresh(); });

  api(`${API}/filters`).then((f) => {
    $("#f-region").insertAdjacentHTML("beforeend", f.regions.map((r) => `<option>${esc(r)}</option>`).join(""));
    $("#f-job").insertAdjacentHTML("beforeend", f.job_types.map((r) => `<option>${esc(r)}</option>`).join(""));
    $("[data-all-stage]").insertAdjacentHTML("beforeend", f.stages.map((r) => `<option>${esc(r)}</option>`).join(""));
  }).catch(() => {});
  renderSession(); overview(); matching();
})();
