/* Solution Builder: 8 steps, client-side checks, server-side validation is authoritative. */
(() => {
  "use strict";
  const { $, $$, api, esc, errorBox, download } = window.SQB;
  const root = $("[data-builder]"); if (!root) return;
  const form = $("#builder-form"), errors = $("[data-errors]"), panels = $$("[data-step]", form), stepsNav = $$("[data-steps] li");
  const prev = $("[data-prev]"), next = $("[data-next]"), submit = $("[data-submit]"), done = $("[data-done]");
  const DRAFT_KEY = "sqb-builder-draft-v1";
  const TOTAL = panels.length;
  let step = 1, lastMarkdown = "";

  /* ---------- module picker */
  const modBoxes = $$('input[name="modules"]', form);
  const basket = $("[data-basket]");
  const refreshBasket = () => {
    const picked = modBoxes.filter((b) => b.checked);
    const areas = [...new Set(picked.map((b) => b.dataset.area))];
    basket.textContent = picked.length ? `${picked.length} module${picked.length > 1 ? "s" : ""} from ${areas.length} area${areas.length > 1 ? "s" : ""}: ${areas.join(", ")}` +
      (areas.length > 1 ? " (cross-area combination)" : "") : "No modules selected.";
    $$("[data-suite-block]", form).forEach((d) => { const n = $$('input[name="modules"]:checked', d).length; $("[data-count]", d).textContent = n ? `${n} selected` : ""; });
  };
  modBoxes.forEach((b) => b.addEventListener("change", refreshBasket));
  $("[data-clear]").addEventListener("click", () => { modBoxes.forEach((b) => (b.checked = false)); refreshBasket(); });
  $("[data-expand]").addEventListener("click", (e) => { const open = e.target.textContent.startsWith("Expand"); $$("[data-suite-block]", form).forEach((d) => (d.open = open)); e.target.textContent = open ? "Collapse all" : "Expand all"; });
  $("[data-mod-filter]").addEventListener("input", (e) => {
    const t = e.target.value.trim().toLowerCase();
    $$("[data-suite-block]", form).forEach((d) => {
      let any = false;
      $$("[data-mod-text]", d).forEach((l) => { const ok = !t || l.dataset.modText.includes(t); l.hidden = !ok; any = any || ok; });
      d.hidden = !any; if (t && any) d.open = true;
    });
  });
  const custom = $("[data-custom]"), customField = $("[data-custom-field]");
  custom.addEventListener("change", () => (customField.hidden = !custom.checked));

  /* ---------- MCP */
  const mcpDetails = $("[data-mcp-details]");
  const syncMcp = () => (mcpDetails.hidden = (form.querySelector('input[name="mcp_mode"]:checked') || {}).value === "none");
  $$('input[name="mcp_mode"]', form).forEach((r) => r.addEventListener("change", syncMcp));

  /* ---------- kind label */
  const kindLabel = $("[data-kind-label]");
  const syncKind = () => { const k = form.querySelector('input[name="kind"]:checked').value; kindLabel.textContent = k === "proposal" ? "Describe your project · request a proposal" : "Describe your project · brief"; submit.firstChild.textContent = k === "proposal" ? "Submit proposal request " : "Submit brief "; };
  $$('input[name="kind"]', form).forEach((r) => r.addEventListener("change", syncKind));

  /* ---------- payload */
  const vals = (name) => $$(`input[name="${name}"]:checked`, form).map((i) => i.value);
  const v = (name) => { const el = form.elements[name]; const x = el && typeof el.value === "string" ? el.value.trim() : ""; return x || null; };
  const payload = () => ({
    kind: form.querySelector('input[name="kind"]:checked').value,
    selection: { line: form.querySelector('input[name="line"]:checked').value || null, modules: vals("modules"), custom: custom.checked, custom_description: v("custom_description") },
    profile: { company: v("company") || "", country: v("country") || "", industry: v("industry") || "", company_size: v("company_size") || "1-10",
      system_users: Number(v("system_users") || 0), current_process: v("current_process") || "", existing_software: v("existing_software"), branches: v("branches"), jurisdiction: v("jurisdiction") },
    data_sources: vals("data_sources"), features: vals("features"),
    dashboard: { types: vals("dash_types"), theme: v("theme") || "Light", brand_colors: v("brand_colors"), density: v("density") || "Comfortable", charts: vals("charts") },
    reporting: { frequency: v("frequency") || "Monthly", formats: vals("formats"), approval: form.approval.checked, email_distribution: form.email_distribution.checked, existing_template: form.existing_template.checked },
    scope: { budget: v("budget") || "Not sure yet", timeline: v("timeline") || "Exploring, no date", deployment: v("deployment") || "Not sure yet", additional: v("additional"),
      pilot: { workflow: v("p_workflow"), branch: v("p_branch"), job_type: v("p_job_type"), billing_cycle: v("p_billing_cycle"), baseline_metric: v("p_baseline"), reviewers: v("p_reviewers") } },
    mcp: { mode: form.querySelector('input[name="mcp_mode"]:checked').value, ai_hosts: vals("mcp_hosts"), data_and_tools: v("mcp_tools"), permissions: vals("mcp_perms"),
      human_approval: v("mcp_approval"), hosting_notes: v("mcp_hosting"), support: v("mcp_support") || "Not needed" },
    contact: { name: v("name") || "", email: v("email") || "", role: v("role"), phone: v("phone"), consent: form.consent.checked },
    website: v("website"),
  });

  /* ---------- per-step client checks (the server re-validates everything) */
  const checkStep = (n) => {
    const panel = panels[n - 1]; const problems = [];
    $$("[aria-invalid]", panel).forEach((el) => el.removeAttribute("aria-invalid"));
    $$("input, select, textarea", panel).forEach((el) => { if (el.willValidate && !el.closest("[hidden]") && !el.checkValidity()) { el.setAttribute("aria-invalid", "true"); problems.push({ field: el.labels?.[0]?.textContent.replace("*", "").trim() || el.name, message: el.validationMessage, el }); } });
    if (n === 1) {
      const p = payload().selection;
      if (!p.line && !p.modules.length && !(p.custom && p.custom_description)) problems.push({ field: "Selection", message: "Choose a business line, at least one module, or describe a custom application." });
    }
    if (n === 7) {
      const m = payload().mcp;
      if (m.mode !== "none" && !m.permissions.length) problems.push({ field: "MCP", message: "Choose at least one permission level, or select No MCP." });
      if (m.permissions.includes("write") && !m.human_approval) { problems.push({ field: "MCP", message: "Describe which write actions need human approval." }); $("#mcp_approval").setAttribute("aria-invalid", "true"); }
    }
    if (problems.length) {
      errors.innerHTML = errorBox({ message: "Please fix the following before continuing.", errors: problems.map(({ field, message }) => ({ field, message })) });
      (problems.find((p) => p.el)?.el || errors).focus?.();
      return false;
    }
    errors.innerHTML = ""; return true;
  };

  const show = async (n, focus = true) => {
    step = Math.max(1, Math.min(TOTAL, n));
    panels.forEach((p) => (p.hidden = Number(p.dataset.step) !== step));
    stepsNav.forEach((li, i) => { if (i + 1 === step) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current"); li.classList.toggle("done", i + 1 < step); });
    prev.hidden = step === 1; next.hidden = step === TOTAL; submit.hidden = step !== TOTAL;
    if (focus) { const h = $("h2", panels[step - 1]); h.focus({ preventScroll: true }); root.scrollIntoView({ behavior: "smooth", block: "start" }); }
    if (step === TOTAL) await preview();
  };

  const preview = async () => {
    const box = $("[data-brief]"); box.textContent = "Generating preview…";
    try { const r = await api("/api/v1/briefs/preview", { method: "POST", body: JSON.stringify(payload()) }); lastMarkdown = r.markdown; box.textContent = r.markdown; errors.innerHTML = ""; }
    catch (err) { box.textContent = "Preview unavailable until the issues above are fixed."; errors.innerHTML = errorBox(err); }
  };

  next.addEventListener("click", () => { if (checkStep(step)) show(step + 1); });
  prev.addEventListener("click", () => show(step - 1));
  $$("[data-goto]").forEach((b) => b.addEventListener("click", () => {
    const target = Number(b.dataset.goto);
    if (target > step) { for (let i = step; i < target; i++) { if (!checkStep(i)) { show(i); return; } } }
    show(target);
  }));

  $("[data-download-md]").addEventListener("click", () => lastMarkdown && download("SQUBECK-project-brief.md", lastMarkdown, "text/markdown"));
  $("[data-download-pdf]").addEventListener("click", async (e) => {
    e.target.disabled = true;
    try {
      const res = await fetch("/api/v1/briefs/pdf", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload()) });
      if (!res.ok) throw Object.assign(new Error("Could not create the PDF. Check the highlighted fields."), await res.json().catch(() => ({})));
      download("SQUBECK-project-brief.pdf", await res.blob());
    } catch (err) { errors.innerHTML = errorBox(err); } finally { e.target.disabled = false; }
  });

  /* ---------- drafts (localStorage, this browser only; contact details are not saved) */
  const serialise = () => {
    const data = {};
    Array.from(form.elements).forEach((el) => {
      if (!el.name || ["name", "email", "phone", "role", "consent", "website"].includes(el.name)) return;
      if (el.type === "checkbox") { (data[el.name] ||= []); if (el.checked) data[el.name].push(el.value); }
      else if (el.type === "radio") { if (el.checked) data[el.name] = el.value; }
      else data[el.name] = el.value;
    });
    return data;
  };
  const restore = (data) => {
    Array.from(form.elements).forEach((el) => {
      if (!el.name || !(el.name in data)) return;
      if (el.type === "checkbox") el.checked = (data[el.name] || []).includes(el.value);
      else if (el.type === "radio") el.checked = data[el.name] === el.value;
      else el.value = data[el.name];
    });
  };
  $("[data-save-draft]").addEventListener("click", (e) => {
    try { localStorage.setItem(DRAFT_KEY, JSON.stringify(serialise())); e.target.textContent = "Draft saved in this browser"; }
    catch { e.target.textContent = "Draft could not be saved (storage blocked)"; }
  });

  /* ---------- submit */
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    for (let i = 1; i < TOTAL; i++) if (!checkStep(i)) { show(i); return; }
    submit.disabled = true;
    try {
      const body = payload();
      const res = await api("/api/v1/inquiries/project", { method: "POST", body: JSON.stringify(body) });
      try { localStorage.removeItem(DRAFT_KEY); } catch { /* ignore */ }
      form.hidden = true; $(".steps").parentElement.hidden = true; done.hidden = false;
      done.innerHTML = `<div class="confirm" tabindex="-1"><span class="eyebrow">${body.kind === "proposal" ? "Proposal request" : "Brief"} received</span>
        <p class="ref">${esc(res.reference)}</p><p>Your brief is stored under this reference. We reply to <strong>${esc(body.contact.email)}</strong>, usually with a few questions or a time for a short call.</p>
        ${body.mcp.mode !== "none" ? "<p class='small muted'>Your MCP requirements are recorded for discovery. No MCP server has been created.</p>" : ""}
        <div class="btn-row"><button class="btn btn--secondary btn--small" type="button" data-dl>Download your brief</button><a class="btn btn--ghost" href="/portfolio">See completed work</a></div></div>`;
      $("[data-dl]", done).addEventListener("click", () => download(`${res.reference}.md`, res.brief_markdown, "text/markdown"));
      $(".confirm", done).focus();
    } catch (err) { errors.innerHTML = errorBox(err); errors.scrollIntoView({ block: "center" }); }
    finally { submit.disabled = false; }
  });

  /* ---------- prefill: draft first, then query string (?line= ?suite= ?capability= ?modules= ?kind=) */
  try { const d = JSON.parse(localStorage.getItem(DRAFT_KEY) || "null"); if (d) restore(d); } catch { /* ignore */ }
  const qs = new URLSearchParams(location.search);
  if (qs.get("kind") === "proposal") form.querySelector('input[name="kind"][value="proposal"]').checked = true;
  if (qs.get("line")) { const r = form.querySelector(`input[name="line"][value="${CSS.escape(qs.get("line"))}"]`); if (r) r.checked = true; }
  if (qs.get("suite")) { const d = form.querySelector(`[data-suite-block="${CSS.escape(qs.get("suite"))}"]`); if (d) d.open = true; }
  if (qs.get("capability")) { const b = form.querySelector(`input[value="capability:${CSS.escape(qs.get("capability"))}"]`); if (b) b.checked = true; }
  (qs.get("modules") || "").split(",").filter(Boolean).forEach((id) => { const b = form.querySelector(`input[name="modules"][value="${CSS.escape(id)}"]`); if (b) b.checked = true; });
  custom.dispatchEvent(new Event("change")); syncMcp(); syncKind(); refreshBasket(); show(1, false);
})();
