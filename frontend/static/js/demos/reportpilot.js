/* ReportPilot view (Phase 4), shared by the work-to-cash and workforce demos. Server: /api/v1/reportpilot/* */
(() => {
  "use strict";
  const { $, $$, api, esc, errorBox } = window.SQB;
  const D = window.SQBDemo;
  const API = "/api/v1/reportpilot";
  $$("[data-reportpilot]").forEach((root) => init(root));
  function init(root) {
  const source = root.dataset.reportpilot, viewName = root.id.replace("v-", "");
  const monthLabel = (p) => new Date(p + "-01T00:00:00").toLocaleDateString("en-GB", { month: "long", year: "numeric" });
  const fmt = (v, u) => v == null ? "n/a" : u === "usd" ? "USD " + Math.round(v).toLocaleString("en-US") : u === "pct" ? v.toFixed(1) + "%" : u === "days" ? v + " days" : u === "years" ? v.toFixed(1) + " yrs" : Number(v).toLocaleString("en-US");
  const change = (k) => k.change_pct == null ? "" : `<span class="delta ${k.higher_is_better === false ? (k.change_pct > 0 ? "delta--down" : "delta--up") : k.higher_is_better ? (k.change_pct >= 0 ? "delta--up" : "delta--down") : ""}">${k.change_pct > 0 ? "+" : ""}${k.change_pct.toFixed(1)}%</span> `;
  let loaded = false;

  const renderCurrent = (r) => {
    const box = $("[data-rp-current]", root);
    box.innerHTML = `<div class="card__head"><div><h2>${esc(monthLabel(r.period))} · version ${r.version}</h2><p class="sub">${esc(r.title)}</p></div>${D.chip(r.status === "Approved" ? `Approved by ${r.reviewer}` : "Draft")}</div>
      <div class="tiles">${r.kpis.slice(0, 4).map((k, i) => `<div class="tile ${i ? "" : "tile--lime"}"><span class="tile__label">${esc(k.label)}</span><span class="tile__value">${fmt(k.value, k.unit)}</span><span class="tile__sub">${k.previous == null ? esc(k.note || "this register") : `${change(k)}vs ${fmt(k.previous, k.unit)}`}</span></div>`).join("")}</div>
      <p class="small">${esc(r.narrative)}</p>
      <div class="btn-row"><a class="btn btn--secondary btn--small" href="${API}/reports/${r.id}/download?format=pdf">PDF</a><a class="btn btn--secondary btn--small" href="${API}/reports/${r.id}/download?format=xlsx">Excel</a><a class="btn btn--secondary btn--small" href="${API}/reports/${r.id}/download?format=pptx">PowerPoint</a></div>
      ${r.status === "Draft" ? `<div class="search-row"><div class="field"><label for="rp-rev-${source}">Reviewer name</label><input id="rp-rev-${source}" type="text" maxlength="80" placeholder="${source === "work_to_cash" ? "e.g. Finance Manager" : "e.g. HR Manager"}" data-rp-rev></div></div><div data-rp-approve></div>` : ""}`;
    const host = $("[data-rp-approve]", box);
    if (host) SQB.slideConfirm(host, "Slide to approve this version", async () => {
      const reviewer = ($("[data-rp-rev]", box).value || "").trim();
      try { const a = await api(`${API}/reports/${r.id}/approve`, { method: "POST", body: JSON.stringify({ reviewer }) }); SQB.toast({ title: "Report approved", body: `Version ${a.version} locked · ${a.reviewer}` }); renderCurrent(a); history(); }
      catch (err) { box.insertAdjacentHTML("beforeend", errorBox(err)); setTimeout(() => renderCurrent(r), 2500); }
    });
  };

  const history = async () => {
    try {
      const d = await api(`${API}/reports?source=${source}`);
      $("[data-rp-history]", root).innerHTML = D.table([{ label: "Month", render: (r) => esc(monthLabel(r.period)) }, { key: "version", label: "Version", num: true }, { label: "Status", render: (r) => D.chip(r.status) },
        { label: "Approved by", render: (r) => esc(r.reviewer || "–") }, { label: "Created", render: (r) => new Date(r.created_at).toLocaleTimeString("en-GB") },
        { label: "Downloads", render: (r) => `<a href="${API}/reports/${r.id}/download?format=pdf">PDF</a> · <a href="${API}/reports/${r.id}/download?format=xlsx">Excel</a> · <a href="${API}/reports/${r.id}/download?format=pptx">PowerPoint</a>` },
        { label: "", render: (r) => `<button class="rowlink" type="button" data-rp-open="${r.id}">Open</button>` }], d.reports, { empty: "No reports yet. Generate one above." });
      $$("[data-rp-open]", root).forEach((b) => b.addEventListener("click", () => renderCurrent(d.reports.find((x) => String(x.id) === b.dataset.rpOpen))));
    } catch (err) { $("[data-rp-history]", root).innerHTML = errorBox(err); }
  };

  $("[data-rp-generate]", root).addEventListener("click", async (e) => {
    const btn = e.currentTarget; btn.disabled = true;
    try { const r = await api(`${API}/reports`, { method: "POST", body: JSON.stringify({ source, period: $("[data-rp-period]", root).value }) }); renderCurrent(r); history(); SQB.toast({ title: "Snapshot generated", body: `${monthLabel(r.period)} · version ${r.version} (draft)` }); }
    catch (err) { $("[data-rp-current]", root).innerHTML = errorBox(err); }
    finally { btn.disabled = false; }
  });

  const load = async () => {
    if (loaded) return; loaded = true;
    try { const p = await api(`${API}/periods`); $("[data-rp-period]", root).innerHTML = p.periods.map((x) => `<option value="${x}">${esc(monthLabel(x))}</option>`).join(""); } catch { /* shown on generate */ }
    history();
  };
  SQBApp.onView((v) => { if (v === viewName) load(); });
  if (location.hash === "#" + viewName) load();
  }
})();
