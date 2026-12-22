/* HRIS · HR desk: request inbox → verification checks → approval → audit trail.
   Checks and transition rules run on the server (/api/v1/demos/hr-desk/*). Workflow state and the audit trail stay in
   this browser tab (sessionStorage); nothing is stored or sent anywhere. */
(() => {
  "use strict";
  const { $, $$, api, esc, date } = window.SQB;
  const D = window.SQBDemo;
  if (!$("[data-app]") || !$("[data-inbox]")) return;
  const API = "/api/v1/demos/hr-desk", S = D.session("sqb-hr-desk");
  const st = { items: [], kind: "", q: "", sel: null, role: S.get().role || "HR administrator", asOf: null };
  const KIND = { leave: "Leave", overtime: "Overtime", claim: "Claim", change: "Data", duty: "Duty", reimb: "Benefit", loan: "Loan" };
  const usd = (n) => "USD " + Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const ICON = { pass: "✓", warn: "!", fail: "✕" };

  const flow = () => S.get().flow || {};                    // id -> {state, verified_by_role, events: []}
  const stateOf = (id) => flow()[id]?.state || "Submitted";
  const custom = () => S.get().custom || [];               // requests typed in the demo
  const all = () => [...custom(), ...st.items];
  const save = (id, rec) => { const f = flow(); f[id] = rec; S.set("flow", f); };

  function strip() {
    const items = all(), f = flow();
    const toVerify = items.filter((x) => stateOf(x.id) === "Submitted").length;
    const toApprove = items.filter((x) => stateOf(x.id) === "Verified").length;
    const overdue = items.filter((x) => stateOf(x.id) === "Submitted" && x.due === "Overdue").length;
    const blocked = items.filter((x) => stateOf(x.id) === "Submitted" && x.blocking).length;
    const done = Object.values(f).filter((r) => ["Approved", "Rejected", "Returned to employee"].includes(r.state)).length;
    $("[data-desk-strip]").innerHTML = [
      [toVerify, "to verify", "HR administrator", "verify"], [toApprove, "waiting approval", "HR manager", "approve"],
      [blocked, "with a failed check", "return or override", "fail"], [overdue, "past the 3-day target", "oldest first", "late"], [done, "closed in this session", "approved, rejected or returned", "done"]]
      .map(([n, l, s, k]) => `<li class="strip-${k}"><strong>${n}</strong><span>${l}</span><small>${esc(s)}</small></li>`).join("");
    $('[data-count="desk"]').textContent = toVerify || "";
    const who = st.role === "HR manager" ? `${toApprove} request${toApprove === 1 ? "" : "s"} wait for your approval` : `${toVerify} request${toVerify === 1 ? "" : "s"} wait for verification`;
    $("[data-desk-title]").textContent = who;
  }

  function list() {
    const q = st.q.toLowerCase();
    const rows = all().filter((x) => (!st.kind || x.kind === st.kind) && (!q || `${x.full_name} ${x.employee_id} ${x.type} ${x.id}`.toLowerCase().includes(q)));
    // the acting role sees its own work first
    const rank = (x) => { const s = stateOf(x.id); return st.role === "HR manager" ? (s === "Verified" ? 0 : s === "Submitted" ? 1 : 2) : (s === "Submitted" ? 0 : s === "Verified" ? 1 : 2); };
    rows.sort((a, b) => rank(a) - rank(b) || (a.submitted > b.submitted ? 1 : a.submitted < b.submitted ? -1 : 0));  // oldest first: the SLA is what matters
    const el = $("[data-inbox]");
    el.innerHTML = rows.length ? rows.map((x) => {
      const s = stateOf(x.id), fails = x.checks.filter((c) => c.result === "fail").length;
      return `<li><button type="button" class="inbox__item k-${x.kind} ${s !== "Submitted" ? "is-moved" : ""}" data-req-id="${esc(x.id)}" aria-pressed="${x.id === st.sel}">
        <span class="inbox__kind">${KIND[x.kind]}</span>
        <span class="inbox__who"><strong>${esc(x.full_name)}</strong><small>${esc(x.department)}</small></span>
        <span class="inbox__what">${esc(x.type)} · ${esc(x.summary)}</span>
        <span class="inbox__meta">${s === "Submitted" ? (fails ? `<span class="flag flag--fail">${fails} check${fails > 1 ? "s" : ""} failed</span>` : x.warnings ? `<span class="flag flag--warn">${x.warnings} to note</span>` : `<span class="flag flag--ok">Checks pass</span>`) : D.chip(s)}
          <span class="due ${x.due === "Overdue" && s === "Submitted" ? "due--late" : ""}">${s === "Submitted" ? esc(x.due) : ""}</span></span></button></li>`;
    }).join("") : '<li class="empty">Nothing matches. Clear the search or pick another type.</li>';
    const ob = st.older;
    $("[data-inbox-foot]").textContent = ob ? `Showing requests from the last 14 days. Older synthetic backlog not shown: ${ob.leave.toLocaleString("en-US")} leave, ${ob.overtime.toLocaleString("en-US")} overtime, ${ob.claims.toLocaleString("en-US")} claims.` : "";
  }

  function detail() {
    const box = $("[data-req]"), x = all().find((r) => r.id === st.sel);
    if (!x) { box.innerHTML = '<div class="req__empty"><h2 id="h-req">Pick a request</h2><p>Its checks, the decision buttons and the audit trail appear here.</p></div>'; return; }
    const rec = flow()[x.id] || { state: "Submitted", events: [] }, s = rec.state;
    const fails = x.checks.filter((c) => c.result === "fail");
    const steps = ["Submitted", "Verified", s === "Rejected" || s === "Returned to employee" ? s : "Approved"];
    const reached = (k) => steps.indexOf(k) <= steps.indexOf(s);
    let actions = "";
    if (s === "Submitted" && st.role === "HR administrator") {
      actions = `${fails.length ? `<div class="alert alert--warn">${fails.length} check${fails.length > 1 ? "s" : ""} failed. Return it to the employee, or write why you accept it anyway.</div>` : ""}
        <div class="field"><label for="req-note">${fails.length ? "Reason (needed to override or return)" : "Note for the audit trail (optional)"}</label><textarea id="req-note" rows="2" maxlength="400" data-note></textarea></div>
        <div class="btn-row"><button class="btn btn--primary btn--small" type="button" data-act="verify">${fails.length ? "Verify with override" : "Verify and send for approval"}</button>
          <button class="btn btn--secondary btn--small" type="button" data-act="return">Return to employee</button></div>`;
    } else if (s === "Verified" && st.role === "HR manager") {
      actions = `<div class="field"><label for="req-note">Reason (needed to reject)</label><textarea id="req-note" rows="2" maxlength="400" data-note></textarea></div>
        <div class="btn-row"><button class="btn btn--primary btn--small" type="button" data-act="approve">Approve</button>
          <button class="btn btn--secondary btn--small" type="button" data-act="reject">Reject</button><button class="btn btn--ghost btn--small" type="button" data-act="return">Return to employee</button></div>`;
    } else if (s === "Submitted" || s === "Verified") {
      const who = s === "Submitted" ? "HR administrator" : "HR manager";
      actions = `<div class="handoff"><p>Waiting for the <strong>${who}</strong>.</p><button class="btn btn--secondary btn--small" type="button" data-switch-role="${who}">Act as ${who}</button></div>`;
    } else {
      const outcome = s === "Approved" ? (x.kind === "leave" ? "Balance updated and the calendar blocked." : x.kind === "overtime" ? "Sent to this month's payroll input."
        : x.kind === "change" ? `${x.field} updated on the employee record from today; the old value stays in its history.`
        : x.kind === "duty" ? (x.stage === "Request" ? "Travel order issued; the advance goes to the next payroll run." : x.stage === "Declaration" ? "Trip settled against the advance in the next payroll." : "Trip cancelled; the advance is recovered in the next payroll.")
        : x.kind === "reimb" ? "Paid with the next payroll and taken off the employee's yearly balance."
        : x.kind === "loan" ? `Approved in this demo only. The proposed schedule is ${usd(x.schedule.installment)} a month from ${x.schedule.first_period} to ${x.schedule.last_period}; payroll and the loan register here do not change.`
        : "Queued for reimbursement with payroll.") : "The employee sees the reason in the portal.";
      actions = `<div class="handoff handoff--done"><p><strong>${esc(s)}.</strong> ${outcome}</p></div>`;
    }
    box.innerHTML = `<header class="req__head"><span class="avatar" aria-hidden="true">${esc(x.full_name.split(" ").map((w) => w[0]).slice(0, 2).join(""))}</span>
        <div><h2 id="h-req">${esc(x.full_name)}</h2><p>${esc(x.job_title)} · ${esc(x.department)} · ${esc(x.location)}</p></div>
        <button class="btn btn--ghost btn--small" type="button" data-emp="${esc(x.employee_id)}">Profile</button></header>
      <div class="req__what"><span class="inbox__kind k-${x.kind}">${KIND[x.kind]}</span><div><strong>${esc(x.type)}</strong><p>${esc(x.summary)}</p>
        <small>${esc(x.id)} · submitted ${date(x.submitted)} · ${esc(x.origin)}</small></div></div>
      ${x.balance ? `<div class="req__bal"><p><strong>${esc(x.plan)}</strong> · balance this year</p><table><thead><tr><th scope="col">Benefit</th><th scope="col">Limit</th><th scope="col">Used</th><th scope="col">Left</th></tr></thead><tbody>${x.balance.map((b) => `<tr class="${b.type === x.benefit ? "is-this" : ""}"><th scope="row">${esc(b.type)}</th>${b.covered ? `<td>${usd(b.limit)}</td><td>${usd(b.used)}</td><td>${usd(b.left)}</td>` : '<td colspan="3">Not in this plan</td>'}</tr>`).join("")}</tbody></table></div>` : ""}
      ${x.schedule ? `<div class="req__bal"><p><strong>Proposed repayment</strong> · ${x.schedule.months} installment(s) from ${esc(x.schedule.first_period)} to ${esc(x.schedule.last_period)}</p><table><thead><tr><th scope="col">Loan</th><th scope="col">Monthly</th><th scope="col">Outstanding</th></tr></thead><tbody><tr class="is-this"><th scope="row">This request · ${esc(x.loan_type)}</th><td>${usd(x.schedule.installment)}</td><td>${usd(x.principal)}</td></tr>${x.current_loans.map((l) => `<tr><th scope="row">${esc(l.loan_id)} · ${esc(l.type)}</th><td>${usd(l.monthly)}</td><td>${usd(l.outstanding)}</td></tr>`).join("")}</tbody></table></div>` : ""}
      <ol class="req__steps" aria-label="Status">${steps.map((k) => `<li class="${reached(k) ? "on" : ""} ${k === s ? "now" : ""}">${esc(k)}</li>`).join("")}</ol>
      <h3>Checks</h3>
      <ul class="checks">${x.checks.map((c) => `<li class="c-${c.result}"><span class="checks__i" aria-hidden="true">${ICON[c.result]}</span><div><strong>${esc(c.label)}</strong><span class="sr-only"> (${c.result})</span><p>${esc(c.detail)}</p></div></li>`).join("")}</ul>
      <div class="req__act" data-act-box>${actions}<div data-act-err></div></div>
      <h3>Audit trail</h3>
      <ol class="audit">${[{ at: x.submitted + "T08:00:00", actor: x.kind === "leave" || x.kind === "change" ? "Employee" : "System", action: "Submitted", note: x.origin }, ...rec.events].reverse()
        .map((e) => `<li><time datetime="${esc(e.at)}">${esc(e.at.length > 10 ? new Date(e.at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : date(e.at))}</time>
          <div><strong>${esc(e.action)}</strong> · ${esc(e.actor)}${e.note ? `<p>“${esc(e.note)}”</p>` : ""}</div></li>`).join("")}</ol>`;
  }

  async function act(action) {
    const x = all().find((r) => r.id === st.sel), rec = flow()[x.id] || { state: "Submitted", events: [] };
    const err = $("[data-act-err]"); err.innerHTML = "";
    try {
      const d = await api(`${API}/requests/${encodeURIComponent(x.id)}/action`, { method: "POST", body: JSON.stringify({
        action, state: rec.state, actor_role: st.role, verified_by_role: rec.verified_by_role || null, note: $("[data-note]")?.value || "", blocking: x.blocking,
        ...(x.request ? { request: x.request } : {}) }) });
      const before = JSON.parse(JSON.stringify(rec));
      save(x.id, { state: d.state, verified_by_role: action === "verify" ? st.role : rec.verified_by_role, events: [...rec.events, d.event] });
      SQB.toast({ title: d.event.action, body: `${x.full_name} · ${x.type}`, undo: () => { save(x.id, before); render(); } });
      render();
      guide(action);
    } catch (e2) { err.innerHTML = `<div class="alert alert--error" role="alert">${esc(e2.message)}</div>`; }
  }

  function guide(action) {
    const g = S.get().guide || {}; g[action] = true; S.set("guide", g);
    const done = ["return", "verify", "approve"].filter((k) => g[k]).length;
    $("[data-desk-guide]").classList.toggle("is-done", done === 3);
  }

  function render() { strip(); list(); detail(); }

  function setRole(r) {
    st.role = r; S.set("role", r);
    $$("[data-role] button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.r === r)));
    $("[data-role]")._place?.();
    $("[data-desk-date]").textContent = `${st.asOf ? new Date(st.asOf + "T00:00:00").toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : ""} · acting as ${r}`;
    render();
  }

  async function board() {
    const d = await api(`${API}/today`);
    $("[data-att-sub]").textContent = `${d.attendance_flag_count} employee(s) in ${d.period}: missing punches, unplanned absences or repeated late arrivals`;
    $("[data-att]").innerHTML = d.attendance_flags.length ? d.attendance_flags.map((f) => `<li><button class="linklike" type="button" data-emp="${esc(f.employee_id)}">${esc(f.full_name)}</button><span>${esc(f.reason)} · ${esc(f.department)}</span></li>`).join("")
      : '<li class="muted">No attendance issues this month.</li>';
    $("[data-moves]").innerHTML = d.movements.map((m) => `<li><span class="mv mv--${esc(m.kind.toLowerCase().replace(/\s+/g, "-"))}">${esc(m.kind)}</span><button class="linklike" type="button" data-emp="${esc(m.employee_id)}">${esc(m.full_name)}</button><span>${date(m.date)} · ${esc(m.detail)}</span></li>`).join("");
    $("[data-risk-n]").textContent = d.carryover_risk_count ? ` · ${d.carryover_risk_count} at risk` : "";
  }

  /* ---------- wiring */
  document.addEventListener("click", (e) => {
    const r = e.target.closest("[data-req-id]");
    if (r) { st.sel = r.dataset.reqId; list(); detail(); if (matchMedia("(max-width: 1100px)").matches) $("[data-req]").scrollIntoView({ behavior: "smooth", block: "start" }); return; }
    const a = e.target.closest("[data-act]"); if (a) { act(a.dataset.act); return; }
    const sw = e.target.closest("[data-switch-role]"); if (sw) { setRole(sw.dataset.switchRole); return; }
    const g = e.target.closest("[data-go-view]"); if (g) { SQBApp.show(g.dataset.goView, true); }
  });
  $$("[data-role] button").forEach((b) => b.addEventListener("click", () => setRole(b.dataset.r)));
  $$("[data-inbox-filter] button").forEach((b) => b.addEventListener("click", () => {
    $$("[data-inbox-filter] button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); st.kind = b.dataset.k; list();
  }));
  let t; $("[data-inbox-q]").addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { st.q = e.target.value.trim(); list(); }, 200); });

  /* new request typed by the visitor */
  const dlg = $("[data-new-dialog]"), form = $("[data-new-form]");
  $("[data-new-req]").addEventListener("click", async () => {
    if (!$("[data-nr-emp]").options.length) {
      const d = await api(`${API}/sample-employees`);
      $("[data-nr-emp]").innerHTML = d.items.map((x) => `<option value="${esc(x.employee_id)}">${esc(x.full_name)} · ${esc(x.department)} · ${x.available_days.toFixed(1)} leave days left</option>`).join("");
    }
    dlg.showModal();
  });
  $("[data-nr-close]").addEventListener("click", () => dlg.close());
  const LOAN_MAX = { "Employee advance": 5000, Transport: 3000, "Housing support": 6000 };
  $("#nr-lty")?.addEventListener("change", (e) => { $("#nr-lamt").max = LOAN_MAX[e.target.value]; });
  $("[data-nr-kind]").addEventListener("change", (e) => $$("[data-nr-for]").forEach((x) => (x.hidden = x.dataset.nrFor !== e.target.value)));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(form));
    const body = { employee_id: f.employee_id, kind: f.kind, document: !!f.document };
    if (f.kind === "leave") Object.assign(body, { leave_type: f.leave_type, days: Number(f.days) });
    if (f.kind === "overtime") Object.assign(body, { hours: Number(f.hours), day_type: f.day_type });
    if (f.kind === "claim") Object.assign(body, { category: f.category, amount: Number(f.amount) });
    if (f.kind === "change") Object.assign(body, { field: f.field });
    if (f.kind === "loan") Object.assign(body, { loan_type: f.loan_type, principal: Number(f.loan_amount), months: Number(f.loan_months) });
    if (f.kind === "reimb") Object.assign(body, { benefit: f.benefit, amount: Number(f.reimb_amount) });
    if (f.kind === "duty") Object.assign(body, { destination: f.destination, days: Number(f.duty_days), ...(f.advance ? { advance: Number(f.advance) } : {}) });
    try {
      const x = await api(`${API}/requests`, { method: "POST", body: JSON.stringify(body) });
      x.id = `${x.id}-${Date.now().toString(36).slice(-4).toUpperCase()}`; x.request = body;
      S.set("custom", [x, ...custom()]);
      dlg.close(); st.sel = x.id; st.kind = ""; $$("[data-inbox-filter] button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.k === "")));
      render();
      SQB.toast({ title: "Request submitted", body: `${x.type} for ${x.full_name}: ${x.blocking ? "a check failed" : "checks pass"}` });
    } catch (e2) { SQB.toast({ title: "Could not submit", body: e2.message }); }
  });

  $("[data-reset]").addEventListener("click", () => { S.clear(); st.sel = null; $("[data-desk-guide]").classList.remove("is-done"); setRole("HR administrator"); });

  SQBApp.onView((v) => { if (v === "desk" && !st.items.length) load(); });
  async function load() {
    try {
      const d = await api(`${API}/inbox`);
      st.items = d.items; st.older = d.older_backlog; st.asOf = d.as_of;
      setRole(st.role);
      board().catch(() => {});
    } catch (e) { $("[data-inbox]").innerHTML = `<li class="alert alert--error">${esc(e.message)}</li>`; }
  }
})();
