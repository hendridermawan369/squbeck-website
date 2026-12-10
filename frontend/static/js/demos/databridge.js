/* DataBridge import demo. Server: /api/v1/databridge/* (session-scoped, server-side validation). */
(() => {
  "use strict";
  const { $, $$, api, esc, num, date, errorBox } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("#v-import")) return;
  const API = "/api/v1/databridge";
  const st = { target: "work_orders", targets: null, job: null, result: null, recTarget: "work_orders" };
  const tile = (label, value, sub, cls = "") => `<div class="tile ${cls}"><span class="tile__label">${esc(label)}</span><span class="tile__value">${value}</span><span class="tile__sub">${sub}</span></div>`;
  const step = (n) => $$("[data-stepper] span").forEach((s, i) => { s.className = i + 1 < n ? "done" : i + 1 === n ? "on" : ""; });
  const msg = (html) => ($("[data-upload-msg]").innerHTML = html);

  /* ---------- target + upload */
  $$("[data-target] button").forEach((b) => b.addEventListener("click", () => { $$("[data-target] button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); st.target = b.dataset.t; }));
  const drop = $("[data-drop]"), file = $("[data-file]");
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => { if (e.dataTransfer.files[0]) upload(e.dataTransfer.files[0]); });
  file.addEventListener("change", () => file.files[0] && upload(file.files[0]));

  async function upload(f) {
    msg('<p class="loading">Reading file…</p>'); $("[data-results]").hidden = true;
    const fd = new FormData(); fd.append("file", f);
    try {
      st.job = await api(`${API}/imports?target=${st.target}`, { method: "POST", body: fd });
      msg(""); renderMapping(); step(2); history();
      SQB.toast({ title: "File read", body: `${st.job.row_count.toLocaleString()} data rows · header detected on row ${st.job.header_row + 1}` });
    } catch (err) { msg(errorBox(err)); }
    file.value = "";
  }

  /* ---------- mapping */
  async function loadTemplates() {
    try { const d = await api(`${API}/templates`); $("[data-tpl]").innerHTML = '<option value="">—</option>' + d.templates.filter((t) => t.target === st.job?.target).map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join(""); st.templates = d.templates; } catch { /* optional */ }
  }
  function renderMapping() {
    const j = st.job, spec = st.targets[j.target];
    $("[data-map-card]").hidden = false;
    $("[data-file-info]").textContent = `${j.filename} → ${spec.label} · ${j.row_count.toLocaleString()} data rows · ${j.columns.length} columns`;
    $("[data-header]").innerHTML = Array.from({ length: 10 }, (_, i) => `<option value="${i}" ${i === j.header_row ? "selected" : ""}>Row ${i + 1}</option>`).join("");
    const col = (name) => j.columns.indexOf(name);
    $("[data-map]").innerHTML = spec.fields.map((f) => `<div class="fname">${esc(f.label)}${f.required ? ' <span class="req" aria-label="required">*</span>' : ""}<small>${esc(f.type)}${f.choices ? ": " + esc(f.choices.join(", ")) : ""}</small></div>
      <label class="sr-only" for="m-${f.name}">Column for ${esc(f.label)}</label>
      <select id="m-${f.name}" data-field="${f.name}"><option value="">— not mapped —</option>${j.columns.map((c) => `<option ${j.mapping[f.name] === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>
      <span class="sample" data-sample="${f.name}"></span>`).join("");
    const sample = () => $$("[data-field]").forEach((s) => { const i = col(s.value); $(`[data-sample="${s.dataset.field}"]`).textContent = i < 0 ? "" : "e.g. " + j.sample.map((r) => r[i]).filter(Boolean).slice(0, 2).join(" · "); });
    $$("[data-field]").forEach((s) => s.addEventListener("change", () => { sample(); step(2); $("[data-results]").hidden = true; }));
    sample();
    $("[data-raw]").innerHTML = D.table(j.columns.map((c, i) => ({ label: c, render: (r) => esc(r[i] ?? "") })), j.sample, { caption: "First rows" });
    loadTemplates();
  }
  const mapping = () => Object.fromEntries($$("[data-field]").map((s) => [s.dataset.field, s.value || null]));
  $("[data-header]").addEventListener("change", async (e) => {
    try { st.job = await api(`${API}/imports/${st.job.id}/header`, { method: "POST", body: JSON.stringify({ header_row: Number(e.target.value) }) }); renderMapping(); }
    catch (err) { msg(errorBox(err)); }
  });
  $("[data-tpl]").addEventListener("change", (e) => {
    const t = (st.templates || []).find((x) => String(x.id) === e.target.value); if (!t) return;
    Object.entries(t.mapping).forEach(([k, v]) => { const s = $(`[data-field="${k}"]`); if (s && [...s.options].some((o) => o.value === v)) s.value = v || ""; });
    $$("[data-field]").forEach((s) => s.dispatchEvent(new Event("change")));
    SQB.toast({ title: "Template applied", body: t.name });
  });
  $("[data-save-tpl]").addEventListener("click", async () => {
    const name = `${st.targets[st.job.target].label} · ${st.job.filename}`.slice(0, 80);
    try { await api(`${API}/templates`, { method: "POST", body: JSON.stringify({ name, target: st.job.target, mapping: mapping() }) }); loadTemplates(); SQB.toast({ title: "Mapping template saved", body: name }); }
    catch (err) { msg(errorBox(err)); }
  });

  /* ---------- validate */
  $("[data-validate]").addEventListener("click", async () => {
    const box = $("[data-results]");
    try {
      const r = await api(`${API}/imports/${st.job.id}/validate`, { method: "POST", body: JSON.stringify({ mapping: mapping() }) });
      st.result = r; box.hidden = false; step(4); msg("");
      $("[data-v-tiles]").innerHTML = tile("Quality score", r.quality_score.toFixed(1) + "%", "valid rows ÷ data rows", "tile--lime") + `<div class="tile"><span class="tile__label">Valid rows</span><span class="tile__value">${num(r.valid_rows)}</span><div class="meter" aria-hidden="true"><i data-w="${r.quality_score}"></i></div></div>` +
        tile("Rows with problems", num(r.invalid_rows), "left out on commit") + tile("Blank rows skipped", num(r.blank_rows_skipped), "ignored");
      $$("[data-w]", box).forEach((i) => requestAnimationFrame(() => (i.style.width = i.dataset.w + "%")));
      const flat = r.errors.flatMap((e) => e.errors.map((x) => ({ row: e.row, ...x })));
      $("[data-errors-table]").innerHTML = D.table([{ key: "row", label: "Row", num: true }, { key: "field", label: "Field" }, { label: "Value", render: (x) => `<span class="mono">${esc(x.value || "(empty)")}</span>` }, { label: "Problem", render: (x) => D.chip(x.message) }], flat, { empty: "No problems found." });
      const items = Object.entries(r.errors_by_field).map(([label, value]) => ({ label, value, color: CH.C.bad }));
      if (items.length) CH.hbars($('[data-chart="fields"]'), { label: "Problems by field", items, format: (v) => num(v) }); else $('[data-chart="fields"]').innerHTML = '<div class="empty">No problems.</div>';
      const spec = st.targets[st.job.target];
      $("[data-preview]").innerHTML = D.table(spec.fields.map((f) => ({ key: f.name, label: f.label, num: f.type === "decimal" })), r.preview, { empty: "No valid rows." });
      const c = $("[data-commit]");
      if (r.valid_rows) SQB.slideConfirm(c, `Slide to commit ${r.valid_rows} rows`, commit); else c.innerHTML = '<div class="empty">Nothing to commit. Fix the file or the mapping.</div>';
      box.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) { msg(errorBox(err)); $("[data-map-card]").scrollIntoView({ block: "start" }); }
  });

  async function commit() {
    try {
      const j = await api(`${API}/imports/${st.job.id}/commit`, { method: "POST" });
      SQB.toast({ title: "Import committed", body: `${j.summary.committed_rows} rows written · ${j.filename}` });
      step(5); history();
    } catch (err) { msg(errorBox(err)); }
  }

  /* ---------- history with undo-countdown rollback */
  async function history() {
    try {
      const d = await api(`${API}/imports`);
      $('[data-count="history"]').textContent = d.imports.length || "";
      $("[data-h-tiles]").innerHTML = tile("Imports this session", num(d.imports.length), "kept for 24 hours", "tile--lime") +
        tile("Work-order records", num(d.records.work_orders || 0), "committed") + tile("Employee records", num(d.records.employees || 0), "committed") + tile("Bank lines", num(d.records.bank_lines || 0), "committed · used in receipt matching");
      const el = $("[data-history]");
      el.innerHTML = D.table([{ label: "When", render: (j) => new Date(j.created_at).toLocaleTimeString("en-GB") }, { key: "filename", label: "File" }, { label: "Target", render: (j) => esc(st.targets[j.target].label) },
        { label: "Status", render: (j) => D.chip(j.status) }, { label: "Rows", num: true, render: (j) => num(j.row_count) }, { label: "Quality", num: true, render: (j) => j.summary.quality_score != null ? j.summary.quality_score + "%" : "–" },
        { label: "Committed", num: true, render: (j) => j.summary.committed_rows ?? "–" },
        { label: "", render: (j) => j.status === "Committed" ? `<button class="btn btn--secondary btn--small" type="button" data-rb="${j.id}">Roll back</button>` : "" }], d.imports, { empty: "No imports yet in this browser session." });
      $$("[data-rb]", el).forEach((b) => b.addEventListener("click", () => {
        b.disabled = true; let undone = false;
        SQB.toast({ title: "Rolling back in 6 seconds", body: "Undo to keep the committed rows.", undo: () => { undone = true; b.disabled = false; } });
        setTimeout(async () => { if (undone) return; try { await api(`${API}/imports/${b.dataset.rb}/rollback`, { method: "POST" }); SQB.toast({ title: "Rolled back", body: "Rows from that import were removed." }); history(); records(); } catch (err) { SQB.toast({ title: "Rollback failed", body: err.message }); } }, 6000);
      }));
    } catch (err) { $("[data-history]").innerHTML = errorBox(err); }
  }

  async function records() {
    const el = $("[data-records]");
    try {
      const d = await api(`${API}/records?target=${st.recTarget}`);
      el.innerHTML = D.table(st.targets[st.recTarget].fields.map((f) => ({ key: f.name, label: f.label, num: f.type === "decimal" })), d.items, { empty: "No committed records for this target yet." });
    } catch (err) { el.innerHTML = errorBox(err); }
  }
  $$("[data-rec-target] button").forEach((b) => b.addEventListener("click", () => { $$("[data-rec-target] button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); st.recTarget = b.dataset.t; records(); }));

  SQBApp.onView((v) => { if (v === "history") history(); if (v === "records") records(); });
  $("[data-reset]").addEventListener("click", () => { st.job = null; $("[data-map-card]").hidden = true; $("[data-results]").hidden = true; msg(""); step(1); SQB.toast({ title: "Form cleared", body: "Committed imports stay in history until rolled back or expired." }); });
  $("[data-asof]").textContent = "Session data · 24 h";
  api(`${API}/targets`).then((t) => { st.targets = t; SQBApp.start(); history(); }).catch((err) => msg(errorBox(err)));
})();
