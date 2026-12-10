/* Admin operations: organizations & branches, scheduled reports, email outbox. The server authorises every call. */
(() => {
  "use strict";
  const { $, $$, api, esc, date, errorBox } = window.SQB;
  const D = window.SQBDemo;
  const root = $("[data-ops]"); if (!root) return;
  const page = root.dataset.ops;
  let csrf = "";
  const authFail = (err) => { if (err.status === 401) { location.replace("/admin/login"); return true; } return false; };
  const write = (url, method, body) => api(url, { method, body: body === undefined ? undefined : JSON.stringify(body), headers: { "X-CSRF-Token": csrf } });
  const list = (v) => v.split(/[,;\s]+/).map((x) => x.trim()).filter(Boolean);
  const when = (iso) => (iso ? new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "–");
  const fail = (box) => (err) => { if (!authFail(err)) box.innerHTML = errorBox(err); };

  /* ---------------------------------------------------------- organizations */
  async function organizations() {
    const st = { id: null, data: null };
    const load = async () => {
      const d = await api("/api/v1/admin/organizations"); st.data = d;
      if (!$("[data-tz]").options.length) {
        $("[data-tz]").innerHTML = d.timezones.map((t) => `<option>${t}</option>`).join("");
        $("[data-cur]").innerHTML = d.currencies.map((c) => `<option>${c}</option>`).join("");
      }
      $("[data-env]").innerHTML = [["Organizations", d.items.length], ["Email provider", d.email.provider], ["Sender", (d.email.from.match(/<([^>]+)>/) || [, d.email.from])[1]],
        ["Cron", d.cron_configured ? "Configured" : "Not configured"]].map(([l, v]) => `<div class="kpi"><span class="kpi__label">${l}</span><span class="kpi__value">${esc(v)}</span></div>`).join("");
      $("[data-orgs]").innerHTML = `<ul class="list-select">${d.items.map((o) => `<li><button type="button" data-org="${o.id}" aria-pressed="${st.id === o.id}">
        <strong>${esc(o.name)}</strong>${D.chip(o.is_active ? (o.kind === "client" ? "Active" : o.kind === "internal" ? "Internal" : "Demo") : "Inactive")}
        <span class="meta">${esc(o.slug)} · ${esc(o.timezone)} · ${esc(o.currency)} · ${o.branches} branch${o.branches === 1 ? "" : "es"}</span></button></li>`).join("")}</ul>`;
      $$("[data-org]").forEach((b) => b.addEventListener("click", () => { st.id = Number(b.dataset.org); $$("[data-org]").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); detail(); }));
    };
    const detail = async () => {
      const box = $("[data-org-detail]"), o = st.data.items.find((x) => x.id === st.id);
      try {
        const br = await api(`/api/v1/admin/organizations/${o.id}/branches`);
        box.innerHTML = `<form class="stack-form" data-org-edit>
            <div class="field"><label for="oe-name">Name</label><input id="oe-name" type="text" name="name" value="${esc(o.name)}" required minlength="2" maxlength="160"></div>
            <div class="form-row"><div class="field"><label for="oe-tz">Time zone</label><select id="oe-tz" name="timezone">${st.data.timezones.map((t) => `<option ${t === o.timezone ? "selected" : ""}>${t}</option>`).join("")}</select></div>
            <div class="field"><label for="oe-cur">Currency</label><select id="oe-cur" name="currency">${st.data.currencies.map((c) => `<option ${c === o.currency ? "selected" : ""}>${c}</option>`).join("")}</select></div></div>
            <div class="field"><label for="oe-mail">Notification emails</label><input id="oe-mail" type="text" name="notify_emails" value="${esc(o.notify_emails.join(", "))}" placeholder="name@company.com"></div>
            ${o.kind === "internal" ? '<p class="env-note">New inquiries are emailed to these addresses (plus NOTIFY_EMAILS from the environment).</p>' : ""}
            ${o.kind === "client" ? `<label class="check-row"><input type="checkbox" name="is_active" ${o.is_active ? "checked" : ""}> Active</label>` : ""}
            <div class="btn-row"><button class="btn btn--primary btn--small" type="submit">Save changes</button></div></form>
          <h3 class="h3-size">Branches</h3>
          ${D.table([{ key: "code", label: "Code" }, { key: "name", label: "Name" }, { label: "Region", render: (b) => esc(b.region || "–") },
            { label: "", render: (b) => `<button class="btn btn--ghost btn--small" type="button" data-del-branch="${b.id}">Remove</button>` }], br.items, { empty: "No branches yet." })}
          <form class="form-row" data-branch-new><div class="field"><label for="bn-code">Code</label><input id="bn-code" type="text" name="code" required pattern="[A-Z0-9][A-Z0-9-]{0,15}" placeholder="JKT-01"></div>
            <div class="field"><label for="bn-name">Name</label><input id="bn-name" type="text" name="name" required minlength="2" placeholder="Jakarta branch"></div>
            <div class="field"><label for="bn-reg">Region</label><input id="bn-reg" type="text" name="region" placeholder="DKI Jakarta"></div>
            <div class="field"><span class="label-gap" aria-hidden="true">&nbsp;</span><button class="btn btn--secondary btn--small" type="submit">Add branch</button></div></form>
          <div data-msg aria-live="polite"></div>`;
        const msg = $("[data-msg]", box);
        $("[data-org-edit]", box).addEventListener("submit", async (e) => {
          e.preventDefault(); const f = e.target;
          try {
            await write(`/api/v1/admin/organizations/${o.id}`, "PATCH", { name: f.name.value, timezone: f.timezone.value, currency: f.currency.value,
              notify_emails: list(f.notify_emails.value), is_active: f.is_active ? f.is_active.checked : true });
            SQB.toast({ title: "Organization saved" }); await load(); await detail();
          } catch (err) { fail(msg)(err); }
        });
        $("[data-branch-new]", box).addEventListener("submit", async (e) => {
          e.preventDefault(); const f = e.target;
          try { await write(`/api/v1/admin/organizations/${o.id}/branches`, "POST", { code: f.code.value.toUpperCase(), name: f.name.value, region: f.region.value || null }); await load(); await detail(); }
          catch (err) { fail(msg)(err); }
        });
        $$("[data-del-branch]", box).forEach((b) => b.addEventListener("click", async () => {
          try { await write(`/api/v1/admin/organizations/${o.id}/branches/${b.dataset.delBranch}`, "DELETE"); await load(); await detail(); } catch (err) { fail(msg)(err); }
        }));
      } catch (err) { fail(box)(err); }
    };
    $("[data-org-new]").addEventListener("submit", async (e) => {
      e.preventDefault(); const f = e.target, msg = $("[data-msg]", f);
      try {
        const o = await write("/api/v1/admin/organizations", "POST", { name: f.name.value, timezone: f.timezone.value, currency: f.currency.value, notify_emails: list(f.notify_emails.value) });
        f.reset(); msg.innerHTML = ""; st.id = o.id; await load(); await detail(); SQB.toast({ title: "Organization added", body: o.name });
      } catch (err) { fail(msg)(err); }
    });
    await load();
  }

  /* ---------------------------------------------------------- schedules & reports */
  async function reports() {
    let meta = null;
    const load = async () => {
      meta = await api("/api/v1/admin/schedules");
      const orgs = meta.organizations.filter((o) => o.name && !/public demo/i.test(o.name));
      if (!$("[data-org-opts]").options.length) {
        $("[data-org-opts]").innerHTML = orgs.map((o) => `<option value="${o.id}">${esc(o.name)}</option>`).join("");
        $("[data-run-org]").innerHTML = '<option value="">Choose…</option>' + orgs.map((o) => `<option value="${o.id}">${esc(o.name)}</option>`).join("");
        $("[data-src-opts]").innerHTML = Object.entries(meta.sources).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("");
        $("[data-fmt-opts]").innerHTML = meta.formats.map((f) => `<label><input type="checkbox" name="formats" value="${f}" ${f !== "pptx" ? "checked" : ""}> ${{ pdf: "PDF", xlsx: "Excel", pptx: "PowerPoint" }[f]}</label>`).join("");
      }
      $("[data-schedules]").innerHTML = D.table([
        { key: "organization", label: "Organization" }, { key: "source_label", label: "Report" }, { label: "Day", num: true, render: (s) => s.day_of_month },
        { label: "Recipients", render: (s) => esc(s.recipients.join(", ")) }, { label: "Files", render: (s) => esc(s.formats.join(", ").toUpperCase()) },
        { label: "Last period", render: (s) => esc(s.last_period || "–") }, { label: "Status", render: (s) => D.chip(s.is_active ? "Active" : "Paused") },
        { label: "", render: (s) => `<span class="btn-row nowrap"><button class="btn btn--secondary btn--small" type="button" data-run="${s.id}">Run now</button><button class="btn btn--ghost btn--small" type="button" data-toggle="${s.id}" data-on="${s.is_active}">${s.is_active ? "Pause" : "Resume"}</button><button class="btn btn--ghost btn--small" type="button" data-del="${s.id}" aria-label="Delete schedule ${s.id}">Delete</button></span>` }],
        meta.items, { empty: "No schedules yet. Add one below; client organizations are created under Organizations.", caption: "Report schedules" });
      $$("[data-run]").forEach((b) => b.addEventListener("click", async () => {
        b.disabled = true;
        try { const r = await write(`/api/v1/admin/schedules/${b.dataset.run}/run`, "POST"); SQB.toast({ title: "Report generated", body: `${r.title} · ${r.period} · v${r.version}. Draft emailed.` }); await load(); $("[data-run-org]").value = r.organization_id; runs(); }
        catch (err) { fail($("[data-tick-msg]"))(err); } finally { b.disabled = false; }
      }));
      $$("[data-toggle]").forEach((b) => b.addEventListener("click", async () => { try { await write(`/api/v1/admin/schedules/${b.dataset.toggle}`, "PATCH", { is_active: b.dataset.on !== "true" }); load(); } catch (err) { fail($("[data-tick-msg]"))(err); } }));
      $$("[data-del]").forEach((b) => b.addEventListener("click", async () => { try { await write(`/api/v1/admin/schedules/${b.dataset.del}`, "DELETE"); load(); SQB.toast({ title: "Schedule deleted" }); } catch (err) { fail($("[data-tick-msg]"))(err); } }));
    };
    const runs = async () => {
      const id = $("[data-run-org]").value, box = $("[data-runs]");
      if (!id) { box.innerHTML = '<p class="sub">Choose an organization.</p>'; return; }
      try {
        const d = await api(`/api/v1/admin/organizations/${id}/reports`);
        const base = `/api/v1/admin/organizations/${id}/reports`;
        box.innerHTML = D.table([{ key: "title", label: "Report" }, { key: "period", label: "Period" }, { label: "Version", num: true, render: (r) => r.version },
          { label: "Origin", render: (r) => esc(r.origin) }, { label: "Created", render: (r) => when(r.created_at) },
          { label: "Status", render: (r) => D.chip(r.status === "Approved" ? `Approved · ${r.reviewer}` : "Draft") },
          { label: "Files", render: (r) => `<a href="${base}/${r.id}/download?format=pdf">PDF</a> · <a href="${base}/${r.id}/download?format=xlsx">Excel</a> · <a href="${base}/${r.id}/download?format=pptx">PowerPoint</a>` },
          { label: "", render: (r) => (r.status === "Approved" ? "" : `<button class="btn btn--primary btn--small" type="button" data-approve="${r.id}">Approve…</button>`) }],
          d.items, { empty: "No reports for this organization yet.", caption: "Organization reports" }) + '<div data-approve-box></div>';
        $$("[data-approve]", box).forEach((b) => b.addEventListener("click", () => {
          const host = $("[data-approve-box]", box);
          host.innerHTML = `<div class="card approve-card"><div class="field"><label for="ap-name">Reviewer name and role</label><input id="ap-name" type="text" maxlength="80" placeholder="e.g. HR Manager"></div><div data-ap-slide></div><div data-msg aria-live="polite"></div></div>`;
          $("#ap-name").focus();
          SQB.slideConfirm($("[data-ap-slide]", host), "Slide to approve and lock", async () => {
            try { await write(`${base}/${b.dataset.approve}/approve`, "POST", { reviewer: $("#ap-name").value }); SQB.toast({ title: "Report approved" }); runs(); }
            catch (err) { fail($("[data-msg]", host))(err); }
          });
        }));
      } catch (err) { fail(box)(err); }
    };
    $("[data-run-org]").addEventListener("change", runs);
    $("[data-sched-new]").addEventListener("submit", async (e) => {
      e.preventDefault(); const f = e.target, msg = $("[data-msg]", f);
      try {
        await write("/api/v1/admin/schedules", "POST", { organization_id: Number(f.organization_id.value), source: f.source.value, day_of_month: Number(f.day_of_month.value),
          recipients: list(f.recipients.value), formats: $$("input[name=formats]:checked", f).map((x) => x.value) });
        msg.innerHTML = ""; f.recipients.value = ""; SQB.toast({ title: "Schedule added" }); load();
      } catch (err) { fail(msg)(err); }
    });
    $("[data-tick]").addEventListener("click", async (e) => {
      const b = e.currentTarget; b.disabled = true;
      try {
        const r = await write("/api/v1/admin/cron/run", "POST");
        $("[data-tick-msg]").innerHTML = `<div class="alert alert--ok">Done at ${esc(when(r.at))}: ${r.reports.length} report(s) generated, ${r.email.sent || 0} email(s) sent${r.email.skipped ? " (" + esc(r.email.skipped) + ")" : ""}, ${r.purged.imports + r.purged.reports + r.purged.templates} expired demo item(s) removed.</div>`;
        load(); runs();
      } catch (err) { fail($("[data-tick-msg]"))(err); } finally { b.disabled = false; }
    });
    await load();
  }

  /* ---------------------------------------------------------- outbox */
  const d_console = (r) => (r.status === "Sent" && r.provider === "console" ? " to the server log only (console provider; set EMAIL_PROVIDER to send real email)" : "");
  async function outbox() {
    const st = { status: "", page: 1 };
    const load = async () => {
      const d = await api(`/api/v1/admin/outbox?page=${st.page}${st.status ? "&status=" + st.status : ""}`);
      $("[data-ob-counts]").innerHTML = [["Provider", d.provider === "console" ? "console (logs only)" : d.provider], ...Object.entries(d.counts).map(([k, v]) => [k === "Sent" && d.provider === "console" ? "Sent or logged" : k, v])].map(([l, v]) => `<div class="kpi"><span class="kpi__label">${l}</span><span class="kpi__value">${esc(v)}</span></div>`).join("");
      const box = $("[data-outbox]");
      box.innerHTML = D.table([{ label: "Created", render: (m) => when(m.created_at) }, { label: "To", render: (m) => esc(m.to.join(", ")) },
        { label: "Subject", render: (m) => `${esc(m.subject)}${m.attachments.length ? `<span class="attach-list">${m.attachments.map((a) => `<span>${esc(a)}</span>`).join("")}</span>` : ""}` },
        { label: "Status", render: (m) => D.chip(m.status === "Sent" && m.provider === "console" ? "Logged only (console)" : m.status) + (m.last_error ? `<br><span class="small muted">${esc(m.last_error)}</span>` : "") },
        { label: "Tries", num: true, render: (m) => m.attempts }, { label: "", render: (m) => (m.status === "Sent" ? "" : `<button class="btn btn--secondary btn--small" type="button" data-retry="${m.id}">Retry</button>`) }],
        d.items, { empty: "Nothing in the outbox.", caption: "Email outbox" });
      box.append(D.pager(d.total, d.page, d.size, (p) => { st.page = p; load(); }));
      $$("[data-retry]", box).forEach((b) => b.addEventListener("click", async () => {
        try { const r = await write(`/api/v1/admin/outbox/${b.dataset.retry}/retry`, "POST"); SQB.toast({ title: `Message ${r.status.toLowerCase()}` }); load(); } catch (err) { fail($("[data-ob-msg]"))(err); }
      }));
    };
    $("[data-ob-status]").addEventListener("change", (e) => { st.status = e.target.value; st.page = 1; load(); });
    $("[data-test-mail]").addEventListener("click", async () => {
      try { const r = await write("/api/v1/admin/outbox/test", "POST"); $("[data-ob-msg]").innerHTML = `<div class="alert ${r.status === "Sent" ? "alert--ok" : "alert--warn"}">Test email ${esc(r.status.toLowerCase())}${d_console(r)}.${r.delivery.skipped ? " " + esc(r.delivery.skipped) : ""}</div>`; load(); }
      catch (err) { fail($("[data-ob-msg]"))(err); }
    });
    await load();
  }

  api("/api/v1/auth/me").then(async (me) => {
    csrf = me.csrf; $("[data-me]").textContent = me.email;
    await ({ organizations, reports, outbox })[page]();
  }).catch((err) => authFail(err) || (root.querySelector(".wrap").insertAdjacentHTML("afterbegin", errorBox(err))));
  $("[data-logout]").addEventListener("click", async () => { try { await write("/api/v1/auth/logout", "POST", {}); } finally { location.replace("/admin/login"); } });
})();
