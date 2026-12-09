/* Workforce demo. Server: /api/v1/demos/workforce/*. Read-only. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, date } = window.SQB;
  const D = window.SQBDemo;
  if (!$("[data-wf]")) return;
  const API = "/api/v1/demos/workforce";
  const state = { as_of: "", group: "", location: "", page: 1, leavePage: 1, maxDate: "" };
  const qs = (extra = {}) => { const p = new URLSearchParams(); Object.entries({ as_of: state.as_of, group: state.group, location: state.location, ...extra }).forEach(([k, v]) => v !== "" && v != null && p.set(k, v)); return p.toString(); };
  const fail = (el, err) => { el.innerHTML = `<div class="alert alert--error" role="alert">${esc(err.message)}</div>`; };
  const kpi = (label, value, sub, cls = "") => `<div class="kpi ${cls}"><span class="kpi__label">${esc(label)}</span><span class="kpi__value">${value}</span><span class="kpi__sub">${sub}</span></div>`;

  const overview = async () => {
    const k = $("[data-kpis]");
    try {
      const d = await api(`${API}/summary?${qs()}`);
      const delta = d.headcount - d.headcount_12m_ago;
      k.innerHTML = [
        kpi("Headcount", num(d.headcount), `on ${date(d.as_of)} · ${delta >= 0 ? "+" : ""}${num(delta)} vs 12 months earlier`),
        kpi("Hires", num(d.hires_12m), "in the 12 months to the reporting date"),
        kpi("Exits", num(d.exits_12m), `${num(d.voluntary_exits_12m)} voluntary resignations`),
        kpi("Turnover rate", d.turnover_rate_12m.toFixed(1) + "%", "exits ÷ average headcount, 12 months", d.turnover_rate_12m > 15 ? "kpi--warn" : ""),
        kpi("Average tenure", d.avg_tenure_years == null ? "–" : d.avg_tenure_years.toFixed(1) + " yrs", "active employees on the date"),
      ].join("");
      const labels = d.movement.map((m) => new Date(m.month + "-01T00:00:00").toLocaleDateString("en-GB", { month: "short", year: "2-digit" }));
      D.chart("c-move", { type: "bar", data: { labels, datasets: [
        { label: "Hires", data: d.movement.map((m) => m.hires), backgroundColor: D.COLORS.petrol, yAxisID: "y", order: 2 },
        { label: "Exits", data: d.movement.map((m) => m.exits), backgroundColor: D.COLORS.bad, yAxisID: "y", order: 3 },
        { label: "Headcount (month end)", data: d.movement.map((m) => m.headcount), type: "line", borderColor: D.COLORS.ink, backgroundColor: D.COLORS.ink, yAxisID: "y1", tension: .2, pointRadius: 0, order: 1 }] },
        options: { scales: { y: { beginAtZero: true, grid: { color: D.COLORS.grid }, title: { display: true, text: "people per month" } }, y1: { position: "right", grid: { display: false }, title: { display: true, text: "headcount" } }, x: { grid: { display: false } } } } });
      $('[data-table="move"]').innerHTML = D.table([{ key: "month", label: "Month" }, { key: "hires", label: "Hires", num: true }, { key: "exits", label: "Exits", num: true }, { label: "Headcount", num: true, render: (r) => num(r.headcount) }], d.movement);
      D.bars($("[data-dept]"), d.by_department);
      D.bars($("[data-loc]"), d.by_location);
      D.bars($("[data-exits]"), d.exit_reasons_12m.length ? d.exit_reasons_12m : [{ label: "No exits", count: 0 }]);
      $("[data-emptype]").textContent = d.by_employment_type.map((x) => `${x.label} ${num(x.count)}`).join(" · ");
    } catch (err) { fail(k, err); }
  };

  const people = async () => {
    const el = $("[data-people]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      const d = await api(`${API}/employees?${qs({ q: $("[data-e-q]").value.trim(), department: $("[data-e-dept]").value, status: $("[data-e-status]").value, page: state.page, size: 20 })}`);
      el.innerHTML = D.table([{ key: "employee_id", label: "ID" }, { key: "full_name", label: "Name" }, { key: "job_title", label: "Job title" }, { key: "department", label: "Department" },
        { key: "location", label: "Location" }, { key: "employment_type", label: "Type" }, { label: "Joined", render: (r) => date(r.join_date) },
        { label: "Tenure", num: true, render: (r) => r.tenure_years.toFixed(1) + " y" }, { label: `Status on ${date(d.as_of)}`, render: (r) => D.chip(r.status_on_date) }], d.items, { caption: "Employees" });
      el.append(D.pager(d.total, d.page, d.size, (p) => { state.page = p; people(); }));
    } catch (err) { fail(el, err); }
  };

  const leave = async () => {
    const el = $("[data-leave-table]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      const d = await api(`${API}/leave?${new URLSearchParams({ ...(state.location ? { location: state.location } : {}), page: state.leavePage, size: 15 })}`);
      $("[data-asof-2]").textContent = date(d.as_of);
      $("[data-leave-kpis]").innerHTML = [
        kpi("Available days", num(d.total_available_days, 1), `${num(d.employees)} active employees`),
        kpi("Carry-forward at risk", num(d.total_carryover_at_risk, 1), `${num(d.employees_with_risk)} employees · expires 31 Dec`, d.employees_with_risk ? "kpi--warn" : ""),
        kpi("Over 10 days available", num(d.employees_over_10_days), "candidates for a leave plan"),
        kpi("Pending requests", num(d.pending_days, 1), "days reserved, awaiting approval"),
      ].join("");
      D.chart("c-leave", { type: "bar", data: { labels: d.distribution.map((x) => x.label + " days"), datasets: [{ label: "Employees", data: d.distribution.map((x) => x.count), backgroundColor: D.COLORS.petrol }] },
        options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, grid: { color: D.COLORS.grid } }, x: { grid: { display: false } } } } });
      $('[data-table="leave"]').innerHTML = D.table([{ key: "label", label: "Available days" }, { key: "count", label: "Employees", num: true }], d.distribution);
      el.innerHTML = D.table([{ key: "employee_id", label: "ID" }, { key: "full_name", label: "Name" }, { key: "department", label: "Department" },
        { key: "entitlement_days", label: "Entitlement", num: true }, { key: "carried_forward_days", label: "Carried fwd", num: true }, { key: "accrued_days", label: "Accrued", num: true },
        { key: "used_days", label: "Used", num: true }, { key: "reserved_pending_days", label: "Pending", num: true }, { key: "available_days", label: "Available", num: true },
        { label: "At risk", num: true, render: (r) => r.carryover_at_risk > 0 ? `<strong>${r.carryover_at_risk}</strong>` : "0" }], d.items, { caption: "Annual leave balances, highest risk first" });
      el.append(D.pager(d.total, d.page, d.size, (p) => { state.leavePage = p; leave(); }));
    } catch (err) { fail(el, err); }
  };

  const loaders = { overview, people, leave };
  let current = "overview";
  D.tabs((name) => { current = name; loaders[name](); });
  const reload = () => { state.page = state.leavePage = 1; loaders[current](); if (current !== "overview") overview(); };
  const dateInput = $("[data-wf-date]");
  dateInput.addEventListener("change", () => { if (dateInput.value && dateInput.checkValidity()) { state.as_of = dateInput.value; reload(); } });
  $$("[data-wf-filter]").forEach((s) => s.addEventListener("change", () => { state[s.dataset.wfFilter] = s.value; reload(); }));
  let t; $("[data-e-q]").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { state.page = 1; people(); }, 250); });
  $("[data-e-dept]").addEventListener("change", () => { state.page = 1; people(); });
  $("[data-e-status]").addEventListener("change", () => { state.page = 1; people(); });
  $("[data-reset]").addEventListener("click", () => { state.as_of = state.maxDate; state.group = state.location = ""; dateInput.value = state.maxDate; $$("[data-wf-filter]").forEach((s) => (s.value = "")); $("[data-e-q]").value = ""; reload(); });

  api(`${API}/filters`).then((f) => {
    state.maxDate = f.max_date; state.as_of = f.max_date;
    dateInput.min = f.min_date; dateInput.max = f.max_date; dateInput.value = f.max_date;
    $("[data-asof]").textContent = "data as of " + date(f.max_date);
    $("#w-group").insertAdjacentHTML("beforeend", f.groups.map((x) => `<option>${esc(x)}</option>`).join(""));
    $("#w-loc").insertAdjacentHTML("beforeend", f.locations.map((x) => `<option>${esc(x)}</option>`).join(""));
    $("[data-e-dept]").insertAdjacentHTML("beforeend", f.departments.map((x) => `<option>${esc(x)}</option>`).join(""));
    const y = Number(f.max_date.slice(0, 4));
    const quick = [[f.max_date, "Latest data"], [`${y - 1}-12-31`, `31 Dec ${y - 1}`], [`${y - 2}-12-31`, `31 Dec ${y - 2}`], [`${y - 4}-12-31`, `31 Dec ${y - 4}`]];
    $("[data-quick-dates]").innerHTML = '<span class="muted">Jump to:</span>' + quick.map(([d, l]) => `<button class="btn btn--ghost btn--small" type="button" data-d="${d}">${l}</button>`).join("");
    $$("[data-d]").forEach((b) => b.addEventListener("click", () => { state.as_of = b.dataset.d; dateInput.value = b.dataset.d; reload(); }));
    overview();
    if (current !== "overview") loaders[current]();
  }).catch((err) => fail($("[data-kpis]"), err));
})();
