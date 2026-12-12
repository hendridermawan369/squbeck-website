/* DocuFlow demo: intake classification, verification, completeness and approvals (/api/v1/demos/docuflow). Session-only decisions. */
(() => {
  "use strict";
  const { $, api, esc, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("[data-in-tiles]")) return;
  const API = "/api/v1/demos/docuflow", store = D.session("sqb-docuflow");
  const st = () => ({ decisions: store.get().decisions || {}, extra_files: store.get().extra || [], approvals: store.get().approvals || {} });
  const post = (p) => api(`${API}/${p}`, { method: "POST", body: JSON.stringify(st()) });
  const tiles = (el, list) => (el.innerHTML = list.map((x, i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${esc(x.label)}</span><span class="tile__value">${esc(x.value)}</span><span class="tile__sub">${x.tone === "warn" ? '<span class="delta delta--warn">review</span> ' : ""}${esc(x.sub)}</span></div>`).join(""));
  const when = (iso) => `${date(iso.slice(0, 10))} ${iso.slice(11, 16)}`;
  let intakeData = null, current = null;

  async function intake() {
    intakeData = await post("intake");
    tiles($("[data-in-tiles]"), intakeData.tiles);
    const pending = intakeData.items.filter((r) => r.status !== "Verified" && r.status !== "Rejected").length;
    $('[data-count="intake"]').textContent = pending || "";
    $("[data-in-table]").innerHTML = D.table([{ label: "File", render: (r) => `${esc(r.filename)}<br><span class="small muted">${esc(r.channel)} · ${when(r.received_at)}</span>` },
      { label: "Suggested", render: (r) => (r.type ? `${esc(r.type_label)}<br><span class="small muted">${esc(r.vendor_name || "vendor not found")}</span>` : '<span class="muted">Not recognised</span>') },
      { label: "Confidence", num: true, render: (r) => `${Math.round(r.confidence * 100)}%<br><span class="small muted">${esc(r.reason)}</span>` },
      { label: "Status", render: (r) => D.chip(r.status) },
      { label: "", render: (r) => (r.status === "Verified" || r.status === "Rejected" ? `<button class="btn btn--ghost btn--small" type="button" data-undo="${esc(r.intake_id)}">Undo</button>`
        : `<span class="btn-row nowrap">${r.confidence >= 0.9 ? `<button class="btn btn--primary btn--small" type="button" data-ok="${esc(r.intake_id)}">Confirm</button>` : ""}<button class="btn btn--secondary btn--small" type="button" data-vf-open="${esc(r.intake_id)}">Review</button></span>`) }],
      intakeData.items, { caption: "Incoming documents" });
    CH.hbars($("[data-in-chart]"), { label: "Files by suggested type", items: intakeData.by_type.map((x) => ({ ...x, color: x.label === "Unclassified" ? CH.C.warn : CH.C.forest })) });
    $("[data-vf-type]").innerHTML = intakeData.types.map((t) => `<option value="${esc(t.code)}">${esc(t.label)}</option>`).join("");
    $("[data-vf-vendor]").innerHTML = intakeData.vendors.map((v) => `<option value="${esc(v.vendor_id)}">${esc(v.vendor_name)}</option>`).join("");
  }
  const decide = async (id, d) => {
    const before = st().decisions; store.set("decisions", { ...before, [id]: d });
    try { await intake(); } catch (err) { store.set("decisions", before); SQB.toast({ title: "Not saved", body: err.message }); }
  };
  const dlg = $("[data-vf]");
  $("[data-vf-close]").addEventListener("click", () => dlg.close());
  document.addEventListener("click", async (e) => {
    const ok = e.target.closest("[data-ok]");
    if (ok) { const r = intakeData.items.find((x) => x.intake_id === ok.dataset.ok); decide(r.intake_id, { action: "accept", type: r.type, vendor_id: r.vendor_id }); SQB.toast({ title: "Verified", body: r.filename }); return; }
    const u = e.target.closest("[data-undo]");
    if (u) { const d = { ...st().decisions }; delete d[u.dataset.undo]; store.set("decisions", d); intake(); return; }
    const o = e.target.closest("[data-vf-open]");
    if (o) {
      current = intakeData.items.find((x) => x.intake_id === o.dataset.vfOpen);
      $("[data-vf-file]").textContent = `${current.filename} · suggested: ${current.type_label || "not recognised"}, ${current.vendor_name || "vendor not found"}`;
      if (current.type) $("[data-vf-type]").value = current.type;
      if (current.vendor_id) $("[data-vf-vendor]").value = current.vendor_id;
      dlg.showModal(); return;
    }
    const a = e.target.closest("[data-approve], [data-return]");
    if (a) {
      const id = a.dataset.approve || a.dataset.return, before = st().approvals;
      store.set("approvals", { ...before, [id]: a.dataset.approve ? "approve" : "return" });
      try { await approvals(); $("[data-ap-msg]").innerHTML = ""; SQB.toast({ title: a.dataset.approve ? "Pack approved" : "Returned to vendor", undo: async () => { store.set("approvals", before); await approvals(); } }); }
      catch (err) { store.set("approvals", before); $("[data-ap-msg]").innerHTML = SQB.errorBox(err); await approvals(); }
    }
  });
  $("[data-vf-form]").addEventListener("submit", (e) => { e.preventDefault(); dlg.close(); decide(current.intake_id, { action: "accept", type: $("[data-vf-type]").value, vendor_id: $("[data-vf-vendor]").value }); });
  $("[data-vf-reject]").addEventListener("click", () => { dlg.close(); decide(current.intake_id, { action: "reject", reason: "Unreadable or wrong document" }); });
  const addNames = (names) => {
    const clean = names.map((n) => n.trim()).filter(Boolean).slice(0, 50);
    if (!clean.length) return;
    store.set("extra", [...st().extra_files, ...clean].slice(-50)); intake(); SQB.toast({ title: "Classified", body: `${clean.length} file name(s)` });
  };
  $("[data-in-files]").addEventListener("change", (e) => { addNames([...e.target.files].map((f) => f.name)); e.target.value = ""; });
  $("[data-in-add]").addEventListener("click", () => { addNames($("[data-in-names]").value.split("\n")); $("[data-in-names]").value = ""; });

  async function completeness() {
    const d = await post("completeness");
    tiles($("[data-co-tiles]"), d.tiles);
    const mark = (s) => ({ Verified: '<span class="ck-mark ck-ok" title="Verified">✓<span class="sr-only"> verified</span></span>', Missing: '<span class="ck-mark ck-bad">Missing</span>', Expired: '<span class="ck-mark ck-bad">Expired</span>', Rejected: '<span class="ck-mark ck-warn">Rejected</span>' }[s] || "");
    $("[data-co-table]").innerHTML = D.table([{ label: "Vendor", render: (r) => `${esc(r.vendor_name)}<br><span class="small muted">${esc(r.category)} · ${esc(r.vendor_status)}</span>` },
      ...d.types.map((t) => ({ label: t.code, render: (r) => (t.code in r.items ? mark(r.items[t.code]) : '<span class="muted">n/a</span>') })),
      { label: "Complete", num: true, render: (r) => (r.status === "Complete" ? D.chip("Complete") : `${r.complete_pct}%`) + (r.expiring.length ? `<br><span class="small muted">expiring: ${esc(r.expiring.join(", "))}</span>` : "") }],
      d.items, { caption: "Vendor completeness" });
  }
  async function approvals() {
    const d = await post("approvals");
    tiles($("[data-ap-tiles]"), d.tiles);
    $('[data-count="approvals"]').textContent = d.items.filter((r) => r.sla === "Breached").length || "";
    $("[data-ap-table]").innerHTML = D.table([{ key: "pack_id", label: "Pack" }, { key: "vendor_name", label: "Vendor" }, { key: "pack_type", label: "Type" }, { label: "Submitted", render: (r) => when(r.submitted_at) },
      { label: "Business hours", num: true, render: (r) => (r.target_h ? `${r.hours} / ${r.target_h}` : "–") }, { label: "SLA", render: (r) => (r.sla === "–" ? "–" : D.chip(r.sla)) },
      { label: "Pack", render: (r) => `${r.complete_pct}%${r.missing.length ? `<br><span class="small muted">missing ${esc(r.missing.join(", "))}</span>` : ""}` }, { label: "Status", render: (r) => D.chip(r.status) },
      { label: "", render: (r) => (r.status === "Approved" || r.status === "Returned to vendor" ? "" : `<span class="btn-row nowrap"><button class="btn btn--primary btn--small" type="button" data-approve="${esc(r.pack_id)}">Approve</button><button class="btn btn--ghost btn--small" type="button" data-return="${esc(r.pack_id)}">Return</button></span>`) }],
      d.items, { caption: "Approvals" });
  }
  $("[data-reset]").addEventListener("click", async () => { store.clear(); window.SQBDatasets?.reset(); await intake(); SQB.toast({ title: "Demo reset" }); });
  SQBApp.onView((v) => { if (v === "completeness") completeness(); if (v === "approvals") approvals(); if (v === "intake") intake(); });
  intake().then(() => SQBApp.start()).catch((err) => { $("[data-in-tiles]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
