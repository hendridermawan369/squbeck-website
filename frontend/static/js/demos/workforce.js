/* Workforce demo (app shell). Server: /api/v1/demos/workforce/*. Read-only. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, date } = window.SQB;
  const D = window.SQBDemo, CH = window.SQBChart;
  if (!$("[data-app]") || !$("#v-people")) return;
  const API = "/api/v1/demos/workforce";
  const state = { as_of: "", group: "", location: "", page: 1, leavePage: 1, maxDate: "" };
  const qs = (extra = {}) => { const p = new URLSearchParams(); Object.entries({ as_of: state.as_of, group: state.group, location: state.location, ...extra }).forEach(([k, v]) => v !== "" && v != null && p.set(k, v)); return p.toString(); };
  const fail = (el, err) => { el.innerHTML = `<div class="alert alert--error" role="alert">${esc(err.message)}</div>`; };
  const tile = (label, value, sub, cls = "", delta = "") => `<div class="tile ${cls}"><span class="tile__label">${esc(label)}</span><span class="tile__value">${value}</span><span class="tile__sub">${delta}${sub}</span></div>`;
  const items = (arr, color) => arr.map((x) => ({ label: x.label, value: x.count, color }));

  const overview = async () => {
    const k = $("[data-tiles]");
    try {
      const d = await api(`${API}/summary?${qs()}`);
      $("[data-on]").textContent = date(d.as_of);
      const delta = d.headcount - d.headcount_12m_ago;
      k.innerHTML = [
        tile("Headcount", num(d.headcount), "vs 12 months earlier", "tile--lime", `<span class="delta ${delta >= 0 ? "delta--up" : "delta--down"}">${delta >= 0 ? "+" : ""}${num(delta)}</span> `),
        tile("Hires", num(d.hires_12m), "in the 12 months to the date"),
        tile("Exits", num(d.exits_12m), `${num(d.voluntary_exits_12m)} voluntary resignations`),
        tile("Turnover rate", d.turnover_rate_12m.toFixed(1) + "%", "exits ÷ average headcount", "", d.turnover_rate_12m > 15 ? '<span class="delta delta--warn">above 15%</span> ' : ""),
        tile("Average tenure", d.avg_tenure_years == null ? "–" : d.avg_tenure_years.toFixed(1) + " yrs", "active employees"),
      ].join("");
      const labels = d.movement.map((m) => new Date(m.month + "-01T00:00:00").toLocaleDateString("en-GB", { month: "short", year: "2-digit" }));
      CH.bars($('[data-chart="move"]'), { label: "Monthly hires and exits with month-end headcount", labels, format: (v) => num(v),
        series: [{ name: "Hires", values: d.movement.map((m) => m.hires), color: CH.C.lime }, { name: "Exits", values: d.movement.map((m) => m.exits), color: CH.C.bad }],
        line: { name: "Headcount", values: d.movement.map((m) => m.headcount), color: CH.C.ink, format: (v) => num(v) } });
      $('[data-table="move"]').innerHTML = D.table([{ key: "month", label: "Month" }, { key: "hires", label: "Hires", num: true }, { key: "exits", label: "Exits", num: true }, { label: "Headcount", num: true, render: (r) => num(r.headcount) }], d.movement);
      CH.hbars($('[data-chart="dept"]'), { label: "Headcount by department", items: items(d.by_department, CH.C.forest), format: (v) => num(v) });
      CH.hbars($('[data-chart="loc"]'), { label: "Headcount by location", items: items(d.by_location, CH.C.lime), format: (v) => num(v) });
      CH.hbars($('[data-chart="exits"]'), { label: "Exit reasons in the last 12 months", items: d.exit_reasons_12m.length ? items(d.exit_reasons_12m, CH.C.bad) : [{ label: "No exits", value: 0 }], format: (v) => num(v) });
      $("[data-emptype]").textContent = d.by_employment_type.map((x) => `${x.label} ${num(x.count)}`).join(" · ");
    } catch (err) { fail(k, err); }
  };

  const people = async () => {
    const el = $("[data-people]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      const d = await api(`${API}/employees?${qs({ q: $("[data-e-q]").value.trim(), department: $("[data-e-dept]").value, status: $("[data-e-status]").value, page: state.page, size: 20 })}`);
      el.innerHTML = D.table([{ label: "ID", render: (r) => `<button class="rowlink" type="button" data-emp="${esc(r.employee_id)}">${esc(r.employee_id)}</button>` }, { label: "Name", render: (r) => `<span class="avatar avatar--sm" aria-hidden="true">${esc(r.full_name.split(" ").map((x) => x[0]).slice(0, 2).join(""))}</span> ${esc(r.full_name)}` },
        { key: "job_title", label: "Job title" }, { key: "department", label: "Department" }, { key: "location", label: "Location" }, { key: "employment_type", label: "Type" },
        { label: "Joined", render: (r) => date(r.join_date) }, { label: "Tenure", num: true, render: (r) => r.tenure_years.toFixed(1) + " y" }, { label: "Status", render: (r) => D.chip(r.status_on_date) }], d.items, { caption: "Employees" });
      el.append(D.pager(d.total, d.page, d.size, (p) => { state.page = p; people(); }));
    } catch (err) { fail(el, err); }
  };

  const leave = async () => {
    const el = $("[data-leave-table]"); el.innerHTML = '<p class="loading">Loading…</p>';
    try {
      const d = await api(`${API}/leave?${new URLSearchParams({ ...(state.location ? { location: state.location } : {}), page: state.leavePage, size: 15 })}`);
      $("[data-asof-2]").textContent = date(d.as_of); $('[data-count="risk"]').textContent = num(d.employees_with_risk);
      $("[data-leave-tiles]").innerHTML = [
        tile("Available days", num(d.total_available_days, 1), `${num(d.employees)} active employees`, "tile--lime"),
        tile("Carry-forward at risk", num(d.total_carryover_at_risk, 1) + " days", `${num(d.employees_with_risk)} employees · expires 31 Dec`, "", d.employees_with_risk ? '<span class="delta delta--warn">act before year end</span> ' : ""),
        tile("Over 10 days available", num(d.employees_over_10_days), "candidates for a leave plan"),
        tile("Pending requests", num(d.pending_days, 1) + " days", "reserved, awaiting approval"),
      ].join("");
      CH.bars($('[data-chart="leave"]'), { label: "Employees by available leave days", labels: d.distribution.map((x) => x.label), series: [{ name: "Employees", values: d.distribution.map((x) => x.count), color: CH.C.lime }], format: (v) => num(v), height: 240 });
      $('[data-table="leave"]').innerHTML = D.table([{ key: "label", label: "Available days" }, { key: "count", label: "Employees", num: true }], d.distribution);
      el.innerHTML = D.table([{ key: "employee_id", label: "ID" }, { key: "full_name", label: "Name" }, { key: "department", label: "Department" },
        { key: "entitlement_days", label: "Entitlement", num: true }, { key: "carried_forward_days", label: "Carried fwd", num: true }, { key: "accrued_days", label: "Accrued", num: true },
        { key: "used_days", label: "Used", num: true }, { key: "reserved_pending_days", label: "Pending", num: true }, { key: "available_days", label: "Available", num: true },
        { label: "At risk", num: true, render: (r) => r.carryover_at_risk > 0 ? D.chip(r.carryover_at_risk + " days") : "0" }], d.items, { caption: "Annual leave balances, highest risk first" });
      el.append(D.pager(d.total, d.page, d.size, (p) => { state.leavePage = p; leave(); }));
    } catch (err) { fail(el, err); }
  };

  const loaders = { overview, people, leave };
  let current = "overview";
  SQBApp.onView((v) => { current = v; loaders[v]?.(); });
  const reload = () => { state.page = state.leavePage = 1; loaders[current]?.(); };
  const dateInput = $("[data-wf-date]");
  const syncQuick = () => { $$("[data-quick-dates] button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.d === state.as_of))); $("[data-quick-dates]")._place?.(); };
  dateInput.addEventListener("change", () => { if (dateInput.value && dateInput.checkValidity()) { state.as_of = dateInput.value; syncQuick(); reload(); } });
  $$("[data-wf-filter]").forEach((s) => s.addEventListener("change", () => { state[s.dataset.wfFilter] = s.value; reload(); }));
  let t; $("[data-e-q]").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { state.page = 1; people(); }, 250); });
  $("[data-e-dept]").addEventListener("change", () => { state.page = 1; people(); });
  $("[data-e-status]").addEventListener("change", () => { state.page = 1; people(); });
  $("[data-reset]").addEventListener("click", () => { state.as_of = state.maxDate; state.group = state.location = ""; dateInput.value = state.maxDate; $$("[data-wf-filter]").forEach((s) => (s.value = "")); $("[data-e-q]").value = ""; syncQuick(); reload(); SQB.toast({ title: "Demo reset", body: "Filters cleared." }); });

  api(`${API}/filters`).then((f) => {
    state.maxDate = f.max_date; state.as_of = f.max_date;
    dateInput.min = f.min_date; dateInput.max = f.max_date; dateInput.value = f.max_date;
    $("[data-asof]").textContent = "Data as of " + date(f.max_date);
    $("#w-group").insertAdjacentHTML("beforeend", f.groups.map((x) => `<option>${esc(x)}</option>`).join(""));
    $("#w-loc").insertAdjacentHTML("beforeend", f.locations.map((x) => `<option>${esc(x)}</option>`).join(""));
    $("[data-e-dept]").insertAdjacentHTML("beforeend", f.departments.map((x) => `<option>${esc(x)}</option>`).join(""));
    const y = Number(f.max_date.slice(0, 4));
    const q = $("[data-quick-dates]");
    q.innerHTML = [[f.max_date, "Latest"], [`${y - 1}-12-31`, `Dec ${y - 1}`], [`${y - 2}-12-31`, `Dec ${y - 2}`], [`${y - 4}-12-31`, `Dec ${y - 4}`]]
      .map(([d, l]) => `<button type="button" data-d="${d}" aria-pressed="false">${l}</button>`).join("");
    SQB.liquid(q);
    $$("button", q).forEach((b) => b.addEventListener("click", () => { state.as_of = b.dataset.d; dateInput.value = b.dataset.d; syncQuick(); reload(); }));
    syncQuick(); SQBApp.start();
  }).catch((err) => fail($("[data-tiles]"), err));
})();
