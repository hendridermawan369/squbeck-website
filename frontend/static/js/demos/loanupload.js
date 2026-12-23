/* HRIS · Loan Upload & Report (/api/v1/demos/hr-desk/loans/*).
   HR checks a CSV of loans approved outside the desk. The server checks every row against the loan policy and returns
   the schedule; rows that pass can be added to this tab's outstanding-balance report (sessionStorage). Nothing is stored
   on the server and nothing reaches payroll. */
(() => {
  "use strict";
  const { $, api, esc } = window.SQB;
  const box = $("[data-loan-upload]"); if (!box) return;
  const API = "/api/v1/demos/hr-desk/loans", KEY = "sqb-hr-loan-uploads", MAX_CHARS = 20000;
  const usd = (v) => "USD " + Number(v || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const st = { template: null, last: null, report: null };
  const saved = () => { try { return JSON.parse(sessionStorage.getItem(KEY) || "[]"); } catch (e) { return []; } };
  const save = (rows) => { try { sessionStorage.setItem(KEY, JSON.stringify(rows)); } catch (e) { /* storage off */ } };

  function result(r) {
    const head = `<p class="loan-up__sum"><strong>${r.ready} of ${r.rows.length} row(s) ready</strong>${r.rejected ? `, ${r.rejected} rejected` : ""}. Ready rows add ${usd(r.principal)} of principal and ${usd(r.monthly)} of monthly deductions.</p>`;
    const rows = r.rows.map((x) => `<tr class="${x.status === "ready" ? "" : "is-bad"}"><td>${x.line}</td><td>${esc(x.approval_ref || "–")}</td>
      <td>${esc(x.employee_id || "–")}${x.full_name ? `<br><span class="small muted">${esc(x.full_name)}</span>` : ""}</td><td>${esc(x.loan_type || "–")}</td>
      <td class="n">${x.principal != null ? usd(x.principal) : "–"}</td><td class="n">${x.installment != null ? `${usd(x.installment)}<br><span class="small muted">${esc(x.first_period)} to ${esc(x.last_period)}</span>` : "–"}</td>
      <td>${x.status === "ready" ? '<span class="loan-up__ok">Ready</span>' : `<span class="loan-up__bad">Rejected</span><ul class="loan-up__why">${x.problems.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>`}</td></tr>`).join("");
    const have = new Set(saved().map((x) => x.approval_ref));
    const fresh = r.rows.filter((x) => x.status === "ready" && !have.has(x.approval_ref));
    return `${head}<div class="table-wrap"><table class="data"><caption class="sr-only">Uploaded rows and their check</caption><thead><tr><th scope="col">Row</th><th scope="col">Reference</th><th scope="col">Employee</th><th scope="col">Type</th><th scope="col" class="n">Principal</th><th scope="col" class="n">Monthly</th><th scope="col">Result</th></tr></thead><tbody>${rows}</tbody></table></div>
      ${fresh.length ? `<div class="btn-row"><button class="btn btn--primary btn--small" type="button" data-loan-add>Add ${fresh.length} ready loan${fresh.length > 1 ? "s" : ""} to the report</button></div>` : r.ready ? '<p class="small muted">The ready rows are already in this tab\'s report.</p>' : ""}
      <p class="small muted">Rejected rows are not added. Fix them in the spreadsheet and check the file again.</p>`;
  }

  function report() {
    const base = st.report; if (!base) return;
    const up = saved();
    const rows = base.rows.map((r) => {
      const x = up.filter((u) => u.loan_type === r.loan_type);
      return { ...r, uploaded: x.length, uploaded_principal: x.reduce((a, u) => a + u.principal, 0), uploaded_monthly: x.reduce((a, u) => a + u.installment, 0) };
    });
    const sum = (k) => rows.reduce((a, r) => a + r[k], 0);
    $("[data-loan-report]").innerHTML = `<div class="table-wrap"><table class="data"><caption class="sr-only">Outstanding balance by loan type</caption>
      <thead><tr><th scope="col">Loan type</th><th scope="col" class="n">Active loans</th><th scope="col" class="n">Outstanding</th><th scope="col" class="n">Monthly deductions</th><th scope="col" class="n">Uploaded in this tab</th><th scope="col" class="n">Total after upload</th></tr></thead>
      <tbody>${rows.map((r) => `<tr><th scope="row">${esc(r.loan_type)}</th><td class="n">${r.loans}</td><td class="n">${usd(r.outstanding)}</td><td class="n">${usd(r.monthly)}</td><td class="n">${r.uploaded ? `${r.uploaded} · ${usd(r.uploaded_principal)}` : "–"}</td><td class="n">${usd(r.outstanding + r.uploaded_principal)}</td></tr>`).join("")}
      <tr class="is-total"><th scope="row">All types</th><td class="n">${sum("loans")}</td><td class="n">${usd(sum("outstanding"))}</td><td class="n">${usd(sum("monthly") + sum("uploaded_monthly"))}${up.length ? "<br><span class=\"small muted\">incl. uploaded</span>" : ""}</td><td class="n">${up.length ? `${up.length} · ${usd(sum("uploaded_principal"))}` : "–"}</td><td class="n"><strong>${usd(sum("outstanding") + sum("uploaded_principal"))}</strong></td></tr></tbody></table></div>
      <p class="small muted">${esc(base.note)}${up.length ? " Uploaded loans stay in this browser tab until Reset." : ""}</p>`;
    $("[data-loan-clear]").hidden = !up.length;
  }

  async function check() {
    const text = $("[data-loan-text]").value;
    const out = $("[data-loan-result]");
    if (!text.trim()) { out.innerHTML = '<p class="alert alert--error">Choose a CSV file or paste the rows first.</p>'; return; }
    if (text.length > MAX_CHARS) { out.innerHTML = `<p class="alert alert--error">The file is larger than ${MAX_CHARS.toLocaleString("en-US")} characters; split it into smaller uploads.</p>`; return; }
    out.innerHTML = '<p class="small muted">Checking the rows…</p>';
    try {
      // loans already added in this tab go with the file, so the server counts them as open loans (N3, N4) and as used references (U1)
      const existing = saved().map((x) => ({ approval_ref: x.approval_ref, employee_id: x.employee_id, loan_type: x.loan_type, installment: x.installment }));
      st.last = await api(`${API}/upload`, { method: "POST", body: JSON.stringify({ csv: text, existing }) });
      out.innerHTML = result(st.last);
    } catch (err) {
      const msg = Array.isArray(err.errors) ? err.errors.map((e) => e.msg || e).join(" ") : err.message;
      out.innerHTML = `<p class="alert alert--error">${esc(typeof msg === "string" ? msg : "The file could not be checked.")}</p>`;
    }
  }

  box.addEventListener("click", (e) => {
    if (e.target.closest("[data-loan-check]")) { check(); return; }
    if (e.target.closest("[data-loan-example]") && st.template) { $("[data-loan-text]").value = st.template.csv; $("[data-loan-file]").value = ""; check(); return; }
    if (e.target.closest("[data-loan-add]") && st.last) {
      const have = saved(), refs = new Set(have.map((x) => x.approval_ref));
      const add = st.last.rows.filter((x) => x.status === "ready" && !refs.has(x.approval_ref))
        .map((x) => ({ approval_ref: x.approval_ref, employee_id: x.employee_id, loan_type: x.loan_type, principal: x.principal, installment: x.installment, first_period: x.first_period }));
      save(have.concat(add)); report(); $("[data-loan-result]").innerHTML = result(st.last);
      SQB.toast?.({ title: `${add.length} loan${add.length > 1 ? "s" : ""} added to the report`, body: "Kept in this browser tab only." });
    }
  });
  $("[data-loan-file]").addEventListener("change", (e) => {
    const f = e.target.files && e.target.files[0]; if (!f) return;
    if (f.size > MAX_CHARS) { $("[data-loan-result]").innerHTML = `<p class="alert alert--error">${esc(f.name)} is larger than ${MAX_CHARS.toLocaleString("en-US")} bytes; split it into smaller uploads.</p>`; return; }
    const rd = new FileReader();
    rd.onload = () => { $("[data-loan-text]").value = String(rd.result || ""); check(); };
    rd.readAsText(f);
  });
  $("[data-loan-clear]").addEventListener("click", () => { save([]); report(); if (st.last) $("[data-loan-result]").innerHTML = result(st.last); });
  const reset = $("[data-reset]");
  if (reset) reset.addEventListener("click", () => { save([]); st.last = null; $("[data-loan-result]").innerHTML = ""; $("[data-loan-text]").value = ""; report(); });

  (async () => {
    try {
      [st.template, st.report] = await Promise.all([api(`${API}/upload-template`), api(`${API}/report`)]);
      $("[data-loan-cols]").textContent = `Columns: ${st.template.columns.join(", ")}. Loan types: ${st.template.policy.map((p) => p.type).join(", ")}.`;
      report();
    } catch (err) { $("[data-loan-report]").innerHTML = `<p class="alert alert--error">${esc(err.message)}</p>`; }
  })();
})();
