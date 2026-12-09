/* Admin UI. Every call is authorised server-side; this script only renders. */
(() => {
  "use strict";
  const { $, $$, api, esc, date, errorBox } = window.SQB;
  let csrf = "";

  /* ---------- login */
  const login = $("[data-login]");
  if (login) {
    const out = $("[data-login-result]");
    login.addEventListener("submit", async (e) => {
      e.preventDefault(); out.innerHTML = "";
      if (!login.checkValidity()) { out.innerHTML = errorBox({ message: "Enter your email and password." }); return; }
      const btn = login.querySelector("button"); btn.disabled = true;
      try { await api("/api/v1/auth/login", { method: "POST", body: JSON.stringify({ email: login.email.value, password: login.password.value }) }); location.replace("/admin"); }
      catch (err) { out.innerHTML = errorBox(err); login.password.value = ""; login.password.focus(); btn.disabled = false; }
    });
    return;
  }

  const root = $("[data-admin]"); if (!root) return;
  const state = { q: "", status: "", kind: "", page: 1, ref: null, statuses: [] };
  const params = (extra = {}) => { const p = new URLSearchParams(); Object.entries({ q: state.q, status: state.status, kind: state.kind, ...extra }).forEach(([k, v]) => v && p.set(k, v)); return p.toString(); };
  const authFail = (err) => { if (err.status === 401) { location.replace("/admin/login"); return true; } return false; };
  const write = (url, method, body) => api(url, { method, body: JSON.stringify(body), headers: { "X-CSRF-Token": csrf } });
  const kindLabel = { contact: "Contact", builder: "Brief", proposal: "Proposal" };

  const list = async () => {
    const el = $("[data-list]");
    try {
      const d = await api(`/api/v1/admin/inquiries?${params({ page: state.page, size: 20 })}`);
      if (!state.statuses.length) { state.statuses = d.statuses; $("[data-status]").insertAdjacentHTML("beforeend", d.statuses.map((s) => `<option>${s}</option>`).join("")); }
      $("[data-counts]").innerHTML = d.statuses.map((s) => `<div class="kpi"><span class="kpi__label">${s}</span><span class="kpi__value">${d.status_counts[s]}</span></div>`).join("");
      el.innerHTML = d.items.length ? `<ul class="list-select">${d.items.map((i) => `<li><button type="button" data-ref="${esc(i.reference)}" aria-pressed="${state.ref === i.reference}">
        <strong>${esc(i.name)}${i.company ? " · " + esc(i.company) : ""}</strong>${window.SQBDemo.chip(i.status)}
        <span class="meta">${esc(i.reference)} · ${kindLabel[i.kind]} · ${date(i.created_at.slice(0, 10))}${i.solution ? " · " + esc(i.solution) : ""}${i.has_mcp ? " · MCP requested" : ""}</span></button></li>`).join("")}</ul>`
        : '<div class="empty">No inquiries match.</div>';
      el.append(window.SQBDemo.pager(d.total, d.page, d.size, (p) => { state.page = p; list(); }));
      $$("[data-ref]", el).forEach((b) => b.addEventListener("click", () => { state.ref = b.dataset.ref; $$("[data-ref]", el).forEach((x) => x.setAttribute("aria-pressed", String(x === b))); detail(); }));
    } catch (err) { if (!authFail(err)) el.innerHTML = errorBox(err); }
  };

  const detail = async () => {
    const el = $("[data-detail]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      const d = await api(`/api/v1/admin/inquiries/${encodeURIComponent(state.ref)}`);
      const mcp = d.mcp && d.mcp.mode !== "none" ? `<p class="note">MCP requirement recorded (${esc(d.mcp.mode)}; permissions: ${esc((d.mcp.permissions || []).join(", "))}). No server exists until scoped and built.</p>` : "";
      el.innerHTML = `<p class="sub">${esc(d.reference)} · ${kindLabel[d.kind]} · received ${esc(new Date(d.created_at).toLocaleString("en-GB"))}</p>
        <dl class="def"><dt>Contact</dt><dd>${esc(d.name)} · <a href="mailto:${esc(d.email)}">${esc(d.email)}</a></dd>
        <dt>Company</dt><dd>${esc(d.company || "–")} ${d.country ? "· " + esc(d.country) : ""} ${d.industry ? "· " + esc(d.industry) : ""}</dd></dl>
        <form class="app-filters" data-status-form><div class="field"><label for="ns">Status</label><select id="ns" name="status">${state.statuses.map((s) => `<option ${s === d.status ? "selected" : ""}>${s}</option>`).join("")}</select></div>
          <button class="btn btn--primary btn--small" type="submit">Update status</button></form>
        ${mcp}
        <details open><summary>Brief</summary><div class="brief" tabindex="0">${esc(d.brief_markdown)}</div></details>
        <h3 class="h3-size">Notes</h3>
        <ul class="timeline">${d.notes.map((n) => `<li>${esc(n.body)}<span class="mono">${esc(n.author)} · ${esc(new Date(n.created_at).toLocaleString("en-GB"))}</span></li>`).join("") || "<li>No notes yet.</li>"}</ul>
        <form data-note-form><div class="field"><label for="note">Add a note</label><textarea id="note" name="body" required maxlength="4000"></textarea></div><div class="btn-row"><button class="btn btn--secondary btn--small" type="submit">Save note</button></div></form>
        <h3 class="h3-size">History</h3><ul class="timeline">${d.history.map((h) => `<li>${esc(h.action)} ${h.detail.from ? `${esc(h.detail.from)} → ${esc(h.detail.to)}` : ""}<span class="mono">${esc(new Date(h.created_at).toLocaleString("en-GB"))}</span></li>`).join("")}</ul>
        <div data-msg aria-live="polite"></div>`;
      $("[data-status-form]", el).addEventListener("submit", async (e) => {
        e.preventDefault();
        try { await write(`/api/v1/admin/inquiries/${encodeURIComponent(state.ref)}`, "PATCH", { status: e.target.status.value }); await list(); await detail(); }
        catch (err) { if (!authFail(err)) $("[data-msg]", el).innerHTML = errorBox(err); }
      });
      $("[data-note-form]", el).addEventListener("submit", async (e) => {
        e.preventDefault(); if (!e.target.body.value.trim()) return;
        try { await write(`/api/v1/admin/inquiries/${encodeURIComponent(state.ref)}/notes`, "POST", { body: e.target.body.value }); await detail(); }
        catch (err) { if (!authFail(err)) $("[data-msg]", el).innerHTML = errorBox(err); }
      });
    } catch (err) { if (!authFail(err)) el.innerHTML = errorBox(err); }
  };

  api("/api/v1/auth/me").then((me) => { csrf = me.csrf; $("[data-me]").textContent = me.email; list(); }).catch((err) => authFail(err) || ($("[data-list]").innerHTML = errorBox(err)));
  let t; $("[data-q]").addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { state.q = e.target.value.trim(); state.page = 1; list(); }, 250); });
  $("[data-status]").addEventListener("change", (e) => { state.status = e.target.value; state.page = 1; list(); });
  $("[data-kind]").addEventListener("change", (e) => { state.kind = e.target.value; state.page = 1; list(); });
  $("[data-export]").addEventListener("click", (e) => { e.preventDefault(); location.href = `/api/v1/admin/inquiries.csv?${params()}`; });
  $("[data-logout]").addEventListener("click", async () => { try { await write("/api/v1/auth/logout", "POST", {}); } finally { location.replace("/admin/login"); } });
})();
