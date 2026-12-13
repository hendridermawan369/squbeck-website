/* Work order to cash · reviewer's queue: jobs ready to invoice and payment exceptions, each traced from work order to
   evidence, invoice, payment and decision. Shares the session store with the manager views (drafts, decisions). */
(() => {
  "use strict";
  const { $, $$, api, esc, num, money, date } = window.SQB;
  const D = window.SQBDemo;
  if (!$("[data-app]") || !$("[data-queue]")) return;
  const API = "/api/v1/demos/work-to-cash", S = D.session("sqb-demo-wtc");
  const DECISIONS = ["Accept bank charge (write off difference)", "Request balance from customer", "Withholding certificate received", "Escalate to finance manager"];
  const st = { q: "ready", page: 1, sel: null, data: null };
  const drafts = () => S.get().drafts || {}, decisions = () => S.get().decisions || {};

  function tour(step) {
    const t = S.get().tour || {};
    if (step) { t[step] = true; S.set("tour", t); }
    $$("[data-tour] li").forEach((li) => li.classList.toggle("done", !!t[li.dataset.t]));
    const next = $$("[data-tour] li").find((li) => !t[li.dataset.t]);
    $$("[data-tour] li").forEach((li) => li.classList.toggle("next", li === next));
    $("[data-tour]").classList.toggle("is-done", !next);
  }

  function head(d) {
    const dr = Object.keys(drafts()).length, de = Object.keys(decisions()).length;
    $("[data-rv-date]").textContent = `${new Date(d.as_of + "T00:00:00").toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" })} · finance reviewer`;
    $("[data-rv-title]").textContent = `${num(Math.max(0, d.counts.ready - dr))} jobs to invoice, ${num(Math.max(0, d.counts.exceptions - de))} payments to classify`;
    $("[data-rv-sums]").innerHTML = `<div><span>Accepted, not invoiced</span><strong>${money(d.backlog.ready_value, 0)}</strong></div><div><span>Differences to explain</span><strong>${money(d.backlog.exceptions_value, 0)}</strong></div><div><span>Your session</span><strong>${dr} draft${dr === 1 ? "" : "s"} · ${de} decision${de === 1 ? "" : "s"}</strong></div>`;
    $('[data-qn="ready"]').textContent = num(d.counts.ready); $('[data-qn="exceptions"]').textContent = num(d.counts.exceptions);
    $("[data-rv-why]").textContent = `The data is synthetic. The fictional contractor was generated with a deliberate billing backlog: the median job has waited ${d.backlog.median_age_days} days since customer acceptance and ${d.backlog.over_90_days} jobs more than 90 days, so the queue has realistic work to clear and the ageing chart has a story. A pilot starts by measuring your own numbers on a sample of real jobs.`;
  }

  async function queue() {
    const q = st.q, d = await api(`${API}/review-queue?queue=${q}&page=${st.page}&size=20`);
    if (q !== st.q) return;  // the reviewer switched queues meanwhile
    st.data = d;
    head(d);
    const dr = drafts(), de = decisions();
    $("[data-q-cols]").innerHTML = st.q === "ready" ? "<span>Work order</span><span>Customer</span><span>Waiting</span><span>Amount</span>" : "<span>Invoice</span><span>Customer</span><span>Type</span><span>Difference</span>";
    $("[data-queue]").innerHTML = d.items.map((r) => {
      const done = st.q === "ready" ? dr[r.work_order_id] : de[r.work_order_id];
      const ageCls = r.age_days > 90 ? "age--old" : r.age_days > 14 ? "age--late" : "";
      return `<li><button type="button" class="qrow ${done ? "is-done" : ""}" data-qwo="${esc(r.work_order_id)}" aria-pressed="${r.work_order_id === st.sel}">
        ${st.q === "ready"
          ? `<span class="qrow__id">${esc(r.work_order_id)}</span><span class="qrow__who">${esc(r.customer_name)}<small>${esc(r.job_type)} · ${esc(r.region)}</small></span>
             <span class="qrow__age ${ageCls}"><i data-age="${Math.min(100, r.age_days / 4)}"></i>${r.age_days} d</span><span class="qrow__amt">${money(r.invoice_amount, 2)}${done ? "<small>drafted</small>" : ""}</span>`
          : `<span class="qrow__id">${esc(r.ar_invoice_id)}</span><span class="qrow__who">${esc(r.customer_name)}<small>${esc(r.region)}</small></span>
             <span class="qrow__type">${D.chip(r.match_status)}</span><span class="qrow__amt">${money(r.difference, 2)}${done ? "<small>decided</small>" : ""}</span>`}</button></li>`;
    }).join("") || '<li class="empty">Queue clear.</li>';
    $$("[data-queue] [data-age]").forEach((i) => (i.style.width = i.dataset.age + "%"));
    $("[data-queue-pager]").replaceChildren(D.pager(d.total, d.page, d.size, (p) => { st.page = p; queue(); }));
  }

  async function trace() {
    const box = $("[data-trace]");
    if (!st.sel) { box.innerHTML = '<div class="req__empty"><h2 id="h-trace">Trace a job</h2><p>Pick a line to follow it from work order to evidence, invoice, payment and decision.</p></div>'; return; }
    box.innerHTML = '<p class="loading">Tracing…</p>';
    const want = st.sel, r = await api(`${API}/work-orders/${encodeURIComponent(want)}`);
    if (want !== st.sel) return;  // a newer selection is already loading
    const item = st.data.items.find((x) => x.work_order_id === st.sel) || {};
    const dr = drafts()[r.work_order_id], de = decisions()[r.work_order_id];
    const inv = r.ar_invoice_id ? { s: "done", t: r.ar_invoice_id, d: date(r.invoice_date) } : dr ? { s: "done", t: "Draft created", d: "this session" } : { s: "todo", t: "Not invoiced", d: `${r.unbilled_age_days} days since acceptance` };
    const pay = r.payment_date ? { s: r.stage === "Payment exception" ? "warn" : "done", t: `${money(r.payment_amount, 2)} received`, d: date(r.payment_date) } : { s: "todo", t: "No receipt", d: r.due_date ? "due " + date(r.due_date) : "after invoicing" };
    const dec = r.stage === "Payment exception" ? (de ? { s: "done", t: de, d: "this session" } : { s: "warn", t: "Decision needed", d: r.match_status }) : r.stage === "Paid" ? { s: "done", t: "Closed", d: "matched" } : { s: "todo", t: "–", d: "" };
    const nodes = [["Work order", { s: "done", t: r.job_type, d: date(r.request_date) }], ["Evidence", { s: r.evidence_status === "Complete" ? "done" : "warn", t: `${r.evidence_status} · ${r.coordinator_review}`, d: date(r.completion_date) }],
      ["Acceptance", { s: r.acceptance_date ? "done" : "todo", t: r.customer_acceptance, d: r.acceptance_date ? date(r.acceptance_date) : "" }], ["Invoice", inv], ["Payment", pay], ["Decision", dec]];
    let action = "";
    if (r.stage === "Ready to bill") {
      action = dr ? `<div class="handoff handoff--done"><p><strong>Invoice draft created</strong> in this session. Export it from <em>Ready to bill</em> as an accounting-import CSV.</p><button class="btn btn--ghost btn--small" type="button" data-rv-undraft>Remove draft</button></div>`
        : `<p class="small">All three checks pass, so the job can be billed: ${num(r.labour_hours, 1)} h × ${money(r.labour_rate)} + parts ${money(r.parts_cost, 2)} × 1.15 = <strong>${money(r.invoice_amount, 2)}</strong>.</p>
           <div class="btn-row"><button class="btn btn--primary btn--small" type="button" data-rv-draft>Create invoice draft</button></div>`;
    } else if (r.stage === "Payment exception") {
      action = `<div class="suggest"><span>Suggested</span><strong>${esc(item.suggested || "")}</strong><p>${esc(item.why || "")}</p></div>
        <fieldset class="svc-pick"><legend>Your decision</legend>${DECISIONS.map((o) => `<label class="check"><input type="radio" name="rv-dec" value="${esc(o)}" ${(de || item.suggested) === o ? "checked" : ""}> ${esc(o)}</label>`).join("")}</fieldset>
        <div class="btn-row"><button class="btn btn--primary btn--small" type="button" data-rv-decide>${de ? "Change decision" : "Record decision"}</button>${de ? '<button class="btn btn--ghost btn--small" type="button" data-rv-undecide>Clear</button>' : ""}</div>`;
    }
    box.innerHTML = `<header class="trace__head"><div><h2 id="h-trace">${esc(r.work_order_id)} · ${esc(r.customer_name)}</h2><p>${esc(r.job_type)} on ${esc(r.asset_type)} ${esc(r.asset_code)} · ${esc(r.region)} · technician ${esc(r.technician_id)}</p></div>${D.chip(r.stage)}</header>
      <ol class="chain">${nodes.map(([l, n]) => `<li class="n-${n.s}"><span class="chain__dot" aria-hidden="true"></span><strong>${l}</strong><span>${esc(n.t)}</span><small>${esc(n.d)}</small></li>`).join("")}</ol>
      <dl class="def trace__def"><dt>Value</dt><dd>${money(r.invoice_amount, 2)}${r.ar_invoice_id ? ` · invoice ${esc(r.ar_invoice_id)}, due ${date(r.due_date)}` : ""}</dd>
        ${r.bank_line ? `<dt>Receipt</dt><dd>${esc(r.bank_line.bank_line_id)} · ${money(r.bank_line.amount, 2)} · reference “${esc(r.bank_line.reference || "none")}”</dd>` : ""}
        ${r.stage === "Payment exception" ? `<dt>Difference</dt><dd>${money((r.difference_amount || 0) + (r.withholding_amount || 0), 2)} · ${esc(r.match_status)}</dd>` : ""}</dl>
      <div class="req__act">${action}</div>`;
  }

  /* ---------- events */
  document.addEventListener("click", (e) => {
    const row = e.target.closest("[data-qwo]");
    if (row) {
      st.sel = row.dataset.qwo; $$("[data-qwo]").forEach((b) => b.setAttribute("aria-pressed", String(b === row)));
      tour(st.q === "ready" ? "open" : "exc"); trace();
      if (matchMedia("(max-width: 1100px)").matches) $("[data-trace]").scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    const setDraft = (on) => { const d = drafts(); if (on) d[st.sel] = new Date().toISOString(); else delete d[st.sel]; S.set("drafts", d); queue(); trace(); };
    if (e.target.closest("[data-rv-draft]")) { const id = st.sel; setDraft(true); tour("draft"); SQB.toast({ title: "Invoice draft created", body: `${id} · kept in this tab`, undo: () => { st.sel = id; setDraft(false); } }); return; }
    if (e.target.closest("[data-rv-undraft]")) { setDraft(false); return; }
    if (e.target.closest("[data-rv-decide]")) {
      const v = $('input[name="rv-dec"]:checked')?.value; if (!v) return;
      const m = decisions(); m[st.sel] = v; S.set("decisions", m); tour("decide"); queue(); trace(); SQB.toast({ title: "Decision recorded", body: v }); return;
    }
    if (e.target.closest("[data-rv-undecide]")) { const m = decisions(); delete m[st.sel]; S.set("decisions", m); queue(); trace(); }
  });
  $$("[data-q-tabs] button").forEach((b) => b.addEventListener("click", () => {
    $$("[data-q-tabs] button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); st.q = b.dataset.q; st.page = 1; st.sel = null;
    $("[data-queue]").innerHTML = '<li class="loading">Loading…</li>'; queue(); trace();
  }));
  $("[data-reset]").addEventListener("click", () => { st.sel = null; setTimeout(() => { tour(); queue(); trace(); }, 0); });
  SQBApp.onView((v) => { if (v === "review") { tour(); queue().catch((err) => ($("[data-queue]").innerHTML = `<li class="alert alert--error">${esc(err.message)}</li>`)); trace(); } });
})();
