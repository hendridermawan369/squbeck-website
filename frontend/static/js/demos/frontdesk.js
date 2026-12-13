/* Clinic front desk (schedule board → check-in → visit → bill → claim) and the pharmacy shelf view.
   Pricing, payer rules and FEFO order come from /api/v1/demos/clinic/*; the day's progress stays in this browser tab.
   Administrative workflow only: no diagnoses, notes or clinical advice. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, money, date } = window.SQB;
  const D = window.SQBDemo;
  if (!$("[data-app]") || !$("[data-board]")) return;
  const API = "/api/v1/demos/clinic", S = D.session("sqb-clinic-desk");
  const st = { day: null, sel: null, branch: S.get().branch || "Kemayoran Clinic" };
  const ST = ["Booked", "Checked in", "With provider", "Completed", "No-show"];
  const visits = () => S.get().visits || {};
  const v = (id) => visits()[id] || { state: "Booked" };
  const put = (id, rec) => { const all = visits(); all[id] = { ...v(id), ...rec }; S.set("visits", all); };
  const clock = () => S.get().clock ?? 8 * 60;                       // simulated minutes since midnight
  const tick = (m = 5) => S.set("clock", Math.min(clock() + m, 20 * 60 + 30));
  const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  const mins = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));
  const svc = (code) => st.day.providers.flatMap((p) => p.services).find((s) => s.service_code === code);
  const prov = (id) => st.day.providers.find((p) => p.provider_id === id);
  const cls = (s) => "s-" + s.toLowerCase().replace(/\s+/g, "-");

  /* ---------- board */
  function board() {
    const d = st.day, times = [...new Set(d.appointments.map((a) => a.time))].sort();
    const now = clock();
    const head = `<div class="board__corner" role="columnheader">Time</div>` + d.providers.map((p) => `<div class="board__prov" role="columnheader"><strong>${esc(p.provider_name)}</strong><small>${esc(p.role)}</small></div>`).join("");
    const rows = times.map((t) => {
      const past = mins(t) + 15 <= now;
      return `<div class="board__time ${past ? "is-past" : ""} ${mins(t) <= now && now < mins(t) + 15 ? "is-now" : ""}" role="rowheader">${t}</div>` + d.providers.map((p) => {
        const list = d.appointments.filter((a) => a.time === t && a.provider_id === p.provider_id);
        return `<div class="board__cell" role="gridcell">${list.map((a) => {
          const s = a.booked_status === "Cancelled" ? "Cancelled" : v(a.appointment_id).state;
          return `<button type="button" class="appt ${cls(s)}" data-appt="${esc(a.appointment_id)}" aria-pressed="${a.appointment_id === st.sel}" ${s === "Cancelled" ? "disabled" : ""}
            aria-label="${esc(`${t} ${a.patient_ref} with ${p.provider_name}, ${s}`)}"><span class="appt__top"><b>${esc(a.patient_ref)}</b><span class="pk pk--${esc(a.payer_kind.toLowerCase())}">${esc(a.payer_kind)}</span></span>
            <span class="appt__svc">${esc(svc(a.service)?.service_name || a.service)}${a.type !== "Booked" ? ` · ${esc(a.type)}` : ""}</span><span class="appt__st">${esc(s)}</span></button>`;
        }).join("")}</div>`;
      }).join("");
    }).join("");
    const el = $("[data-board]");
    el.style.setProperty("--cols", d.providers.length);
    el.innerHTML = head + rows;
  }

  function counts() {
    const ap = st.day.appointments.filter((a) => a.booked_status !== "Cancelled");
    const c = { Booked: 0, "Checked in": 0, "With provider": 0, Completed: 0, "No-show": 0 };
    ap.forEach((a) => (c[v(a.appointment_id).state] += 1));
    const claims = ap.filter((a) => v(a.appointment_id).claim?.sent).length;
    $("[data-fd-count]").innerHTML = [["Booked", c.Booked], ["Waiting", c["Checked in"]], ["With provider", c["With provider"]], ["Completed", c.Completed], ["No-show", c["No-show"]], ["Claims sent", claims]]
      .map(([l, n]) => `<li><strong>${n}</strong><span>${l}</span></li>`).join("") + `<li class="fd-clock"><strong>${hhmm(clock())}</strong><span>clinic clock</span></li>`;
    $('[data-count="desk"]').textContent = c["Checked in"] || "";
    // waiting room: checked-in patients by arrival
    const wait = ap.filter((a) => v(a.appointment_id).state === "Checked in").sort((a, b) => v(a.appointment_id).arrived - v(b.appointment_id).arrived);
    $("[data-waiting]").innerHTML = wait.length ? wait.map((a) => `<li><button class="linklike" type="button" data-appt="${esc(a.appointment_id)}">${esc(a.patient_ref)}</button>
      <span>${esc(prov(a.provider_id).provider_name)} · booked ${a.time}</span><span class="wait ${clock() - v(a.appointment_id).arrived > 20 ? "wait--long" : ""}">${clock() - v(a.appointment_id).arrived} min</span></li>`).join("")
      : '<li class="muted">Nobody waiting.</li>';
    const bills = ap.filter((a) => v(a.appointment_id).bill);
    $("[data-today-bills]").innerHTML = bills.length ? bills.map((a) => { const r = v(a.appointment_id), b = r.bill;
      return `<li><button class="linklike" type="button" data-appt="${esc(a.appointment_id)}">${esc(a.patient_ref)} · ${money(b.total, 2)}</button><span>${esc(b.payer)} · ${b.claim_needed ? (r.claim?.sent ? "claim sent" : "claim not sent yet") : "self-pay"}${b.patient_total ? ` · patient ${r.paid ? "paid" : "owes"} ${money(b.patient_total, 2)}` : ""}</span></li>`; }).join("")
      : '<li class="muted">Completed visits appear here.</li>';
  }

  /* ---------- selected visit */
  function visit() {
    const box = $("[data-visit]"), a = st.day?.appointments.find((x) => x.appointment_id === st.sel);
    if (!a) { box.innerHTML = '<h2 id="h-visit">Selected visit</h2><p class="small muted">Pick a booking on the board.</p>'; return; }
    const r = v(a.appointment_id), p = prov(a.provider_id);
    let body = "";
    if (r.state === "Booked") {
      body = `<div class="btn-row"><button class="btn btn--primary btn--small" type="button" data-do="checkin">Check in</button><button class="btn btn--secondary btn--small" type="button" data-do="noshow">Mark no-show</button></div>
        ${a.payer_kind !== "Self-pay" ? `<p class="small">Payer on the booking: <strong>${esc(a.payer)}</strong>. Ask for the card at check-in.</p>` : ""}`;
    } else if (r.state === "Checked in") {
      body = `<p class="small">Waiting since ${hhmm(r.arrived)} (${clock() - r.arrived} min).</p><div class="btn-row"><button class="btn btn--primary btn--small" type="button" data-do="start">Call in to ${esc(p.provider_name)}</button></div>`;
    } else if (r.state === "With provider") {
      const chosen = new Set(r.services || [a.service]);
      body = `<fieldset class="svc-pick"><legend>Services recorded by the provider</legend>${p.services.map((s) => `<label class="check"><input type="checkbox" value="${esc(s.service_code)}" ${chosen.has(s.service_code) ? "checked" : ""} data-svc> ${esc(s.service_name)} <span class="muted">${money(s.fee)}</span></label>`).join("")}</fieldset>
        <div class="btn-row"><button class="btn btn--primary btn--small" type="button" data-do="complete">Complete visit and bill</button></div>`;
    } else if (r.state === "No-show") {
      body = `<p class="small">Marked as no-show at ${hhmm(r.at)}. The slot is free for a walk-in.</p><button class="btn btn--ghost btn--small" type="button" data-do="undo-noshow">Undo</button>`;
    } else {
      const b = r.bill, docs = r.claim?.docs || {};
      const ready = b.required_documents.every((x) => docs[x]);
      body = `<table class="bill-lines"><caption class="sr-only">Bill</caption><thead><tr><th scope="col">Service</th><th scope="col" class="n">Fee</th><th scope="col">Paid by</th></tr></thead><tbody>
        ${b.lines.map((l) => `<tr><td>${esc(l.name)}${l.note ? `<small>${esc(l.note)}</small>` : ""}</td><td class="n">${money(l.fee, 2)}</td><td>${l.covered ? esc(b.payer_kind) : "Patient"}</td></tr>`).join("")}
        </tbody><tfoot><tr><th scope="row">Total</th><td class="n">${money(b.total, 2)}</td><td></td></tr></tfoot></table>
        <div class="split-line"><span>${esc(b.payer)}</span><strong>${money(b.payer_total, 2)}</strong></div><div class="split-line"><span>Patient at the counter</span><strong>${money(b.patient_total, 2)}</strong></div>
        ${b.patient_total ? (r.paid ? '<p class="small ok-line">Patient share paid.</p>' : '<button class="btn btn--secondary btn--small" type="button" data-do="paid">Record counter payment</button>') : ""}
        ${b.claim_needed ? (r.claim?.sent ? `<div class="handoff handoff--done"><p><strong>Claim ${esc(r.claim.ref)} sent</strong> to ${esc(b.payer)} at ${hhmm(r.claim.at)} with ${b.required_documents.length} document(s). Its status appears under Claims & billing.</p></div>`
          : `<fieldset class="svc-pick"><legend>Before the claim goes to ${esc(b.payer)}</legend>${b.required_documents.map((x) => `<label class="check"><input type="checkbox" data-doc="${esc(x)}" ${docs[x] ? "checked" : ""}> ${esc(x)}</label>`).join("")}</fieldset>
             <p class="small muted">These match the most common rejection reasons: eligibility, referral letters and missing signatures.</p>
             <button class="btn btn--primary btn--small" type="button" data-do="claim" ${ready ? "" : "disabled"}>Send claim</button>`) : '<p class="small muted">Self-pay visit: no claim needed.</p>'}`;
    }
    box.innerHTML = `<h2 id="h-visit">${esc(a.patient_ref)} <span class="appt__st ${cls(r.state)}">${esc(r.state)}</span></h2>
      <p class="small">${a.time} · ${esc(p.provider_name)} (${esc(p.role)}) · ${esc(a.type)} · ${esc(a.payer)}</p>
      <ol class="fd-steps">${ST.slice(0, 4).map((k, i) => `<li class="${ST.indexOf(r.state) >= i && r.state !== "No-show" ? "on" : ""}">${k}</li>`).join("")}<li class="${r.claim?.sent ? "on" : ""}">Claim sent</li></ol>${body}`;
  }

  async function act(what) {
    const a = st.day.appointments.find((x) => x.appointment_id === st.sel), id = a.appointment_id, before = { ...v(id) };
    if (what === "checkin") { tick(); put(id, { state: "Checked in", arrived: clock() }); }
    if (what === "noshow") { put(id, { state: "No-show", at: clock() }); }
    if (what === "undo-noshow") { put(id, { state: "Booked" }); }
    if (what === "start") { tick(10); put(id, { state: "With provider", started: clock() }); }
    if (what === "complete") {
      const codes = $$("[data-svc]:checked").map((x) => x.value);
      if (!codes.length) { SQB.toast({ title: "Pick at least one service" }); return; }
      try {
        const bill = await api(`${API}/desk/close-visit`, { method: "POST", body: JSON.stringify({ appointment_id: id, services: codes }) });
        tick(15); put(id, { state: "Completed", services: codes, bill, done: clock() });
      } catch (e) { SQB.toast({ title: "Could not bill", body: e.message }); return; }
    }
    if (what === "paid") put(id, { paid: true });
    if (what === "claim") { tick(); put(id, { claim: { ...v(id).claim, sent: true, at: clock(), ref: "CLM-" + id.slice(-5) + "-" + Date.now().toString(36).slice(-3).toUpperCase() } }); }
    render();
    const label = { checkin: "Checked in", noshow: "Marked no-show", start: "Called in", complete: "Visit completed and billed", paid: "Counter payment recorded", claim: "Claim sent", "undo-noshow": "No-show undone" }[what];
    SQB.toast({ title: label, body: a.patient_ref, undo: what === "undo-noshow" ? null : () => { const all = visits(); all[id] = before; S.set("visits", all); render(); } });
    if (what === "claim") $("[data-fd-guide]").classList.add("is-done");
  }

  function render() { board(); counts(); visit(); }

  async function load() {
    $("[data-board]").innerHTML = '<p class="loading">Loading the schedule…</p>';
    st.day = await api(`${API}/desk/day?branch=${encodeURIComponent(st.branch)}`);
    $("[data-fd-branch]").textContent = st.branch;
    $("[data-fix]").innerHTML = st.day.claims_to_fix.map((b) => `<li><strong>${esc(b.rejection_reason)}</strong><span>${esc(b.bill_id)} · ${date(b.visit_date)} · ${esc(b.payer)} · ${money(b.billed - (b.approved || 0), 2)} lost</span></li>`).join("") || '<li class="muted">Nothing to fix.</li>';
    render();
  }

  /* ---------- pharmacy shelf */
  const ph = { horizon: 90 };
  async function shelf() {
    const d = await api(`${API}/pharmacy/expiry-board?within_days=${ph.horizon}`), removed = S.get().removed || {};
    const t = d.totals;
    $("[data-ph-count]").innerHTML = [["Expired on shelf", money(t.expired_value, 2)], ["Expires ≤ 30 days", money(t.within_30_value, 2)], [`31–${ph.horizon} days`, money(t.within_window_value, 2)], ["Lots in quarantine", t.quarantine_lots]]
      .map(([l, n]) => `<li><strong>${n}</strong><span>${l}</span></li>`).join("");
    $("[data-shelf]").innerHTML = d.groups.map((g) => `<article class="shelf__item">
      <header><div><h3>${esc(g.name)}</h3><p>${esc(g.form)} · ${esc(g.storage)} storage · ${esc(g.vendor_name)}</p></div>
        <button class="btn btn--secondary btn--small" type="button" data-pick="${esc(g.sku)}">Pick FEFO</button></header>
      <ol class="lots">${g.lots.map((l) => { const gone = removed[l.lot_id];
        return `<li class="lot a-${esc(l.action.split(":")[0].toLowerCase().replace(/\s+/g, "-"))} ${gone ? "is-gone" : ""}"><span class="lot__rank" aria-label="Pick order">${l.fefo_rank}</span>
          <span class="lot__id">${esc(l.lot_id)}<small>bin ${esc(l.bin)}</small></span><span class="lot__exp">${date(l.expiry_date)}<small>${l.days_left < 0 ? `${-l.days_left} days ago` : `${l.days_left} days left`}</small></span>
          <span class="lot__qty">${num(l.quantity)}<small>units</small></span><span class="lot__act">${gone ? "Removed" : esc(l.action)}</span>
          ${l.action === "Remove from shelf" && !gone ? `<button class="btn btn--ghost btn--small" type="button" data-remove-lot="${esc(l.lot_id)}">Log removal</button>` : "<span></span>"}</li>`; }).join("")}</ol></article>`).join("");
  }
  async function po() {
    const d = await api(`${API}/pharmacy/reorder`, { method: "POST", body: JSON.stringify({ safety_days: 7, cover_days: 30, min_shelf_days: 30 }) });
    const lines = d.items.filter((r) => r.status === "Order now" && r.suggested > 0), pick = S.get().po || {};
    $('[data-count="pharmacy"]').textContent = lines.length || "";
    $("[data-po-list]").innerHTML = lines.map((r) => `<li><label class="check"><input type="checkbox" data-po="${esc(r.sku)}" data-val="${r.order_value}" ${pick[r.sku] ? "checked" : ""}>
      <span><strong>${esc(r.name)}</strong><small>${num(r.suggested)} units · ${esc(r.vendor_name)} · ${r.days_cover == null ? "no usage" : num(r.days_cover, 1) + " days of cover"} · lead ${r.lead_days} d</small></span></label><span class="po-val">${money(r.order_value, 2)}</span></li>`).join("") || '<li class="muted">Nothing below its reorder point.</li>';
    poFoot();
  }
  function poFoot() {
    const ticked = $$("[data-po]:checked"), total = ticked.reduce((s, x) => s + Number(x.dataset.val), 0), drafts = S.get().prs || [];
    $("[data-po-foot]").innerHTML = `<div class="split-line"><span>${ticked.length} line(s) selected</span><strong>${money(total, 2)}</strong></div>
      <button class="btn btn--primary btn--small" type="button" data-pr ${ticked.length ? "" : "disabled"}>Create purchase request draft</button>
      ${drafts.map((p) => `<p class="small ok-line">${esc(p.ref)} · ${p.lines} line(s) · ${money(p.value, 2)} · waiting for the buyer (demo, nothing is ordered)</p>`).join("")}`;
  }

  /* ---------- wiring */
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-appt]");
    if (b && st.day) { st.sel = b.dataset.appt; board(); visit(); if (matchMedia("(max-width: 1100px)").matches) $("[data-visit]").scrollIntoView({ behavior: "smooth", block: "start" }); return; }
    const d = e.target.closest("[data-do]"); if (d) { act(d.dataset.do); return; }
    const pk = e.target.closest("[data-pick]");
    if (pk) { const sel = $("[data-fe-sku]"); if (sel) sel.value = pk.dataset.pick; SQBApp.show("dispense", true); $("[data-fefo-form]")?.requestSubmit(); return; }
    const rl = e.target.closest("[data-remove-lot]");
    if (rl) { const r = S.get().removed || {}; r[rl.dataset.removeLot] = true; S.set("removed", r); shelf(); SQB.toast({ title: "Removal logged", body: `${rl.dataset.removeLot} moved to the destruction log (demo)` }); return; }
    if (e.target.closest("[data-pr]")) {
      const ticked = $$("[data-po]:checked");
      const pr = { ref: "PR-" + Date.now().toString(36).slice(-5).toUpperCase(), lines: ticked.length, value: ticked.reduce((s, x) => s + Number(x.dataset.val), 0) };
      S.set("prs", [pr, ...(S.get().prs || [])]); S.set("po", {}); po(); SQB.toast({ title: "Purchase request drafted", body: `${pr.ref} · ${pr.lines} line(s)` });
    }
  });
  document.addEventListener("change", (e) => {
    const doc = e.target.closest("[data-doc]");
    if (doc) { const r = v(st.sel), docs = { ...(r.claim?.docs || {}) }; docs[doc.dataset.doc] = doc.checked; put(st.sel, { claim: { ...(r.claim || {}), docs } }); visit(); return; }
    const p = e.target.closest("[data-po]");
    if (p) { const m = S.get().po || {}; if (p.checked) m[p.dataset.po] = true; else delete m[p.dataset.po]; S.set("po", m); poFoot(); }
  });
  $$("[data-ph-horizon] button").forEach((b) => b.addEventListener("click", () => {
    $$("[data-ph-horizon] button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); ph.horizon = Number(b.dataset.d); shelf();
  }));
  const branchSel = $("[data-branch]");
  branchSel.value = st.branch;
  branchSel.addEventListener("change", () => { st.branch = branchSel.value; S.set("branch", st.branch); st.sel = null; load(); });
  $("[data-reset]").addEventListener("click", () => { S.clear(); st.sel = null; $("[data-fd-guide]").classList.remove("is-done"); branchSel.value = st.branch = "Kemayoran Clinic"; load(); if (location.hash === "#pharmacy") { shelf(); po(); } });
  SQBApp.onView((name) => {
    branchSel.closest(".field").hidden = name !== "desk";
    if (name === "desk" && !st.day) load().catch((err) => ($("[data-board]").innerHTML = SQB.errorBox(err)));
    if (name === "pharmacy") { shelf().catch((err) => ($("[data-shelf]").innerHTML = SQB.errorBox(err))); po().catch(() => {}); }
  });
})();
