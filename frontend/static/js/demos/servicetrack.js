/* ServiceTrack demo: calendar and assignments in sessionStorage; SLA clocks computed on the server (/api/v1/demos/servicetrack). */
(() => {
  "use strict";
  const { $, $$, api, esc, num, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-st-tiles]")) return;
  const API = "/api/v1/demos/servicetrack", store = D.session("sqb-servicetrack");
  const DEF = { start_hour: 8, end_hour: 17, saturday: true, p1_24x7: true, pauses_stop_clock: true, at_risk_pct: 75 };
  const cal = () => store.get().calendar || DEF;
  const body = () => JSON.stringify({ calendar: cal(), assignments: store.get().assign || {} });
  const when = (iso) => `${date(iso.slice(0, 10))} ${iso.slice(11, 16)}`;
  let last = null, current = null;
  const bar = (r) => `<div class="seats ${r.pct_used >= 100 ? "full" : ""}" role="img" aria-label="${r.pct_used}% of target used"><i data-w="${Math.min(100, r.pct_used)}"></i></div><span class="small muted">${num(r.pct_used, 0)}% · ${r.remaining_h >= 0 ? num(r.remaining_h, 1) + " h left" : num(-r.remaining_h, 1) + " h over"}</span>`;

  async function run() {
    last = await api(`${API}/run`, { method: "POST", body: body() });
    $("[data-st-tiles]").innerHTML = last.tiles.map((x, i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(x.label)}</span><span class="tile__value">${esc(x.value)}</span><span class="tile__sub">${x.tone === "warn" ? '<span class="delta delta--warn">review</span> ' : ""}${esc(x.sub)}</span></div>`).join("");
    $("[data-st-c0]").textContent = last.charts[0].title; $("[data-st-c1]").textContent = last.charts[1].title;
    CH.hbars($("[data-st-chart0]"), { label: last.charts[0].title, items: last.charts[0].items.map((x) => ({ ...x, color: x.value < 90 ? CH.C.warn : CH.C.forest })), format: (v) => v + "%" });
    CH.hbars($("[data-st-chart1]"), { label: last.charts[1].title, items: last.charts[1].items.map((x) => ({ ...x, color: x.label === "On track" ? CH.C.forest : CH.C.warn })) });
    $("[data-st-queue]").innerHTML = D.table([{ label: "Ticket", render: (r) => `${esc(r.ticket_id)}<br><span class="small muted">${esc(r.priority)} · ${esc(r.tier)}</span>` },
      { label: "Site / issue", render: (r) => `${esc(r.site)}<br><span class="small muted">${esc(r.title)} · ${esc(r.skill)} · ${when(r.created_at)}</span>` },
      { label: "Technician", render: (r) => (r.technician ? esc(r.technician) : D.chip("Unassigned")) + `<br>${D.chip(r.queue_status)}` },
      { label: "Resolution clock", render: bar }, { label: "SLA", render: (r) => D.chip(r.sla_state) + (r.escalation ? `<br><span class="small muted">${esc(r.escalation)}</span>` : "") }],
      last.open, { caption: "Open queue" });
    $$("[data-w]").forEach((i) => (i.style.width = i.dataset.w + "%"));
    const un = last.open.filter((r) => !r.technician_id);
    $('[data-count="dispatch"]').textContent = un.length || "";
    $('[data-count="queue"]').textContent = last.open.length;
    $("[data-dp-list]").innerHTML = un.length ? un.map((r) => `<li><button type="button" data-tk="${esc(r.ticket_id)}" aria-pressed="${current === r.ticket_id}"><strong>${esc(r.ticket_id)} · ${esc(r.priority)} · ${esc(r.title)}</strong>
      <span class="meta">${esc(r.site)} · ${esc(r.area)} · ${esc(r.skill)} · opened ${when(r.created_at)}</span>${bar(r)}</button></li>`).join("") : '<li class="empty">Everything is assigned.</li>';
    $$("[data-w]").forEach((i) => (i.style.width = i.dataset.w + "%"));
    $("[data-tc-table]").innerHTML = D.table([{ key: "technician_id", label: "ID" }, { key: "technician_name", label: "Name" }, { label: "Skills", render: (t) => esc(t.skills.replace(",", ", ")) },
      { key: "home_area", label: "Home area" }, { label: "Open jobs", num: true, render: (t) => (t.open >= 3 ? D.chip(String(t.open)) : t.open) }], last.technicians, { caption: "Technicians" });
    if (current) cands(current);
  }
  async function cands(id) {
    current = id; $$("[data-tk]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tk === id)));
    const box = $("[data-dp-cands]");
    try {
      const d = await api(`${API}/dispatch/${encodeURIComponent(id)}`, { method: "POST", body: body() });
      box.innerHTML = `<p class="small">${esc(d.ticket.title)} at ${esc(d.ticket.site)} (${esc(d.ticket.area)}), ${esc(d.ticket.priority)}, ${esc(d.ticket.tier)} contract.</p>` +
        d.candidates.map((c) => `<div class="cand"><div><strong>${esc(c.technician_name)}</strong> <span class="meta">${esc(c.technician_id)} · ${esc(c.reason)}</span></div><button class="btn btn--primary btn--small" type="button" data-assign="${esc(c.technician_id)}">Assign</button></div>`).join("");
    } catch (err) { box.innerHTML = SQB.errorBox(err); }
  }
  document.addEventListener("click", async (e) => {
    const t = e.target.closest("[data-tk]"); if (t) { cands(t.dataset.tk); return; }
    const a = e.target.closest("[data-assign]");
    if (a && current) {
      const before = { ...(store.get().assign || {}) }, id = current;
      store.set("assign", { ...before, [id]: a.dataset.assign }); current = null; $("[data-dp-cands]").innerHTML = '<p class="sub">Select a ticket.</p>';
      await run(); SQB.toast({ title: "Technician assigned", body: `${id} → ${a.dataset.assign}`, undo: async () => { store.set("assign", before); await run(); } });
    }
  });
  async function performance() {
    const d = await api(`${API}/history`, { method: "POST", body: body() });
    CH.hbars($("[data-pf-tier]"), { label: "SLA met by tier", items: d.by_tier.map((x) => ({ ...x, color: x.value < 90 ? CH.C.warn : CH.C.forest })), format: (v) => v + "%" });
    CH.hbars($("[data-pf-skill]"), { label: "Missed SLAs by skill", items: d.by_skill.map((x) => ({ ...x, color: CH.C.warn })) });
    $("[data-pf-table]").innerHTML = D.table([{ key: "ticket_id", label: "Ticket" }, { key: "priority", label: "P" }, { key: "tier", label: "Tier" }, { key: "skill", label: "Skill" },
      { label: "Opened", render: (r) => when(r.created_at) }, { label: "Response h", num: true, render: (r) => `${num(r.response_h, 1)} / ${num(r.response_target_h, 1)}` },
      { label: "Resolution h", num: true, render: (r) => `${num(r.resolution_h, 1)} / ${num(r.resolution_target_h, 1)}` }, { label: "Paused h", num: true, render: (r) => num(r.paused_h, 1) },
      { label: "SLA", render: (r) => D.chip(r.sla_state) }], d.items.slice(0, 120), { caption: "Resolved tickets" }) + '<p class="small muted">Latest 120 resolved tickets.</p>';
  }
  const form = $("[data-cal]");
  const fill = () => Object.entries(cal()).forEach(([k, v]) => { const el = form.elements[k]; if (!el) return; if (el.type === "checkbox") el.checked = v; else el.value = v; });
  form.addEventListener("submit", async (e) => {
    e.preventDefault(); const c = {};
    Object.keys(DEF).forEach((k) => { const el = form.elements[k]; c[k] = el.type === "checkbox" ? el.checked : Number(el.value); });
    const before = store.get().calendar; store.set("calendar", c);
    try { await run(); $("[data-msg]", form).innerHTML = '<div class="alert alert--ok">Clocks recalculated.</div>'; }
    catch (err) { store.set("calendar", before); $("[data-msg]", form).innerHTML = SQB.errorBox(err); }
  });
  $("[data-reset]").addEventListener("click", async () => { store.clear(); current = null; fill(); await run(); SQB.toast({ title: "Demo reset" }); });
  SQBApp.onView((v) => { if (v === "performance") performance(); });
  fill();
  run().then(() => SQBApp.start()).catch((err) => { $("[data-st-tiles]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
