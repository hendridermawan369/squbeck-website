/* Work order to cash demo (app shell). Server: /api/v1/demos/work-to-cash/*. Reviewer actions live in sessionStorage only. */
(() => {
  "use strict";
  const { $, $$, api, esc, money, num, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("#v-billing")) return;
  const API = "/api/v1/demos/work-to-cash";
  const S = D.session("sqb-demo-wtc");
  const state = { region: "", job_type: "", window: 90, allPage: 1, billPage: 1, excPage: 1, line: null, summary: null };
  const qs = (extra = {}) => { const p = new URLSearchParams(); Object.entries({ region: state.region, job_type: state.job_type, ...extra }).forEach(([k, v]) => v !== "" && v != null && p.set(k, v)); return p.toString(); };
  const fail = (el, err) => { el.innerHTML = `<div class="alert alert--error" role="alert">${esc(err.message)}</div>`; };
  const usd = (v) => "$" + CH.fmtShort(v);
  const tile = (label, value, sub, cls = "", delta = "") => `<div class="tile ${cls}"><span class="tile__label">${esc(label)}</span><span class="tile__value">${value}</span><span class="tile__sub">${delta}${sub}</span></div>`;
  const month = (m) => new Date(m + "-01T00:00:00").toLocaleDateString("en-GB", { month: "short", year: "2-digit" });

  const renderSession = () => {
    const s = S.get(), drafts = Object.keys(s.drafts || {}).length, matches = Object.keys(s.matches || {}).length, decisions = Object.keys(s.decisions || {}).length;
    const box = $("[data-session]"); box.hidden = !(drafts || matches || decisions);
    box.innerHTML = `<strong>Your session:</strong> ${drafts} invoice draft(s), ${matches} receipt match(es), ${decisions} exception decision(s). Kept in this browser tab only.`;
    updateBell();
  };

  /* ---------- bell: open exceptions + unmatched receipts not yet handled in this session */
  let bellItems = [];
  const updateBell = () => {
    if (!state.summary) return;
    const s = S.get(), k = state.summary.kpis;
    const open = Math.max(0, k.exceptions_count - Object.keys(s.decisions || {}).length) + Math.max(0, k.unidentified_count - Object.keys(s.matches || {}).length);
    SQB.bell($("[data-bell]"), open);
    $('[data-count="receipts"]').textContent = Math.max(0, k.unidentified_count - Object.keys(s.matches || {}).length);
  };
  $("[data-bell]").addEventListener("click", async (e) => {
    const pop = $("[data-bell-pop]"), open = pop.hidden; pop.hidden = !open; e.currentTarget.setAttribute("aria-expanded", String(open));
    if (!open) return;
    pop.innerHTML = "<h3>Needs review</h3><p class='loading'>Loading…</p>";
    try {
      const d = await api(`${API}/work-orders?${qs({ stage: "Payment exception", page: 1, size: 5 })}`);
      bellItems = d.items;
      pop.innerHTML = "<h3>Payment exceptions</h3>" + d.items.map((r) => `<button class="item" type="button" data-go="exceptions">${esc(r.ar_invoice_id)} · ${esc(r.customer_name)}<small>${esc(r.match_status)} · difference ${money((r.difference_amount || 0) + (r.withholding_amount || 0), 2)}</small></button>`).join("") +
        `<h3>Receipts</h3><button class="item" type="button" data-go="receipts">${num(state.summary.kpis.unidentified_count)} receipts without reference<small>Open matching</small></button>`;
    } catch (err) { fail(pop, err); }
  });
  document.addEventListener("click", (e) => {
    const go = e.target.closest("[data-go]"); if (go) { $("[data-bell-pop]").hidden = true; SQBApp.show(go.dataset.go, true); }
    if (!e.target.closest("[data-bell-wrap]")) $("[data-bell-pop]").hidden = true;
  });

  /* ---------- overview */
  const overview = async () => {
    const tiles = $("[data-tiles]");
    try {
      const d = await api(`${API}/summary?${qs({ window: state.window })}`); state.summary = d;
      const k = d.kpis;
      $("[data-asof]").textContent = "Data as of " + date(d.as_of);
      $("[data-range]").textContent = `${month(d.monthly[0].month)} – ${month(d.monthly.at(-1).month)}`;
      tiles.innerHTML = [
        tile("Days from completion to invoice", k.median_days_completion_to_invoice == null ? "–" : num(k.median_days_completion_to_invoice) + " days", `median of ${num(k.invoices_in_window)} invoices, last ${state.window} days`, "tile--lime"),
        tile("Invoiced", money(k.invoiced_in_window), `collected ${money(k.collected_in_window)} in the same period`),
        tile("Approved, not invoiced", money(k.approved_unbilled_value), `${num(k.approved_unbilled_count)} jobs`, "", k.approved_unbilled_over_14d ? `<span class="delta delta--warn">${num(k.approved_unbilled_over_14d)} &gt; 14 days</span> ` : ""),
        tile("Open receivables", money(k.open_receivables_value), "past due", "", `<span class="delta delta--down">${money(k.overdue_receivables_value)}</span> `),
        tile("Payment exceptions", num(k.exceptions_count), `${money(k.exceptions_value, 2)} to classify`),
      ].join("");
      $('[data-count="billing"]').textContent = num(k.approved_unbilled_count);
      $('[data-count="exceptions"]').textContent = num(k.exceptions_count);
      const labels = d.monthly.map((m) => month(m.month));
      CH.bars($('[data-chart="monthly"]'), { label: "Monthly invoiced and collected amounts with median days to invoice", labels, format: usd,
        series: [{ name: "Invoiced", values: d.monthly.map((m) => m.invoiced), color: CH.C.lime }, { name: "Collected", values: d.monthly.map((m) => m.collected), color: CH.C.forest }],
        line: { name: "Median days to invoice", values: d.monthly.map((m) => m.median_lag), color: CH.C.warn, format: (v) => v + " days" } });
      $('[data-table="monthly"]').innerHTML = D.table([{ key: "month", label: "Month" }, { label: "Invoiced", num: true, render: (r) => money(r.invoiced) }, { label: "Collected", num: true, render: (r) => money(r.collected) }, { label: "Median days", num: true, render: (r) => r.median_lag ?? "–" }], d.monthly);
      const aging = Object.entries(d.unbilled_aging).map(([label, value], i) => ({ label, value, color: i >= 2 ? CH.C.warn : CH.C.forest }));
      CH.hbars($('[data-chart="aging"]'), { label: "Unbilled value by age bucket", items: aging, format: usd });
      $('[data-table="aging"]').innerHTML = D.table([{ key: "label", label: "Age since acceptance" }, { label: "Value", num: true, render: (r) => money(r.value, 2) }], aging);
      CH.hbars($('[data-chart="stages"]'), { label: "Work orders by stage", items: Object.entries(d.stages).map(([label, value]) => ({ label, value, color: /exception|unidentified/i.test(label) ? CH.C.bad : /ready|awaiting|rework/i.test(label) ? CH.C.warn : label === "Paid" ? CH.C.forest : CH.C.lime })), format: (v) => num(v) });
      const old = await api(`${API}/work-orders?${qs({ stage: "Ready to bill", sort: "age", direction: "desc", size: 5 })}`);
      $("[data-oldest]").innerHTML = D.table([{ label: "Work order", render: (r) => `<button class="rowlink" type="button" data-wo="${esc(r.work_order_id)}">${esc(r.work_order_id)}</button>` }, { key: "customer_name", label: "Customer" }, { label: "Waiting", num: true, render: (r) => r.unbilled_age_days + " d" }, { label: "Amount", num: true, render: (r) => money(r.invoice_amount, 2) }], old.items);
      updateBell();
    } catch (err) { fail(tiles, err); }
  };

  /* ---------- ready to bill: receipt-style cards with undo */
  const billing = async () => {
    const el = $("[data-billing]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      const d = await api(`${API}/work-orders?${qs({ stage: "Ready to bill", sort: "age", direction: "desc", page: state.billPage, size: 12 })}`);
      const drafts = S.get().drafts || {};
      const k = state.summary?.kpis;
      if (k) $("[data-bill-tiles]").innerHTML = tile("Waiting to be invoiced", money(k.approved_unbilled_value), `${num(k.approved_unbilled_count)} accepted jobs`, "tile--lime") + tile("Drafts created this session", num(Object.keys(drafts).length), "not sent anywhere");
      el.innerHTML = d.items.map((r) => `<article class="bill ${drafts[r.work_order_id] ? "is-done" : ""}">
        <div class="bill__top"><span class="bill__icon">${'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 2v20l3-2 3 2 3-2 3 2 3-2 1 .7V2l-3 2-3-2-3 2-3-2-3 2z"/></svg>'}</span>
          ${D.chip(drafts[r.work_order_id] ? "Invoice drafted" : r.unbilled_age_days > 14 ? `Waiting ${r.unbilled_age_days} days` : `Ready · ${r.unbilled_age_days} d`)}</div>
        <h3>${esc(r.customer_name)}</h3><span class="meta">${esc(r.work_order_id)} · ${esc(r.job_type)}</span><span class="meta">Accepted ${date(r.acceptance_date)} · ${esc(r.region)}</span>
        <div class="amt"><span>${money(r.invoice_amount, 2)}</span><button class="rowlink" type="button" data-wo="${esc(r.work_order_id)}" aria-label="Trace ${esc(r.work_order_id)}">›</button></div>
        ${drafts[r.work_order_id] ? `<button class="btn btn--secondary btn--small" type="button" data-undraft="${esc(r.work_order_id)}">Remove draft</button>` : `<button class="btn btn--lime btn--small" type="button" data-draft="${esc(r.work_order_id)}">Create invoice draft</button>`}
      </article>`).join("") || '<div class="empty">Nothing waiting. Every accepted job has an invoice.</div>';
      const pg = $("[data-billing-pager]"); pg.innerHTML = ""; pg.append(D.pager(d.total, d.page, d.size, (p) => { state.billPage = p; billing(); }));
      const exp = $("[data-invoice-export]"), n = Object.keys(drafts).length;
      exp.disabled = !n; exp.lastChild.textContent = n ? ` Export ${n} invoice draft${n > 1 ? "s" : ""}` : " Export invoice drafts";
      const set = (id, on) => { const s = S.get().drafts || {}; if (on) s[id] = new Date().toISOString(); else delete s[id]; S.set("drafts", s); renderSession(); billing(); };
      $$("[data-draft]", el).forEach((b) => b.addEventListener("click", () => { const id = b.dataset.draft; set(id, true); SQB.toast({ title: "Invoice draft created", body: `${id} · kept in this tab`, undo: () => set(id, false) }); }));
      $$("[data-undraft]", el).forEach((b) => b.addEventListener("click", () => set(b.dataset.undraft, false)));
    } catch (err) { fail(el, err); }
  };

  $("[data-invoice-export]").addEventListener("click", async () => {
    const ids = Object.keys(S.get().drafts || {});
    try {
      const res = await fetch(`${API}/invoice-export`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ work_order_ids: ids }) });
      if (!res.ok) throw new Error((await res.json()).detail);
      SQB.download(`squbeck-invoice-drafts.csv`, await res.blob());
      SQB.toast({ title: "Invoice drafts exported", body: `${ids.length} draft(s) in an accounting-import CSV. Nothing was posted.` });
    } catch (err) { SQB.toast({ title: "Export failed", body: err.message }); }
  });

  /* ---------- unidentified receipts with slide-to-confirm */
  const receipts = async () => {
    const list = $("[data-lines]");
    try {
      const d = await api(`${API}/unidentified`);
      const matches = S.get().matches || {};
      $("[data-lines-sub]").textContent = `${d.total} receipts${d.imported ? ` (${d.imported} imported from your bank file)` : ""} · ${Object.keys(matches).length} matched in this session`;
      list.innerHTML = d.items.map((l) => `<li><button type="button" aria-pressed="${state.line === l.bank_line_id}" data-line="${esc(l.bank_line_id)}">
        <strong>${esc(l.payer)}${l.source ? ' <span class="chip chip--info">Imported</span>' : ""}</strong><span class="num">${money(l.amount, 2)}</span>
        <span class="meta">${esc(l.bank_line_id)} · ${date(l.statement_date)} · “${esc(l.reference || "no reference")}” ${matches[l.bank_line_id] ? "· ✓ matched to " + esc(matches[l.bank_line_id]) : ""}</span></button></li>`).join("");
      $$("[data-line]", list).forEach((b) => b.addEventListener("click", () => { state.line = b.dataset.line; $$("[data-line]", list).forEach((x) => x.setAttribute("aria-pressed", String(x === b))); candidates(); }));
    } catch (err) { fail(list, err); }
  };
  const candidates = async () => {
    const box = $("[data-candidates]"); box.innerHTML = '<p class="loading">Ranking open invoices…</p>';
    try {
      const d = await api(`${API}/unidentified/${encodeURIComponent(state.line)}/candidates`);
      const matched = (S.get().matches || {})[state.line];
      const head = `<p class="sub">${esc(d.line.bank_line_id)} · ${money(d.line.amount, 2)} from ${esc(d.line.payer)} on ${date(d.line.statement_date)}</p>`;
      if (!d.candidates.length) { box.innerHTML = head + '<div class="empty">No open invoice fits this receipt. Ask the customer for a remittance advice.</div>'; return; }
      box.innerHTML = head + d.candidates.map((c, i) => `<div class="cand"><strong>${esc(c.ar_invoice_id)} · ${esc(c.work_order_id)}</strong><span class="score">${Math.round(c.score * 100)}%</span>
        <p>${esc(c.reason)}. Invoice ${money(c.invoice_amount, 2)} dated ${date(c.invoice_date)}; difference ${money(c.difference, 2)}.</p>
        <div class="btn-row">${matched === c.ar_invoice_id ? D.chip("Matched in your session") : i === 0 && !matched ? `<div data-slide="${esc(c.ar_invoice_id)}" class="slide-host"></div>` : `<button class="btn btn--secondary btn--small" type="button" data-confirm="${esc(c.ar_invoice_id)}">Match this instead</button>`}
        <button class="btn btn--ghost btn--small" type="button" data-wo="${esc(c.work_order_id)}">Trace job</button></div></div>`).join("") +
        '<p class="sub">Score: exact amount 100%; invoice less 2% withholding on labour 90%; short up to USD 50 (bank charge) 80%; about half (partial payment) 55%; minus up to 20 points for older invoices.</p>';
      const confirm = (inv) => { const m = S.get().matches || {}; m[state.line] = inv; S.set("matches", m); renderSession(); SQB.toast({ title: "Receipt matched", body: `${state.line} → ${inv}`, undo: () => { const x = S.get().matches || {}; delete x[state.line]; S.set("matches", x); renderSession(); receipts(); candidates(); } }); receipts(); setTimeout(candidates, 700); };
      $$("[data-slide]", box).forEach((h) => SQB.slideConfirm(h, "Slide to confirm match", () => confirm(h.dataset.slide)));
      $$("[data-confirm]", box).forEach((b) => b.addEventListener("click", () => confirm(b.dataset.confirm)));
    } catch (err) { fail(box, err); }
  };

  /* ---------- exceptions */
  const DECISIONS = ["", "Accept bank charge (write off difference)", "Request balance from customer", "Withholding certificate received", "Escalate to finance manager"];
  const exceptions = async () => {
    const el = $("[data-exceptions]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      if (state.summary) CH.hbars($('[data-chart="exc"]'), { label: "Payment exceptions by type", items: Object.entries(state.summary.exception_types).map(([label, value]) => ({ label, value, color: CH.C.bad })), format: (v) => num(v) });
      const d = await api(`${API}/work-orders?${qs({ stage: "Payment exception", sort: "completion_date", direction: "desc", page: state.excPage, size: 12 })}`);
      const dec = S.get().decisions || {};
      el.innerHTML = D.table([
        { label: "Invoice", render: (r) => `<button class="rowlink" type="button" data-wo="${esc(r.work_order_id)}">${esc(r.ar_invoice_id)}</button>` },
        { key: "customer_name", label: "Customer" }, { label: "Type", render: (r) => D.chip(r.match_status) },
        { label: "Invoiced", num: true, render: (r) => money(r.invoice_amount, 2) }, { label: "Received", num: true, render: (r) => money(r.payment_amount, 2) },
        { label: "Difference", num: true, render: (r) => money((r.difference_amount || 0) + (r.withholding_amount || 0), 2) },
        { label: "Decision", render: (r) => `<label class="sr-only" for="dec-${esc(r.work_order_id)}">Decision for ${esc(r.ar_invoice_id)}</label><select id="dec-${esc(r.work_order_id)}" data-decide="${esc(r.work_order_id)}">${DECISIONS.map((o) => `<option ${dec[r.work_order_id] === o ? "selected" : ""} value="${esc(o)}">${o ? esc(o) : "Choose…"}</option>`).join("")}</select>` },
      ], d.items, { caption: "Payment exceptions" });
      el.append(D.pager(d.total, d.page, d.size, (p) => { state.excPage = p; exceptions(); }));
      $$("[data-decide]", el).forEach((s) => s.addEventListener("change", () => {
        const m = S.get().decisions || {}, prev = m[s.dataset.decide];
        if (s.value) m[s.dataset.decide] = s.value; else delete m[s.dataset.decide];
        S.set("decisions", m); renderSession();
        if (s.value) SQB.toast({ title: "Decision recorded", body: s.value, undo: () => { const x = S.get().decisions || {}; if (prev) x[s.dataset.decide] = prev; else delete x[s.dataset.decide]; S.set("decisions", x); renderSession(); exceptions(); } });
      }));
    } catch (err) { fail(el, err); }
  };

  /* ---------- all work orders */
  const orders = async () => {
    const el = $("[data-all]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      const d = await api(`${API}/work-orders?${qs({ stage: $("[data-all-stage]").value, q: $("[data-all-q]").value.trim(), page: state.allPage, size: 20 })}`);
      el.innerHTML = D.table([
        { label: "Work order", render: (r) => `<button class="rowlink" type="button" data-wo="${esc(r.work_order_id)}">${esc(r.work_order_id)}</button>` },
        { key: "customer_name", label: "Customer" }, { key: "region", label: "Region" }, { key: "job_type", label: "Job type" },
        { label: "Completed", render: (r) => date(r.completion_date) }, { label: "Stage", render: (r) => D.chip(r.stage) },
        { label: "Amount", num: true, render: (r) => money(r.invoice_amount, 2) },
      ], d.items, { caption: "All work orders" });
      el.append(D.pager(d.total, d.page, d.size, (p) => { state.allPage = p; orders(); }));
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
  const loaders = { overview, billing, receipts, exceptions, orders };
  let current = "overview";
  SQBApp.onView((v) => { current = v; if (v !== "overview") loaders[v]?.(); });
  const refresh = () => { overview().then(() => { if (current !== "overview") loaders[current]?.(); }); };
  $$("[data-filter]").forEach((s) => s.addEventListener("change", () => { state[s.dataset.filter] = s.value; state.allPage = state.billPage = state.excPage = 1; refresh(); }));
  $$("[data-window] button").forEach((b) => b.addEventListener("click", () => { $$("[data-window] button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); state.window = Number(b.dataset.w); overview(); }));
  let t; $("[data-all-q]").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { state.allPage = 1; orders(); }, 250); });
  $("[data-all-stage]").addEventListener("change", () => { state.allPage = 1; orders(); });
  $$("[data-export]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); location.href = `${API}/export.csv?${qs({ view: a.dataset.export })}`; }));
  $("[data-reset]").addEventListener("click", () => { S.clear(); state.line = null; $("[data-candidates]").innerHTML = '<p class="sub">Select a bank line.</p>'; renderSession(); refresh(); SQB.toast({ title: "Demo reset", body: "Session decisions cleared." }); });

  api(`${API}/filters`).then((f) => {
    $("#f-region").insertAdjacentHTML("beforeend", f.regions.map((r) => `<option>${esc(r)}</option>`).join(""));
    $("#f-job").insertAdjacentHTML("beforeend", f.job_types.map((r) => `<option>${esc(r)}</option>`).join(""));
    $("[data-all-stage]").insertAdjacentHTML("beforeend", f.stages.map((r) => `<option>${esc(r)}</option>`).join(""));
  }).catch(() => {});
  renderSession();
  overview().then(() => { SQBApp.start(); receipts(); });
})();
