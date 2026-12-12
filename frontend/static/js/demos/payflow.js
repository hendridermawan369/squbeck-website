/* PayFlow demo: policy and holds in sessionStorage, register recalculated on the server, maker-checker approval with a server signature. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, money } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-pf-tiles]")) return;
  const API = "/api/v1/demos/payflow", store = D.session("sqb-payflow");
  let defaults = null, last = null, page = 1;
  const policy = () => store.get().policy || defaults;
  const holds = () => store.get().holds || [];
  const body = (extra = {}) => JSON.stringify({ policy: policy(), holds: holds(), ...extra });
  const tiles = (el, list) => (el.innerHTML = list.map((x, i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(x.label)}</span><span class="tile__value">${esc(x.value)}</span><span class="tile__sub">${x.tone === "warn" ? '<span class="delta delta--warn">review</span> ' : ""}${esc(x.sub)}</span></div>`).join(""));
  const levelChip = (c) => `<span class="chip chip--${c[0] === "block" ? "bad" : c[0] === "warn" ? "warn" : "info"}">${esc(c[1])}</span>`;

  async function recalc() {
    last = await api(`${API}/run`, { method: "POST", body: body() });
    tiles($("[data-pf-tiles]"), last.tiles);
    $("[data-pf-c0]").textContent = last.charts[0].title; $("[data-pf-c1]").textContent = last.charts[1].title;
    CH.hbars($("[data-pf-chart0]"), { label: last.charts[0].title, items: last.charts[0].items.map((x) => ({ ...x, color: CH.C.forest })), format: (v) => "$" + CH.fmtShort(v) });
    CH.hbars($("[data-pf-chart1]"), { label: last.charts[1].title, items: last.charts[1].items.map((x) => ({ ...x, color: CH.C.warn })) });
    $('[data-count="checks"]').textContent = last.blocking || "";
    register(); checks(); journal(); approvalState();
  }
  function register() {
    const f = $("[data-rg-filter]").value, q = $("[data-rg-q]").value.toLowerCase();
    const rows = last.lines.filter((l) => (!q || `${l.employee_id} ${l.full_name}`.toLowerCase().includes(q)) &&
      (!f || (f === "checks" && l.checks.length) || (f === "prorated" && l.days_factor < 1) || (f === "held" && l.held)));
    const el = $("[data-rg-table]");
    el.innerHTML = D.table([{ label: "ID", render: (l) => `<button class="rowlink" type="button" data-slip-id="${esc(l.employee_id)}">${esc(l.employee_id)}</button>` }, { key: "full_name", label: "Name" },
      { key: "department", label: "Department" }, { label: "Base", num: true, render: (l) => num(l.base, 2) }, { label: "Allowances", num: true, render: (l) => num(l.transport + l.shift + l.meal, 2) },
      { label: "Overtime", num: true, render: (l) => num(l.overtime, 2) }, { label: "Gross", num: true, render: (l) => num(l.gross, 2) }, { label: "Deductions", num: true, render: (l) => num(l.social + l.tax + l.loan, 2) },
      { label: "Net", num: true, render: (l) => `<strong>${num(l.net, 2)}</strong>` }, { label: "Checks", render: (l) => l.checks.map(levelChip).join(" ") || "–" }],
      rows.slice((page - 1) * 15, page * 15), { caption: "Payroll register" });
    el.append(D.pager(rows.length, page, 15, (p) => { page = p; register(); }));
  }
  function checks() {
    const rows = last.lines.flatMap((l) => l.checks.map((c) => ({ ...l, level: c[0], text: c[1] }))).sort((a, b) => ["block", "warn", "info"].indexOf(a.level) - ["block", "warn", "info"].indexOf(b.level));
    $("[data-ck-table]").innerHTML = D.table([{ label: "Level", render: (r) => levelChip([r.level, { block: "Blocking", warn: "Review", info: "Info" }[r.level]]) }, { label: "Employee", render: (r) => `<button class="rowlink" type="button" data-slip-id="${esc(r.employee_id)}">${esc(r.employee_id)}</button> ${esc(r.full_name)}` },
      { key: "text", label: "Check" }, { label: "Net", num: true, render: (r) => num(r.net, 2) },
      { label: "", render: (r) => (/bank account/i.test(r.text) ? `<button class="btn btn--${r.held ? "ghost" : "secondary"} btn--small" type="button" data-hold="${esc(r.employee_id)}">${r.held ? "Release hold" : "Hold payment"}</button>` : "") }],
      rows, { empty: "No checks raised.", caption: "Checks" });
  }
  function journal() {
    const by = {};
    last.lines.forEach((l) => { const d = (by[l.department] ||= { gross: 0, net: 0, social: 0, tax: 0, loan: 0, n: 0 }); d.gross += l.gross; d.net += l.net; d.social += l.social; d.tax += l.tax; d.loan += l.loan; d.n++; });
    const rate = policy().employer_social_pct / 100;
    const rows = Object.entries(by).map(([k, v]) => ({ dept: k, ...v, employer: v.gross * rate, cost: v.gross * (1 + rate) })).sort((a, b) => b.cost - a.cost);
    const tot = rows.reduce((a, r) => ({ n: a.n + r.n, gross: a.gross + r.gross, employer: a.employer + r.employer, cost: a.cost + r.cost, net: a.net + r.net, social: a.social + r.social, tax: a.tax + r.tax, loan: a.loan + r.loan }), { n: 0, gross: 0, employer: 0, cost: 0, net: 0, social: 0, tax: 0, loan: 0 });
    $("[data-jn-table]").innerHTML = D.table([{ key: "dept", label: "Department" }, { label: "Employees", num: true, render: (r) => r.n }, { label: "Gross", num: true, render: (r) => num(r.gross, 2) },
      { label: "Employer social", num: true, render: (r) => num(r.employer, 2) }, { label: "Total cost", num: true, render: (r) => `<strong>${num(r.cost, 2)}</strong>` },
      { label: "Withheld (social + tax)", num: true, render: (r) => num(r.social + r.tax, 2) }, { label: "Loans recovered", num: true, render: (r) => num(r.loan, 2) }, { label: "Net payable", num: true, render: (r) => num(r.net, 2) }],
      [...rows, { dept: "Total", ...tot }], { caption: "Cost summary" });
  }

  /* approval */
  function approvalState() {
    const s = store.get(), sub = s.submitted, ok = sub && sub.fingerprint === last.fingerprint, approved = ok && s.token;
    $("[data-pf-state]").textContent = approved ? "Approved" : ok ? "Submitted" : sub ? "Changed after submission" : "Draft";
    $("[data-submit-msg]").innerHTML = sub ? (ok ? `<div class="alert alert--ok">Submitted by ${esc(sub.maker)} · register ${esc(sub.fingerprint.slice(0, 12))}</div>` : '<div class="alert alert--warn">The register changed after submission. Submit it again.</div>') : (last.blocking ? `<div class="alert alert--warn">${last.blocking} blocking check(s): resolve them under Checks first.</div>` : "");
    const slot = $("[data-approve-slot]");
    slot.innerHTML = "";
    if (ok && !approved) SQB.slideConfirm(slot, "Slide to approve payroll", approve);
    $("[data-approve-msg]").innerHTML = approved ? `<div class="alert alert--ok">Approved by ${esc(s.checker)}. Release is unlocked.</div>` : "";
    $("[data-bank]").disabled = $("[data-slips]").disabled = !approved;
    const t = last.totals;
    $("[data-recon]").innerHTML = `<div class="quote-line"><span>Register net pay</span><span>${money(t.net, 2)}</span></div><div class="quote-line"><span>Bank file total</span><span>${money(t.bank_total, 2)}</span></div>
      <div class="quote-line"><span>Held, paid outside the bank file</span><span>${money(t.held_total, 2)}</span></div>
      <p class="small ${Math.abs(t.net - t.bank_total - t.held_total) < 0.01 ? "" : "muted"}">${Math.abs(t.net - t.bank_total - t.held_total) < 0.01 ? "Reconciled: register = bank file + held payments." : "Difference: employees without bank details who are not held."}</p>`;
  }
  $("[data-submit]").addEventListener("click", () => {
    if (last.blocking) { approvalState(); return; }
    store.set("submitted", { maker: $("#ap-maker").value.trim(), fingerprint: last.fingerprint }); store.set("token", null); approvalState();
    SQB.toast({ title: "Submitted for approval", body: `Register ${last.fingerprint.slice(0, 12)}` });
  });
  async function approve() {
    const s = store.get();
    try {
      const r = await api(`${API}/approve`, { method: "POST", body: body({ maker: s.submitted.maker, checker: $("#ap-checker").value.trim() || "—", fingerprint: s.submitted.fingerprint }) });
      store.set("token", r.token); store.set("checker", $("#ap-checker").value.trim()); approvalState(); SQB.toast({ title: "Payroll approved", body: money(r.net, 2) });
    } catch (err) { approvalState(); $("[data-approve-msg]").innerHTML = SQB.errorBox(err); }
  }
  async function download(path, file) {
    const r = await fetch(`${API}/${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: body({ token: store.get().token }) });
    if (!r.ok) { const e = await r.json().catch(() => ({})); return SQB.toast({ title: "Not released", body: e.detail || "" }); }
    const url = URL.createObjectURL(await r.blob()), a = document.createElement("a");
    a.href = url; a.download = file; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000);
  }
  $("[data-bank]").addEventListener("click", () => download("bank-file.csv", "payflow-bank-file-2026-09.csv"));
  $("[data-slips]").addEventListener("click", () => download("payslips.pdf", "payflow-payslips-2026-09.pdf"));

  /* holds, payslip preview */
  const dlg = $("[data-slip]");
  $("[data-slip-close]").addEventListener("click", () => dlg.close());
  document.addEventListener("click", (e) => {
    const h = e.target.closest("[data-hold]");
    if (h) { const s = new Set(holds()); s.has(h.dataset.hold) ? s.delete(h.dataset.hold) : s.add(h.dataset.hold); store.set("holds", [...s]); recalc(); return; }
    const b = e.target.closest("[data-slip-id]"); if (!b) return;
    const l = last.lines.find((x) => x.employee_id === b.dataset.slipId);
    $("#slip-t").textContent = `${l.full_name} · September 2026`;
    const row = (k, v) => `<div class="quote-line"><span>${k}</span><span>${num(v, 2)}</span></div>`;
    $("[data-slip-body]").innerHTML = `<p class="sub">${esc(l.employee_id)} · ${esc(l.department)} · ${esc(l.site)} · grade ${esc(l.grade)} · paid-days factor ${(l.days_factor * 100).toFixed(1)}% · ${l.present_days} days present</p>
      <div class="pf-grid"><div><h3 class="h3-size">Earnings</h3>${row("Base pay", l.base)}${row("Transport", l.transport)}${row("Shift allowance", l.shift)}${row("Meal allowance", l.meal)}${row(`Overtime (${l.ot_hours} h)`, l.overtime)}${row("Gross", l.gross)}</div>
      <div><h3 class="h3-size">Deductions</h3>${row("Social security", l.social)}${row("Income tax", l.tax)}${row("Loan installment", l.loan)}<div class="quote-line"><span><strong>Net pay</strong></span><span class="quote-total">${money(l.net, 2)}</span></div>
      <p class="small muted">August net: ${l.previous_net == null ? "no payslip" : money(l.previous_net, 2)} · ${l.bank_account ? `${esc(l.bank_name)} ${esc(l.bank_account)}` : "no bank account on file"}</p></div></div>
      ${l.checks.length ? `<p>${l.checks.map(levelChip).join(" ")}</p>` : ""}<p class="small muted">Draft preview. The PDF payslip is released only after approval.</p>`;
    dlg.showModal();
  });

  /* policy form */
  const form = $("[data-policy]");
  const fill = () => Object.entries(policy()).forEach(([k, v]) => { if (form.elements[k]) form.elements[k].value = v; });
  form.addEventListener("submit", async (e) => {
    e.preventDefault(); const p = {};
    Object.keys(defaults).forEach((k) => { const el = form.elements[k]; p[k] = k === "proration" ? el.value : Number(el.value); });
    const before = store.get().policy; store.set("policy", p);
    try { await recalc(); $("[data-msg]", form).innerHTML = '<div class="alert alert--ok">Register recalculated with this policy.</div>'; }
    catch (err) { store.set("policy", before); $("[data-msg]", form).innerHTML = SQB.errorBox(err); }
  });
  $("[data-policy-reset]").addEventListener("click", async () => { store.set("policy", null); fill(); await recalc(); });
  ["[data-rg-filter]", "[data-rg-q]"].forEach((s) => $(s).addEventListener("input", () => { page = 1; register(); }));
  $("[data-reset]").addEventListener("click", async () => { store.clear(); fill(); await recalc(); SQB.toast({ title: "Demo reset" }); });
  api(`${API}/policy`).then(async (d) => { defaults = d.policy; fill(); await recalc(); SQBApp.start(); })
    .catch((err) => { $("[data-pf-tiles]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
