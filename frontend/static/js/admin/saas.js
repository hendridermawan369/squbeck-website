/* Admin: subscriptions and provisioning, support desk, health and tenant backups. The server authorises every call. */
(() => {
  "use strict";
  const { $, $$, api, esc, errorBox, num } = window.SQB;
  const D = window.SQBDemo;
  const root = $("[data-saas]"); if (!root) return;
  let csrf = "";
  const authFail = (err) => { if (err.status === 401) { location.replace("/admin/login"); return true; } return false; };
  const write = (url, method, body) => api(url, { method, body: body === undefined ? undefined : JSON.stringify(body), headers: { "X-CSRF-Token": csrf } });
  const when = (iso) => (iso ? new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "–");
  const day = (iso) => (iso ? new Date(iso.length === 10 ? iso + "T00:00:00" : iso).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "–");
  const fail = (box) => (err) => { if (!authFail(err)) box.innerHTML = errorBox(err); };
  const kpis = (el, list) => (el.innerHTML = list.map(([l, v, tone]) => `<div class="kpi ${tone ? "kpi--" + tone : ""}"><span class="kpi__label">${esc(l)}</span><span class="kpi__value">${esc(v)}</span></div>`).join(""));
  const LABEL = { activate: "Activate", renew: "Renew one term", suspend: "Suspend", reinstate: "Reinstate", cancel: "Cancel" };

  /* ------------------------------------------------------------------ subscriptions */
  async function subscriptions() {
    const st = { id: null, data: null };
    const load = async () => {
      const d = await api("/api/v1/admin/tenants"); st.data = d;
      if (!$("#pv-plan").options.length) {
        $("#pv-plan").innerHTML = Object.entries(d.plans).map(([k, p]) => `<option value="${k}" ${k === "standard" ? "selected" : ""}>${esc(p.name)} · ${p.seats} seats</option>`).join("");
        $("#pv-tz").innerHTML = d.timezones.map((t) => `<option>${t}</option>`).join(""); $("#pv-cur").innerHTML = d.currencies.map((c) => `<option>${c}</option>`).join("");
      }
      const by = (s) => d.items.filter((t) => t.status === s).length;
      kpis($("[data-sb-kpis]"), [["Workspaces", d.items.length], ["Active", by("Active")], ["Trial", by("Trial")], ["Past due", by("Past due"), by("Past due") ? "warn" : ""],
        ["Suspended", by("Suspended"), by("Suspended") ? "bad" : ""], ["Open tickets", d.items.reduce((a, t) => a + t.open_tickets, 0)]]);
      $("[data-tenants]").innerHTML = d.items.length ? `<ul class="list-select">${d.items.map((t) => `<li><button type="button" data-t="${t.id}" aria-pressed="${st.id === t.id}">
        <strong>${esc(t.name)}</strong>${D.chip(t.active ? t.status : "Inactive")}<span class="meta">${esc(t.slug)} · ${esc(t.plan_name || "no plan")} · ${t.seats_used}/${t.seats} seats · ${t.status === "Trial" ? "trial ends" : "renews"} ${day(t.renews_on)}${t.open_tickets ? ` · ${t.open_tickets} open ticket(s)` : ""}</span></button></li>`).join("")}</ul>`
        : '<div class="empty">No client workspaces yet. Provision the first one below.</div>';
      $$("[data-t]").forEach((b) => b.addEventListener("click", () => { st.id = Number(b.dataset.t); $$("[data-t]").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); detail(); }));
    };
    const detail = async () => {
      const box = $("[data-tenant]");
      try {
        const t = await api(`/api/v1/admin/tenants/${st.id}`);
        if (!t.plan) {
          box.innerHTML = `<p>${esc(t.name)} has no subscription yet (it was created as an organization only).</p><form class="form-row" data-trial-form><div class="field"><label for="sa-tplan">Plan</label>
            <select id="sa-tplan">${Object.entries(st.data.plans).map(([k, p]) => `<option value="${k}">${esc(p.name)}</option>`).join("")}</select></div>
            <div class="field"><span class="label-like" aria-hidden="true">&nbsp;</span><button class="btn btn--primary btn--small" type="submit">Start ${st.data.trial_days}-day trial</button></div></form><div data-sa-msg aria-live="polite"></div>`;
          $("[data-trial-form]", box).addEventListener("submit", async (e) => {
            e.preventDefault();
            try { await write(`/api/v1/admin/tenants/${t.id}/subscription`, "POST", { action: "start_trial", plan: $("#sa-tplan").value }); await load(); detail(); }
            catch (err) { fail($("[data-sa-msg]"))(err); }
          });
          return;
        }
        box.innerHTML = `<dl class="def"><dt>Status</dt><dd>${D.chip(t.status)} ${t.active ? "" : D.chip("Inactive")}</dd><dt>Plan</dt><dd>${esc(t.plan_name)} · ${t.seats_used}/${t.seats} seats</dd>
            <dt>${t.status === "Trial" ? "Trial ends" : "Renews"}</dt><dd>${day(t.renews_on)}</dd><dt>Billing</dt><dd>${esc(t.billing_email || "–")}</dd>
            <dt>Last export</dt><dd>${t.last_backup ? when(t.last_backup) : "never"}</dd></dl>
          <h3>Lifecycle</h3><div class="field"><label for="sa-reason">Reason <span class="muted">(required to suspend or cancel; kept in the history)</span></label><input id="sa-reason" type="text" maxlength="300"></div>
          <div class="btn-row">${t.actions.map((a) => `<button class="btn ${a === "cancel" || a === "suspend" ? "btn--ghost" : "btn--secondary"} btn--small" type="button" data-act="${a}">${LABEL[a]}</button>`).join("")}</div>
          <h3>Plan and seats</h3><form class="form-row" data-plan-form><div class="field"><label for="sa-plan">Plan</label><select id="sa-plan">${Object.entries(st.data.plans).map(([k, p]) => `<option value="${k}" ${k === t.plan ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select></div>
            <div class="field"><label for="sa-seats">Seats</label><input id="sa-seats" type="number" min="1" max="500" value="${t.seats}"></div><div class="field"><span class="label-like" aria-hidden="true">&nbsp;</span><button class="btn btn--secondary btn--small" type="submit">Change</button></div></form>
          <div data-sa-msg aria-live="polite"></div>
          <h3>People</h3>${D.table([{ key: "name", label: "Name" }, { key: "email", label: "Email" }, { key: "role", label: "Role" }, { label: "Status", render: (u) => D.chip(!u.active ? "Inactive" : u.invited ? "Invited" : "Active") },
            { label: "", render: (u) => (u.active ? `<button class="btn btn--ghost btn--small" type="button" data-reinvite="${u.id}">Send invitation</button>` : "") }], t.users, { caption: "People" })}
          <h3>History</h3>${D.table([{ label: "When", render: (e) => when(e.at) }, { label: "Change", render: (e) => esc(e.action.replace(/_/g, " ")) }, { label: "Status", render: (e) => (e.to ? `${esc(e.from || "–")} → ${esc(e.to)}` : "–") },
            { key: "actor", label: "By" }, { label: "Note", render: (e) => esc(e.detail?.reason || "") }], t.events, { caption: "Subscription history" })}`;
        $$("[data-act]", box).forEach((b) => b.addEventListener("click", async () => {
          try { await write(`/api/v1/admin/tenants/${t.id}/subscription`, "POST", { action: b.dataset.act, reason: $("#sa-reason").value.trim() || null }); SQB.toast({ title: `${LABEL[b.dataset.act]}: done` }); await load(); detail(); }
          catch (err) { fail($("[data-sa-msg]"))(err); }
        }));
        $("[data-plan-form]", box).addEventListener("submit", async (e) => {
          e.preventDefault();
          try { await write(`/api/v1/admin/tenants/${t.id}/subscription`, "POST", { action: "change_plan", plan: $("#sa-plan").value, seats: Number($("#sa-seats").value) }); SQB.toast({ title: "Plan updated" }); await load(); detail(); }
          catch (err) { fail($("[data-sa-msg]"))(err); }
        });
        $$("[data-reinvite]", box).forEach((b) => b.addEventListener("click", async () => {
          try { const r = await write(`/api/v1/admin/tenants/${t.id}/users/${b.dataset.reinvite}/invite`, "POST"); $("[data-sa-msg]").innerHTML = `<div class="alert alert--ok">Invitation emailed. Link (valid 7 days): <span class="small">${esc(r.invite_link)}</span></div>`; }
          catch (err) { fail($("[data-sa-msg]"))(err); }
        }));
      } catch (err) { fail(box)(err); }
    };
    $("[data-prov]").addEventListener("submit", async (e) => {
      e.preventDefault(); const f = e.target, out = $("[data-prov-msg]");
      if (!f.checkValidity()) { out.innerHTML = errorBox({ message: "Fill in the organization, a workspace ID (lowercase letters, digits, hyphens) and the owner." }); return; }
      const body = Object.fromEntries(new FormData(f)); if (!body.billing_email) delete body.billing_email;
      try {
        const r = await write("/api/v1/admin/tenants", "POST", body);
        out.innerHTML = `<div class="alert alert--ok">${esc(r.tenant.name)} provisioned (trial). Invitation emailed to the owner. Link (valid 7 days): <span class="small">${esc(r.invite_link)}</span></div>`;
        f.reset(); st.id = r.tenant.id; await load(); detail();
      } catch (err) { fail(out)(err); }
    });
    await load();
  }

  /* ------------------------------------------------------------------ support */
  async function support() {
    const st = { id: null };
    const load = async () => {
      const q = new URLSearchParams(); if ($("[data-sp-status]").value) q.set("status", $("[data-sp-status]").value); if ($("[data-sp-pri]").value) q.set("priority", $("[data-sp-pri]").value);
      const d = await api(`/api/v1/admin/support?${q}`);
      if ($("[data-sp-status]").options.length === 1) $("[data-sp-status]").insertAdjacentHTML("beforeend", d.statuses.map((s) => `<option>${s}</option>`).join(""));
      kpis($("[data-sp-kpis]"), [["In this view", d.items.length], ["Breached", d.counts.breached, d.counts.breached ? "bad" : ""], ["Due within 2 h", d.counts.due_soon, d.counts.due_soon ? "warn" : ""]]);
      $("[data-sp-list]").innerHTML = d.items.length ? `<ul class="list-select">${d.items.map((t) => `<li><button type="button" data-tid="${t.id}" aria-pressed="${st.id === t.id}">
        <strong>${esc(t.subject)}</strong>${D.chip(t.sla === "–" ? t.status : t.sla)}<span class="meta">${esc(t.reference)} · ${esc(t.organization)} · ${t.priority} · ${esc(t.status)} · due ${when(t.sla_due_at)}</span></button></li>`).join("")}</ul>`
        : '<div class="empty">No tickets in this view.</div>';
      $$("[data-tid]").forEach((b) => b.addEventListener("click", () => { st.id = Number(b.dataset.tid); $$("[data-tid]").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); detail(); }));
    };
    const detail = async () => {
      const box = $("[data-sp-detail]");
      try {
        const t = await api(`/api/v1/admin/support/${st.id}`);
        box.innerHTML = `<p><strong>${esc(t.reference)} · ${esc(t.subject)}</strong><br><span class="small">${esc(t.organization)} · ${esc(t.category)} · ${t.priority} · from ${esc(t.created_by)}</span></p>
          <dl class="def"><dt>Status</dt><dd>${D.chip(t.status)}</dd><dt>First response</dt><dd>${t.first_response_at ? when(t.first_response_at) : "not yet"} (due ${when(t.sla_due_at)})</dd><dt>Target</dt><dd>${D.chip(t.sla)}</dd></dl>
          <div class="thread">${t.messages.map((m) => `<div class="msg msg--${m.internal ? "internal" : m.kind}"><div class="msg__meta">${esc(m.author)}${m.internal ? " · internal note" : ""} · ${when(m.at)}</div><p>${esc(m.body)}</p></div>`).join("")}</div>
          <form class="stack-form" data-sp-reply><div class="field"><label for="sp-body">Reply</label><textarea id="sp-body" rows="4" maxlength="5000" required></textarea></div>
            <div class="form-row"><div class="field"><label for="sp-next">Then set status</label><select id="sp-next">${["Waiting on client", "In progress", "Resolved", "Closed", "Open"].map((s) => `<option>${s}</option>`).join("")}</select></div>
              <label class="check-inline"><input type="checkbox" id="sp-internal"> Internal note (not shown to the client)</label></div>
            <div class="btn-row"><button class="btn btn--primary btn--small" type="submit">Send</button></div><div data-sp-msg aria-live="polite"></div></form>`;
        $("[data-sp-reply]").addEventListener("submit", async (e) => {
          e.preventDefault(); const body = $("#sp-body").value.trim(); if (!body) return;
          try { await write(`/api/v1/admin/support/${t.id}/messages`, "POST", { body, internal: $("#sp-internal").checked, status: $("#sp-next").value }); SQB.toast({ title: "Sent" }); await load(); detail(); }
          catch (err) { fail($("[data-sp-msg]"))(err); }
        });
      } catch (err) { fail(box)(err); }
    };
    $("[data-sp-status]").addEventListener("change", load); $("[data-sp-pri]").addEventListener("change", load);
    await load();
  }

  /* ------------------------------------------------------------------ health + backups */
  async function health() {
    const run = async () => {
      try {
        const h = await api("/api/v1/admin/health");
        $("[data-hc-status]").innerHTML = `<div class="alert ${h.status === "ok" ? "alert--ok" : h.status === "warn" ? "alert--warn" : "alert--error"}">Overall: <strong>${h.status === "ok" ? "healthy" : h.status === "warn" ? "needs attention" : "problem"}</strong> · checked ${when(h.checked_at)} · environment ${esc(h.environment)}</div>`;
        $("[data-hc-checks]").innerHTML = h.checks.map((c) => `<div class="health-card"><h3><span class="status-dot status-dot--${c.state}" aria-hidden="true"></span>${esc(c.check)}</h3><strong>${esc(c.value)}</strong><p class="small muted">${esc(c.detail)}</p><span class="sr-only">State: ${c.state}</span></div>`).join("");
        $("[data-hc-errors]").innerHTML = D.table([{ label: "When", render: (e) => when(e.at) }, { key: "path", label: "Path" }, { label: "Error", render: (e) => esc(`${e.detail.type || ""}: ${e.detail.message || ""}`) }], h.recent_errors, { caption: "Recent errors", empty: "No unhandled errors in the last 24 hours." });
      } catch (err) { fail($("[data-hc-checks]"))(err); }
    };
    const backups = async () => {
      try {
        const [t, b] = await Promise.all([api("/api/v1/admin/tenants"), api("/api/v1/admin/backups")]);
        $("[data-bk-orgs]").innerHTML = t.items.length ? `<ul class="list-select">${t.items.map((x) => `<li><a class="btn btn--ghost btn--small" href="/api/v1/admin/tenants/${x.id}/export" data-export>Export</a> <strong>${esc(x.name)}</strong> <span class="meta">${esc(x.slug)} · last export ${x.last_backup ? when(x.last_backup) : "never"}</span></li>`).join("")}</ul>` : '<div class="empty">No client workspaces.</div>';
        $("[data-bk-history]").innerHTML = D.table([{ label: "When", render: (r) => when(r.at) }, { label: "Kind", render: (r) => D.chip(r.kind === "export" ? "Export" : "Restore") }, { label: "Workspace", render: (r) => esc(r.organization || "–") },
          { label: "Rows", num: true, render: (r) => num(Object.values(r.counts || {}).reduce((a, x) => a + x, 0)) }, { label: "Size", num: true, render: (r) => `${(r.size_bytes / 1024).toFixed(1)} KB` },
          { label: "Checksum", render: (r) => `<span class="small">${esc(r.checksum.slice(0, 16))}…</span>` }, { key: "actor", label: "By" }], b.items, { caption: "Backup history", empty: "No exports yet." });
        $$("[data-export]").forEach((a) => a.addEventListener("click", () => setTimeout(backups, 1500)));
      } catch (err) { fail($("[data-bk-orgs]"))(err); }
    };
    $("[data-hc-refresh]").addEventListener("click", run);
    $("[data-bk-restore]").addEventListener("submit", async (e) => {
      e.preventDefault(); const f = e.target, out = $("[data-bk-msg]"); if (!f.file.files[0]) return;
      const fd = new FormData(); fd.append("file", f.file.files[0]);
      try {
        const r = await api("/api/v1/admin/backups/restore", { method: "POST", body: fd, headers: { "X-CSRF-Token": csrf } });
        out.innerHTML = `<div class="alert alert--ok">Restored as <strong>${esc(r.organization.name)}</strong> (${esc(r.organization.slug)}), ${num(Object.values(r.counts).reduce((a, x) => a + x, 0))} rows. ${esc(r.next)}</div>`;
        f.reset(); backups();
      } catch (err) { fail(out)(err); }
    });
    await Promise.all([run(), backups()]);
  }

  api("/api/v1/auth/me").then((me) => {
    csrf = me.csrf;
    $("[data-logout]").addEventListener("click", async () => { try { await write("/api/v1/auth/logout", "POST", {}); } finally { location.replace("/admin/login"); } });
    return { subscriptions, support, health }[root.dataset.saas]();
  }).catch((err) => authFail(err));
})();
