/* Training & Events hub. Sessions from /api/v1/demos/events; registrations and check-ins live in sessionStorage only. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-ev-list]")) return;
  const API = "/api/v1/demos/events", store = D.session("sqb-events");
  const st = { kind: "", q: "", items: [] };
  const regs = () => store.get().regs || [];
  const saveRegs = (r) => store.set("regs", r);
  const time = (iso) => iso.slice(11, 16);
  const mon = (iso) => new Date(iso).toLocaleDateString("en-GB", { month: "short" });
  const code = (id) => `${id}-${Math.random().toString(36).slice(2, 6).toUpperCase()}`;

  async function upcoming() {
    const p = new URLSearchParams({ when: "upcoming" }); if (st.kind) p.set("kind", st.kind); if (st.q) p.set("q", st.q);
    const d = await api(`${API}?${p}`); st.items = d.items;
    const kinds = $("[data-kinds]");
    if (!kinds.dataset.ready) {
      kinds.innerHTML = ["", ...d.kinds].map((k) => `<button type="button" aria-pressed="${k === "" ? "true" : "false"}" data-kind="${esc(k)}">${esc(k || "All")}</button>`).join("");
      kinds.dataset.ready = "1"; SQB.liquid(kinds);
      $$("[data-kind]", kinds).forEach((b) => b.addEventListener("click", () => { $$("[data-kind]", kinds).forEach((x) => x.setAttribute("aria-pressed", String(x === b))); st.kind = b.dataset.kind; upcoming(); }));
    }
    $("[data-ev-tiles]").innerHTML = d.tiles.map((t, i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(t.label)}</span><span class="tile__value">${esc(t.value)}</span><span class="tile__sub">${esc(t.sub)}</span></div>`).join("");
    const mine = new Set(regs().map((r) => r.event_id));
    $("[data-ev-list]").innerHTML = d.items.length ? d.items.map((e) => {
      const full = e.seats_left === 0;
      return `<article class="ev"><div class="ev__top"><div class="ev__date"><b>${e.starts_at.slice(8, 10)}</b><span>${mon(e.starts_at)}</span></div>
        <div><span class="chip">${esc(e.kind)}</span><h3>${esc(e.title)}</h3></div></div>
        <span class="meta">${time(e.starts_at)}–${time(e.ends_at)} · ${esc(e.venue)}</span><span class="meta">Host: ${esc(e.host_department)} · ${esc(e.facilitator)}</span>
        <div class="seats ${full ? "full" : ""}" role="img" aria-label="${e.fill_pct}% of seats taken"><i data-w="${Math.min(100, e.fill_pct)}"></i></div>
        <div class="row-between"><span class="meta">${full ? "Full — waitlist" : `${num(e.seats_left)} of ${num(e.capacity)} seats left`}</span>
        ${mine.has(e.event_id) ? D.chip("Registered") : `<button class="btn btn--secondary btn--small" type="button" data-reg="${esc(e.event_id)}">${full ? "Join waitlist" : "Register"}</button>`}</div></article>`;
    }).join("") : '<div class="empty">No sessions match these filters.</div>';
    $$("[data-w]").forEach((i) => (i.style.width = i.dataset.w + "%"));
    $('[data-count="upcoming"]').textContent = d.items.length;
  }

  async function past() {
    const d = await api(`${API}?when=past`);
    $("[data-ev-past]").innerHTML = D.table([{ label: "Date", render: (e) => date(e.starts_at.slice(0, 10)) }, { key: "title", label: "Session" }, { key: "kind", label: "Type" },
      { key: "registered", label: "Registered", num: true }, { key: "checked_in", label: "Checked in", num: true },
      { label: "Rate", num: true, render: (e) => Math.round(e.checked_in / (e.registered || 1) * 100) + "%" }], d.items.slice().reverse(), { caption: "Past sessions" });
    const by = {}; d.items.forEach((e) => { (by[e.kind] ||= [0, 0]); by[e.kind][0] += e.checked_in; by[e.kind][1] += e.registered; });
    CH.hbars($("[data-ev-chart]"), { label: "Attendance rate by type", items: Object.entries(by).map(([k, [a, r]]) => ({ label: k, value: Math.round(a / (r || 1) * 100), color: CH.C.forest })), format: (v) => v + "%" });
  }

  function mine() {
    const r = regs(); $('[data-count="mine"]').textContent = r.length || "";
    $("[data-ev-mine]").innerHTML = r.length ? r.map((x) => `<div class="card bill-card"><span class="ticket">${esc(x.code)}</span><strong>${esc(x.title)}</strong>
      <span class="meta">${date(x.starts_at.slice(0, 10))} · ${time(x.starts_at)} · ${esc(x.venue)}</span><span class="meta">${esc(x.name)}${x.dept ? " · " + esc(x.dept) : ""}</span>
      <div class="row-between">${D.chip(x.checked ? "Checked in" : x.waitlist ? "Waitlist" : "Registered")}${x.checked ? "" : `<button class="btn btn--ghost btn--small" type="button" data-cancel="${esc(x.code)}">Cancel</button>`}</div></div>`).join("")
      : '<div class="empty">No registrations yet. Pick a session under Upcoming sessions.</div>';
  }

  /* register */
  const dlg = $("[data-ev-dialog]"); let pending = null;
  $("[data-ev-close]").addEventListener("click", () => dlg.close());
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-reg]"); if (b) { pending = st.items.find((x) => x.event_id === b.dataset.reg); $("[data-ev-what]").textContent = `${pending.title} · ${date(pending.starts_at.slice(0, 10))} ${time(pending.starts_at)}`; dlg.showModal(); $("#ev-name").focus(); }
    const c = e.target.closest("[data-cancel]");
    if (c) {
      const before = regs(); saveRegs(before.filter((x) => x.code !== c.dataset.cancel)); mine(); upcoming();
      SQB.toast({ title: "Registration cancelled", body: c.dataset.cancel, undo: () => { saveRegs(before); mine(); upcoming(); } });
    }
  });
  $("[data-ev-form]").addEventListener("submit", (e) => {
    e.preventDefault(); if (!pending) return;
    const t = { code: code(pending.event_id), event_id: pending.event_id, title: pending.title, starts_at: pending.starts_at, venue: pending.venue, name: $("#ev-name").value.trim(), dept: $("#ev-dept").value.trim(), waitlist: pending.seats_left === 0, checked: false };
    saveRegs([t, ...regs()]); dlg.close(); e.target.reset(); upcoming(); mine();
    SQB.toast({ title: t.waitlist ? "Added to the waitlist" : "Registered", body: `Ticket ${t.code}` });
  });

  /* check-in desk */
  function checked() { const r = regs().filter((x) => x.checked); $("[data-ci-list]").innerHTML = D.table([{ key: "code", label: "Ticket" }, { key: "name", label: "Attendee" }, { key: "title", label: "Session" }], r, { empty: "Nobody checked in yet." }); }
  $("[data-ci-form]").addEventListener("submit", (e) => {
    e.preventDefault();
    const v = $("[data-ci-code]").value.trim().toUpperCase(), r = regs(), t = r.find((x) => x.code === v), out = $("[data-ci-result]");
    if (!t) out.innerHTML = '<div class="alert alert--error">Ticket not found. Check the code on the registration.</div>';
    else if (t.waitlist) out.innerHTML = '<div class="alert alert--warn">This ticket is on the waitlist. Confirm a free seat before admitting.</div>';
    else if (t.checked) out.innerHTML = `<div class="alert alert--warn">${esc(t.name)} was already checked in.</div>`;
    else { t.checked = true; saveRegs(r); out.innerHTML = `<div class="alert alert--ok">${esc(t.name)} checked in to ${esc(t.title)}.</div>`; $("[data-ci-code]").value = ""; checked(); mine(); }
  });

  let qt; $("[data-ev-q]").addEventListener("input", (e) => { clearTimeout(qt); qt = setTimeout(() => { st.q = e.target.value; upcoming(); }, 250); });
  $("[data-reset]").addEventListener("click", () => { store.clear(); $("[data-ci-result]").innerHTML = ""; upcoming(); mine(); checked(); SQB.toast({ title: "Demo reset", body: "Registrations and check-ins cleared." }); });
  SQBApp.onView((v) => { if (v === "past") past(); if (v === "mine") mine(); if (v === "checkin") checked(); });
  upcoming().then(() => { mine(); SQBApp.start(); }).catch((err) => { $("[data-ev-list]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
