/* Building AC Monitoring prototype: one floor, one day of example readings (/api/v1/demos/ac/*).
   Alerts come from the server with the reading and the rule; possible causes are shown as possibilities only.
   Inspection records are checked by the server and kept in sessionStorage for this tab. */
(() => {
  "use strict";
  const { $, $$, api, esc, num } = window.SQB;
  const root = $("[data-ac]"); if (!root) return;
  const API = "/api/v1/demos/ac", KEY = "sqb-ac-inspections";
  const rp = (v) => "Rp " + Math.round(v).toLocaleString("id-ID");
  const st = { floor: null, show: "all", unit: location.hash.slice(1) || null, series: {} };
  const records = () => { try { return JSON.parse(sessionStorage.getItem(KEY) || "[]"); } catch (e) { return []; } };
  const saveRecords = (r) => { try { sessionStorage.setItem(KEY, JSON.stringify(r)); } catch (e) { /* storage off */ } };

  function tiles(f) {
    const t = f.totals;
    $("[data-ac-when]").textContent = `${f.building}, ${f.floor} · ${new Date(f.day + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}, as at ${f.now} · agreed hours ${f.hours}`;
    $("[data-ac-tiles]").innerHTML = [
      ["Running now", `${t.running_now} of ${t.units}`, "units drawing power at " + f.now],
      ["Electricity today", `${num(t.kwh, 1)} kWh`, "all units, from example readings"],
      ["Estimated cost today", rp(t.cost), `at ${rp(f.tariff)} per kWh`],
      ["Alerts", String(t.alerts), "each with its reading and rule"],
      ["Not enough data", String(t.insufficient), "units with a check that could not run"],
    ].map(([l, v, s]) => `<div class="ac-tile"><span>${esc(l)}</span><strong>${esc(v)}</strong><small>${esc(s)}</small></div>`).join("");
    $("[data-ac-rules]").innerHTML = f.rules.map((r) => `<li><strong>${esc(r.id)} · ${esc(r.name)}.</strong> ${esc(r.rule)}</li>`).join("");
  }

  function badge(u) {
    // data_gap is the server's one definition of "Not enough data"; the badge names which kind of gap it is
    return `${u.alerts.length ? `<span class="ac-badge ac-badge--alert">${u.alerts.length} alert${u.alerts.length > 1 ? "s" : ""}</span>` : ""}${u.data_gap ? `<span class="ac-badge ac-badge--gap" data-ac-gap>${esc(u.data_gap)}</span>` : ""}`;
  }

  function list() {
    const f = st.floor;
    const shown = f.units.filter((u) => st.show === "all" || (st.show === "alerts" ? u.alerts.length : u.data_gap));
    $("[data-ac-units]").innerHTML = shown.map((u) => `<li><button type="button" class="ac-unit" data-ac-unit="${esc(u.unit)}" aria-pressed="${u.unit === st.unit}">
      <span class="ac-unit__id">${esc(u.unit)}</span><span class="ac-unit__zone">${esc(u.zone)} · ${u.capacity_kw} kW</span>
      <span class="ac-state ac-state--${esc(u.state_now.toLowerCase().replace(/\s+/g, "-"))}">${esc(u.state_now)}</span>
      <span class="ac-unit__use">${num(u.kwh, 1)} kWh${u.kwh_is_partial ? "*" : ""} · ${rp(u.cost)}</span>${badge(u)}</button></li>`).join("")
      || '<li class="muted">No unit matches.</li>';
  }

  function chart(items, key, max, cls) {
    const W = 600, H = 120, n = items.length - 1, x = (i) => (i / n) * W, y = (v) => H - (v / max) * (H - 8);
    const segs = []; let cur = [];
    items.forEach((p, i) => { if (p[key] == null) { if (cur.length) segs.push(cur); cur = []; } else cur.push(`${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`); });
    if (cur.length) segs.push(cur);
    const gaps = []; let g0 = null;
    items.forEach((p, i) => { if (p.kw == null && g0 == null) g0 = i; if (p.kw != null && g0 != null) { gaps.push([g0, i]); g0 = null; } });
    if (g0 != null) gaps.push([g0, n]);
    return `${gaps.map(([a, b]) => `<rect class="ac-chart__gap" x="${x(a)}" y="0" width="${x(b) - x(a)}" height="${H}"/>`).join("")}
      ${segs.map((s) => `<polyline class="${cls}" points="${s.join(" ")}"/>`).join("")}`;
  }

  function charts(u, items) {
    const W = 600, H = 120, band = `<rect class="ac-chart__hours" x="${(8 / 24) * W}" y="0" width="${(10 / 24) * W}" height="${H}"/>`;
    const axis = [0, 6, 12, 18, 24].map((h) => `<text class="ac-chart__tick" x="${Math.min(W - 14, (h / 24) * W + 2)}" y="${H + 14}">${String(h).padStart(2, "0")}:00</text>`).join("");
    const kwMax = Math.max(0.5, ...items.map((p) => p.kw || 0)) * 1.1;
    let out = `<figure class="ac-chart"><figcaption>Power drawn through the day (kW). Shaded: agreed hours. Hatched: no readings.</figcaption>
      <svg viewBox="0 -4 ${W} ${H + 22}" role="img" aria-label="Power drawn by ${esc(u.unit)} through the example day">${band}${chart(items, "kw", kwMax, "ac-chart__kw")}${axis}</svg></figure>`;
    if (u.has_temp) {
      const tMax = 32;
      out += `<figure class="ac-chart"><figcaption>Return air <span class="ac-key ac-key--ret"></span> and supply air <span class="ac-key ac-key--sup"></span> (°C, scale 0-32).</figcaption>
        <svg viewBox="0 -4 ${W} ${H + 22}" role="img" aria-label="Return and supply air temperature of ${esc(u.unit)}">${band}${chart(items, "return_c", tMax, "ac-chart__ret")}${chart(items, "supply_c", tMax, "ac-chart__sup")}${axis}</svg></figure>`;
    } else {
      out += '<p class="small muted">No air temperature sensor is fitted on this unit, so the temperature rule cannot be checked.</p>';
    }
    return out;
  }

  function alertCard(u, a) {
    const recs = records().filter((r) => r.unit === u.unit && r.rule_id === a.rule_id);
    return `<article class="ac-alert"><header><span class="ac-alert__rule">${esc(a.rule_id)}</span><h4>${esc(a.rule_name)}</h4></header>
      <p class="ac-alert__reading"><strong>Reading:</strong> ${esc(a.reading)}</p>
      <p class="small"><strong>Rule:</strong> ${esc(a.rule)}</p>
      <div class="ac-alert__causes"><strong>Possible causes, not confirmed</strong><ul>${a.possible_causes.map((c) => `<li>${esc(c)}</li>`).join("")}</ul></div>
      <p class="ac-alert__check"><strong>Recommended check:</strong> ${esc(a.check)}</p>
      ${recs.map((r) => `<div class="ac-record"><strong>Inspection: ${esc(r.outcome)}</strong><p>${esc(r.technician)} checked: ${esc(r.checked)}</p><p>Found: ${esc(r.found)}</p><p class="small muted">${esc(r.note)}</p></div>`).join("")}
      <details class="ac-inspect"><summary>${recs.length ? "Add another inspection" : "Record the inspection"}</summary>
        <form data-ac-inspect data-unit="${esc(u.unit)}" data-rule="${esc(a.rule_id)}">
          <div class="field"><label for="t-${esc(u.unit + a.rule_id)}">Technician</label><input id="t-${esc(u.unit + a.rule_id)}" name="technician" required minlength="2" maxlength="60" autocomplete="off"></div>
          <div class="field"><label for="c-${esc(u.unit + a.rule_id)}">What was checked</label><textarea id="c-${esc(u.unit + a.rule_id)}" name="checked" required minlength="5" maxlength="500" rows="2">${esc(a.check)}</textarea></div>
          <div class="field"><label for="f-${esc(u.unit + a.rule_id)}">What was found</label><textarea id="f-${esc(u.unit + a.rule_id)}" name="found" required minlength="3" maxlength="500" rows="2"></textarea></div>
          <div class="field"><label for="o-${esc(u.unit + a.rule_id)}">Outcome</label><select id="o-${esc(u.unit + a.rule_id)}" name="outcome">${["Fixed", "No fault found", "Needs a part or a specialist", "Watch for another week"].map((o) => `<option>${o}</option>`).join("")}</select></div>
          <button class="btn btn--primary btn--small" type="submit">Save the inspection</button><p class="ac-form-err" role="alert"></p>
        </form></details></article>`;
  }

  async function detail() {
    const box = $("[data-ac-detail]"), u = st.floor.units.find((x) => x.unit === st.unit);
    if (!u) { box.innerHTML = '<p class="muted">Choose a unit to see its day, its alerts and the inspection record.</p>'; return; }
    if (!st.series[u.unit]) st.series[u.unit] = (await api(`${API}/units/${encodeURIComponent(u.unit)}/readings`)).items;
    const gap = u.insufficient;
    box.innerHTML = `<header class="ac-detail__head"><div><h2 class="h3-size">${esc(u.unit)} · ${esc(u.zone)}</h2>
        <p class="small muted">${u.capacity_kw} kW cassette unit · ${u.has_temp ? "air temperature sensor fitted" : "no air temperature sensor"}</p></div>
        <span class="ac-state ac-state--${esc(u.state_now.toLowerCase().replace(/\s+/g, "-"))}">${esc(u.state_now)} at ${esc(st.floor.now)}</span></header>
      <dl class="ac-facts"><div><dt>Ran today</dt><dd>${num(u.run_hours, 1)} h</dd></div><div><dt>Electricity</dt><dd>${num(u.kwh, 1)} kWh${u.kwh_is_partial ? "*" : ""}</dd></div>
        <div><dt>Estimated cost</dt><dd>${rp(u.cost)}</dd></div><div><dt>Readings received</dt><dd>${u.coverage_pct}%</dd></div></dl>
      ${u.kwh_is_partial ? '<p class="small muted">* Counted from the readings received; the hours without readings are not included.</p>' : ""}
      ${charts(u, st.series[u.unit])}
      ${gap.length ? `<div class="ac-insufficient"><h3 class="h4-size">Insufficient data</h3><ul>${gap.map((x) => `<li><strong>${esc(x.rule_id)}:</strong> ${esc(x.reading)} <span class="small muted">${esc(x.rule)}</span></li>`).join("")}</ul></div>` : ""}
      <h3 class="h4-size">${u.alerts.length ? `Alerts (${u.alerts.length})` : "No alert today"}</h3>
      ${u.alerts.length ? u.alerts.map((a) => alertCard(u, a)).join("") : '<p class="small muted">None of the rules found an unusual pattern for this unit on this day.</p>'}`;
  }

  async function load(tariff) {
    try {
      st.floor = await api(`${API}/floor?tariff=${encodeURIComponent(tariff)}`);
      tiles(st.floor); list(); await detail();
    } catch (err) {
      $("[data-ac-tiles]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`;
    }
  }

  root.addEventListener("click", (e) => {
    const b = e.target.closest("[data-ac-unit]");
    if (b) { st.unit = b.dataset.acUnit; history.replaceState(null, "", "#" + st.unit); list(); detail().then(() => { const d = $("[data-ac-detail]"); d.focus({ preventScroll: true }); if (matchMedia("(max-width: 900px)").matches) d.scrollIntoView({ block: "start" }); }); return; }
    const f = e.target.closest("[data-ac-show]");
    if (f) { st.show = f.dataset.acShow; $$("[data-ac-show]").forEach((x) => x.setAttribute("aria-pressed", String(x === f))); list(); }
  });
  root.addEventListener("submit", async (e) => {
    const form = e.target;
    if (form.matches("[data-ac-tariff-form]")) {
      e.preventDefault();
      const v = Math.round(Number($("[data-ac-tariff]").value));
      if (!(v >= 100 && v <= 10000)) { $("[data-ac-tariff]").setCustomValidity("Enter a tariff between Rp 100 and Rp 10,000 per kWh."); $("[data-ac-tariff]").reportValidity(); return; }
      $("[data-ac-tariff]").setCustomValidity(""); load(v); return;
    }
    if (form.matches("[data-ac-inspect]")) {
      e.preventDefault();
      const fd = new FormData(form), err = $(".ac-form-err", form);
      try {
        const rec = await api(`${API}/inspections`, { method: "POST", body: JSON.stringify({ unit: form.dataset.unit, rule_id: form.dataset.rule,
          technician: fd.get("technician").trim(), checked: fd.get("checked").trim(), found: fd.get("found").trim(), outcome: fd.get("outcome") }) });
        saveRecords([...records(), rec]); await detail();
        if (SQB.toast) SQB.toast({ title: "Inspection saved", body: `${rec.unit} · ${rec.outcome}` });
      } catch (ex) { err.textContent = ex.errors?.length ? ex.errors.map((x) => x.message).join(" ") : ex.message; }
    }
  });
  addEventListener("hashchange", () => { const v = location.hash.slice(1); if (st.floor?.units.some((u) => u.unit === v)) { st.unit = v; list(); detail(); } });
  load(Number($("[data-ac-tariff]").value) || 1450);
})();
