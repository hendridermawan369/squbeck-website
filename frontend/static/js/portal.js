/* Client Portal: sign-in, invitation, and the workspace views that are not Studio (overview, monthly reports, support,
   team, API keys, subscription). Every call is authorised and tenant-filtered on the server. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, errorBox } = window.SQB;
  const meta = document.querySelector('meta[name="sqb-csrf"]');
  window.SQBPortal = { csrf: meta ? meta.content : "" };
  const H = () => ({ "X-CSRF-Token": window.SQBPortal.csrf });
  const write = (url, method, body) => api(url, { method, body: body === undefined ? undefined : JSON.stringify(body), headers: H() });
  const when = (iso) => (iso ? new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "–");
  const day = (iso) => (iso ? new Date(iso.length === 10 ? iso + "T00:00:00" : iso).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "–");

  /* ------------------------------------------------------------------ sign-in */
  const login = $("[data-portal-login]");
  if (login) {
    const out = $("[data-pl-result]");
    const ws = new URLSearchParams(location.search).get("workspace"); if (ws) login.workspace.value = ws;
    login.addEventListener("submit", async (e) => {
      e.preventDefault(); out.innerHTML = "";
      if (!login.checkValidity()) { out.innerHTML = errorBox({ message: "Enter your workspace ID, email and password." }); return; }
      const btn = $("button", login); btn.disabled = true;
      try { await api("/api/v1/portal/auth/login", { method: "POST", body: JSON.stringify({ workspace: login.workspace.value.trim(), email: login.email.value.trim(), password: login.password.value }) }); location.replace("/portal"); }
      catch (err) { out.innerHTML = errorBox(err); login.password.value = ""; login.password.focus(); btn.disabled = false; }
    });
    return;
  }
  const inv = $("[data-invite]");
  if (inv) {
    const token = inv.dataset.invite, form = $("[data-invite-form]"), out = $("[data-inv-result]");
    api(`/api/v1/portal/invite/${encodeURIComponent(token)}`).then((d) => {
      $("[data-inv-info]").textContent = `${d.organization} · workspace ${d.workspace} · ${d.email} (${d.role})`;
      form.name.value = d.name; form.hidden = false; form.password.focus();
      form.addEventListener("submit", async (e) => {
        e.preventDefault(); out.innerHTML = "";
        try {
          const r = await api("/api/v1/portal/invite/accept", { method: "POST", body: JSON.stringify({ token, name: form.name.value.trim(), password: form.password.value }) });
          form.hidden = true; out.innerHTML = `<div class="alert alert--ok">Password set. <a href="/portal/login?workspace=${encodeURIComponent(r.workspace)}">Sign in</a> with ${esc(r.email)}.</div>`;
        } catch (err) { out.innerHTML = errorBox(err); }
      });
    }).catch((err) => { $("[data-inv-info]").textContent = ""; out.innerHTML = errorBox(err); });
    return;
  }

  const root = $("[data-portal]"); if (!root) return;
  const D = window.SQBDemo, CH = window.SQBChart;
  let ME = null, TK = null, openTicket = null;
  const authFail = (err) => { if (err.status === 401) { location.replace("/portal/login"); return true; } return false; };
  const fail = (sel) => (err) => { if (!authFail(err)) $(sel).innerHTML = errorBox(err); };
  const tiles = (el, list) => (el.innerHTML = list.map(([l, v, s], i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(l)}</span><span class="tile__value">${esc(v)}</span><span class="tile__sub">${esc(s || "")}</span></div>`).join(""));

  async function me() {
    ME = await api("/api/v1/portal/me");
    const s = ME.subscription;
    $("[data-sub-chip]").outerHTML = `<span class="hide-sm" data-sub-chip>${D.chip(`${s.plan_name} · ${s.status}`)}</span>`;
    $("[data-banner]").innerHTML = s.status === "Suspended" ? '<div class="alert alert--warn">This workspace is read-only because the subscription is suspended. Support stays open: open a ticket to reinstate it.</div>'
      : s.status === "Past due" ? `<div class="alert alert--warn">Renewal was due on ${day(s.renews_on)}. Access continues during the grace period; the workspace becomes read-only after it.</div>`
      : s.status === "Trial" ? `<div class="alert alert--ok">Trial until ${day(s.renews_on)}.</div>` : "";
  }

  async function overview() {
    try {
      const d = await api("/api/v1/portal/overview"), s = d.subscription;
      tiles($("[data-ov-tiles]"), [["Subscription", s.status, `${s.plan_name}; ${s.status === "Trial" ? "trial ends" : "renews"} ${day(s.renews_on)}`], ["Seats", `${d.seats_used} of ${s.seats}`, "active people"],
        ["Open tickets", num(d.tickets.open), d.tickets.waiting_on_you ? `${d.tickets.waiting_on_you} waiting on you` : d.tickets.draft ? `${d.tickets.draft} draft(s) to submit` : "none waiting on you"],
        ["Saved", num(Object.values(d.views).reduce((a, x) => a + x, 0)), `${d.views.dashboard || 0} dashboards, ${d.views.report || 0} reports, ${d.views.workflow || 0} workflows`]]);
      $("[data-ov-tickets]").innerHTML = D.table([{ key: "reference", label: "Ticket" }, { key: "subject", label: "Subject" }, { label: "Status", render: (t) => D.chip(t.status) }],
        d.recent_tickets, { caption: "Recent tickets", empty: "No tickets yet." });
      $("[data-ov-plan]").innerHTML = `<p><strong>${esc(s.plan_name)}</strong></p><p class="small">${esc(s.summary)}</p>
        <div class="quote-line"><span>First response, P1 / P2 / P3</span><span>${s.support_hours.P1} / ${s.support_hours.P2} / ${s.support_hours.P3} business h</span></div>
        <div class="quote-line"><span>MCP access</span><span>${s.mcp ? "Included" : "Not in this plan"}</span></div><div class="quote-line"><span>Billing contact</span><span>${esc(s.billing_email || "–")}</span></div>`;
      $('[data-count="support"]').textContent = d.tickets.open + d.tickets.draft || "";
    } catch (err) { fail("[data-ov-tiles]")(err); }
  }

  async function monthly() {
    try {
      const d = await api("/api/v1/portal/reports");
      $("[data-rm-table]").innerHTML = D.table([{ key: "title", label: "Report" }, { key: "period", label: "Period" }, { label: "Version", num: true, render: (r) => num(r.version) },
        { label: "Status", render: (r) => D.chip(r.status) }, { label: "Approved", render: (r) => (r.approved_at ? `${day(r.approved_at)} · ${esc(r.reviewer || "")}` : "–") },
        { label: "Download", render: (r) => (r.status === "Approved" ? ["pdf", "xlsx", "pptx"].map((f) => `<a class="btn btn--ghost btn--small" href="/api/v1/portal/reports/${r.id}/download?format=${f}">${f.toUpperCase()}</a>`).join(" ") : '<span class="small muted">After approval</span>') }],
        d.items, { caption: "Monthly reports", empty: "No monthly reports yet. They appear here once a reporting schedule is set up for your organization." });
    } catch (err) { fail("[data-rm-table]")(err); }
  }

  /* ------------------------------------------------------------------ support */
  async function tickets() {
    try {
      TK = await api("/api/v1/portal/tickets");
      if (!$("#tk-cat").options.length) {
        $("#tk-cat").innerHTML = TK.categories.map((c) => `<option>${esc(c)}</option>`).join("");
        $("#tk-pri").innerHTML = Object.entries(TK.priorities).map(([k, v]) => `<option value="${k}" ${k === "P3" ? "selected" : ""}>${esc(v)} · first response within ${TK.support_hours[k]} business h</option>`).join("");
      }
      $("[data-tk-table]").innerHTML = D.table([{ label: "Ticket", render: (t) => `<button class="link-btn" type="button" data-tk="${t.id}">${esc(t.reference)}</button>` }, { key: "subject", label: "Subject" },
        { key: "priority", label: "Priority" }, { label: "Status", render: (t) => D.chip(t.status) }, { label: "First response due", render: (t) => (t.sla_due_at ? when(t.sla_due_at) : "–") },
        { label: "Response", render: (t) => (t.sla === "–" ? "–" : D.chip(t.sla)) }, { label: "From", render: (t) => esc(t.created_by) + (t.source === "mcp" ? ' <span class="small muted">(MCP)</span>' : "") }],
        TK.items, { caption: "Tickets", empty: "No tickets yet." });
      if (openTicket) thread(openTicket);
    } catch (err) { fail("[data-tk-table]")(err); }
  }
  async function thread(id) {
    openTicket = id;
    try {
      const t = await api(`/api/v1/portal/tickets/${id}`), box = $("[data-tk-thread]");
      box.hidden = false; $("[data-tk-title]").textContent = `${t.reference} · ${t.subject}`;
      $("[data-tk-msgs]").innerHTML = t.messages.map((m) => `<div class="msg msg--${m.kind}"><div class="msg__meta">${esc(m.author)} · ${when(m.at)}</div><p>${esc(m.body)}</p></div>`).join("");
      $("[data-tk-actions]").innerHTML = (t.status === "Draft" && ME.can.edit ? '<button class="btn btn--primary btn--small" type="button" data-tk-submit>Submit to SQUBECK</button>' : "") +
        (t.status !== "Closed" ? `<button class="btn btn--ghost btn--small" type="button" data-tk-close>${t.status === "Draft" ? "Discard draft" : "Close ticket"}</button>` : "");
      $("[data-tk-reply]").hidden = ["Closed", "Draft"].includes(t.status);
    } catch (err) { fail("[data-tk-msgs]")(err); }
  }
  $("[data-tk-form]").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target;
    if (!f.checkValidity()) { $("[data-tk-msg]").innerHTML = errorBox({ message: "Add a subject (4+ characters) and describe what happened (10+ characters)." }); return; }
    try {
      const t = await write("/api/v1/portal/tickets", "POST", { subject: f.subject.value.trim(), category: f.category.value, priority: f.priority.value, body: f.body.value.trim() });
      f.reset(); $("#tk-pri").value = "P3"; $("[data-tk-msg]").innerHTML = `<div class="alert alert--ok">${esc(t.reference)} sent. First response due ${when(t.sla_due_at)}.</div>`;
      openTicket = t.id; tickets(); overview();
    } catch (err) { fail("[data-tk-msg]")(err); }
  });
  $("[data-tk-reply]").addEventListener("submit", async (e) => {
    e.preventDefault(); const body = e.target.body.value.trim(); if (!body) return;
    try { await write(`/api/v1/portal/tickets/${openTicket}/messages`, "POST", { body }); e.target.reset(); tickets(); } catch (err) { SQB.toast({ title: "Reply not sent", body: err.message }); }
  });
  root.addEventListener("click", async (e) => {
    const b = e.target.closest("button"); if (!b) return;
    try {
      if (b.dataset.tk) thread(Number(b.dataset.tk));
      else if (b.hasAttribute("data-tk-submit")) { await write(`/api/v1/portal/tickets/${openTicket}/submit`, "POST"); SQB.toast({ title: "Ticket submitted" }); tickets(); overview(); }
      else if (b.hasAttribute("data-tk-close")) { const r = await write(`/api/v1/portal/tickets/${openTicket}/close`, "POST"); if (r.deleted) { openTicket = null; $("[data-tk-thread]").hidden = true; } tickets(); overview(); }
      else if (b.dataset.role !== undefined && b.dataset.uid) { await write(`/api/v1/portal/team/${b.dataset.uid}`, "PATCH", { active: b.dataset.role === "activate" }); team(); }
      else if (b.dataset.resend) { await write(`/api/v1/portal/team/${b.dataset.resend}/resend`, "POST"); SQB.toast({ title: "Invitation sent again" }); }
      else if (b.dataset.revoke) { await write(`/api/v1/portal/keys/${b.dataset.revoke}`, "DELETE"); SQB.toast({ title: "Key revoked" }); keys(); }
      else if (b.hasAttribute("data-signout")) { await write("/api/v1/portal/auth/logout", "POST"); location.replace("/portal/login"); }
    } catch (err) { if (!authFail(err)) SQB.toast({ title: "Not done", body: err.message }); }
  });

  /* ------------------------------------------------------------------ team, keys (owner) */
  async function team() {
    if (!$("[data-tm-table]")) return;
    try {
      const d = await api("/api/v1/portal/team");
      tiles($("[data-tm-tiles]"), [["Seats used", `${d.used} of ${d.seats}`, d.used >= d.seats ? "all seats in use" : `${d.seats - d.used} free`], ["Owners", num(d.items.filter((u) => u.role === "owner" && u.active).length), "at least one is required"],
        ["Invitations pending", num(d.items.filter((u) => u.invited).length), "links expire after 7 days"]]);
      $("[data-tm-table]").innerHTML = D.table([{ key: "name", label: "Name" }, { key: "email", label: "Email" },
        { label: "Role", render: (u) => `<select aria-label="Role for ${esc(u.name)}" data-role-of="${u.id}">${["owner", "manager", "viewer"].map((r) => `<option value="${r}" ${u.role === r ? "selected" : ""}>${r[0].toUpperCase() + r.slice(1)}</option>`).join("")}</select>` },
        { label: "Status", render: (u) => D.chip(!u.active ? "Inactive" : u.invited ? "Invited" : "Active") }, { label: "Last sign-in", render: (u) => when(u.last_login_at) },
        { label: "", render: (u) => (u.id === ME.user.id ? '<span class="small muted">You</span>' : `<span class="btn-row">${u.invited && u.active ? `<button class="btn btn--ghost btn--small" type="button" data-resend="${u.id}">Resend</button>` : ""}<button class="btn btn--ghost btn--small" type="button" data-uid="${u.id}" data-role="${u.active ? "deactivate" : "activate"}">${u.active ? "Deactivate" : "Activate"}</button></span>`) }],
        d.items, { caption: "Team" });
      $$("[data-role-of]").forEach((s) => s.addEventListener("change", async () => {
        try { await write(`/api/v1/portal/team/${s.dataset.roleOf}`, "PATCH", { role: s.value }); SQB.toast({ title: "Role changed" }); } catch (err) { SQB.toast({ title: "Not changed", body: err.message }); }
        team();
      }));
    } catch (err) { fail("[data-tm-table]")(err); }
  }
  $("[data-tm-form]")?.addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target;
    try { await write("/api/v1/portal/team", "POST", { name: f.name.value.trim(), email: f.email.value.trim(), role: f.role.value }); f.reset(); $("[data-tm-msg]").innerHTML = '<div class="alert alert--ok">Invitation sent.</div>'; team(); }
    catch (err) { fail("[data-tm-msg]")(err); }
  });
  async function keys() {
    if (!$("[data-ky-table]")) return;
    try {
      const d = await api("/api/v1/portal/keys");
      if (!$("[data-ky-scopes]").children.length) $("[data-ky-scopes]").innerHTML = Object.entries(d.scopes).map(([k, v]) => `<label class="choice"><input type="checkbox" name="scopes" value="${k}" ${k === "read" ? "checked disabled" : ""}><span><strong>${esc(k)}</strong><br><span class="small">${esc(v)}</span></span></label>`).join("");
      $("[data-ky-table]").innerHTML = D.table([{ key: "name", label: "Name" }, { label: "Key", render: (k) => `sqb_${esc(k.prefix)}_…` }, { label: "Permissions", render: (k) => esc(k.scopes.join(", ")) },
        { label: "Last used", render: (k) => when(k.last_used_at) }, { label: "Status", render: (k) => D.chip(k.revoked ? "Revoked" : "Active") },
        { label: "", render: (k) => (k.revoked ? "" : `<button class="btn btn--ghost btn--small" type="button" data-revoke="${k.id}">Revoke</button>`) }], d.items, { caption: "API keys", empty: "No keys yet." });
      $("[data-ky-howto]").innerHTML = d.enabled ? `<p class="small">Endpoint (Streamable HTTP, JSON responses):</p><div class="secret-box">${esc(d.endpoint)}</div>
        <p class="small">Send the key as <strong>Authorization: Bearer &lt;key&gt;</strong>. Tools: list_data_sources, query_data, list_saved_views, run_saved_view, list_reports, list_support_tickets, get_subscription, and draft_support_ticket with the tickets:draft permission. Nothing can be approved, changed or deleted through MCP.</p>`
        : '<div class="alert alert--warn">MCP access is not part of your current plan. Open a ticket to discuss it.</div>';
      $("[data-ky-form] button").disabled = !d.enabled;
    } catch (err) { fail("[data-ky-table]")(err); }
  }
  $("[data-ky-form]")?.addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target;
    try {
      const k = await write("/api/v1/portal/keys", "POST", { name: f.name.value.trim(), scopes: ["read", ...$$("input[name=scopes]:checked:not(:disabled)", f).map((i) => i.value)] });
      f.reset(); $("[data-ky-msg]").innerHTML = `<div class="alert alert--ok">Copy this key now; it will not be shown again.</div><div class="secret-box">${esc(k.key)}</div>`; keys();
    } catch (err) { fail("[data-ky-msg]")(err); }
  });

  async function subscription() {
    try {
      const d = await api("/api/v1/portal/subscription");
      tiles($("[data-sb-tiles]"), [["Status", d.status, d.read_only ? "read-only" : "full access"], ["Plan", d.plan_name, `${d.seats} seats`], [d.status === "Trial" ? "Trial ends" : "Renews on", day(d.renews_on), `started ${day(d.started_on)}`],
        ["Seats used", `${d.seats_used} of ${d.seats}`, ""]]);
      $("[data-sb-plans]").innerHTML = Object.entries(d.plans).map(([k, p]) => `<div class="quote-line"><span><strong>${esc(p.name)}</strong>${k === d.plan ? " " + D.chip("Current") : ""}<br><span class="small">${esc(p.summary)} Up to ${p.seats} seats; first response ${p.support.P1}/${p.support.P2}/${p.support.P3} business h; MCP ${p.mcp ? "included" : "not included"}.</span></span></div>`).join("") +
        '<p class="small muted">Prices are set per contract.</p>';
      $("[data-sb-events]").innerHTML = D.table([{ label: "When", render: (e) => when(e.at) }, { label: "Change", render: (e) => esc(e.action.replace(/_/g, " ")) }, { label: "Status", render: (e) => (e.to ? D.chip(e.to) : "–") }, { key: "actor", label: "By" }], d.events, { caption: "Subscription history" });
    } catch (err) { fail("[data-sb-tiles]")(err); }
  }

  const loaders = { overview, "reports-monthly": monthly, support: tickets, team, keys, subscription };
  const loaded = new Set();
  const ready = me().catch((err) => { authFail(err); throw err; });
  window.SQBApp.onView((v) => { if (loaders[v] && (!loaded.has(v) || v === "overview" || v === "support")) { loaded.add(v); ready.then(() => loaders[v]()); } });
})();
