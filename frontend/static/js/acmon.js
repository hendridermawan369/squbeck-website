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
  let detailRequest = 0;
  const records = () => { try { return JSON.parse(sessionStorage.getItem(KEY) || "[]"); } catch (e) { return []; } };
  const saveRecords = (r) => { try { sessionStorage.setItem(KEY, JSON.stringify(r)); } catch (e) { /* storage off */ } };

  const fmtMin = (m) => (m >= 60 ? `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}` : `${m} min`);

  function tiles(f) {
    const t = f.totals;
    $("[data-ac-when]").textContent = `${f.building}, ${f.floor} · ${new Date(f.day + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}, as at ${f.now} · agreed hours ${f.hours}`;
    $("[data-ac-tiles]").innerHTML = [
      ["Running now", `${t.running_now} of ${t.units}`, "units drawing power at " + f.now],
      // these add up the readings received; when a unit has missing intervals the tiles say so and name it
      [t.kwh_is_partial ? "Electricity recorded today" : "Electricity today", `${num(t.kwh, 1)} kWh${t.kwh_is_partial ? "*" : ""}`,
        t.kwh_is_partial ? `partial: ${fmtMin(t.missing_minutes)} missing on ${t.partial_units.join(", ")}, not counted` : "all units, from example readings"],
      [t.kwh_is_partial ? "Estimated cost, recorded use" : "Estimated cost today", `${rp(t.cost)}${t.kwh_is_partial ? "*" : ""}`,
        `at ${rp(f.tariff)} per kWh${t.kwh_is_partial ? "; missing intervals excluded" : ""}`],
      ["Alerts", String(t.alerts), "each with its reading and rule"],
      ["Not enough data", String(t.insufficient), "units with a check that could not run"],
    ].map(([l, v, s]) => `<div class="ac-tile"><span>${esc(l)}</span><strong>${esc(v)}</strong><small>${esc(s)}</small></div>`).join("");
    $("[data-ac-rules]").innerHTML = f.rules.map((r) => `<li><strong>${esc(r.id)} · ${esc(r.name)}.</strong> ${esc(r.rule)}</li>`).join("");
  }

  function badge(u) {
    // data_gap is the server's one definition of "Not enough data"; the badge names which kind of gap it is
    return `${u.alerts.length ? `<span class="ac-badge ac-badge--alert">${u.alerts.length} alert${u.alerts.length > 1 ? "s" : ""}</span>` : ""}${u.data_gap ? `<span class="ac-badge ac-badge--gap" data-ac-gap>${esc(u.data_gap)}</span>` : ""}`;
  }

  function cases() {
    const box = $("[data-ac-cases]");
    box.innerHTML = st.floor.cases.map((item) => {
      const recs = records().filter((r) => r.unit === item.unit);
      const state = recs.length ? "Inspection recorded" : item.review;
      return `<button type="button" class="ac-case" data-ac-case="${esc(item.unit)}" aria-current="${item.unit === st.unit}">
        <span class="ac-case__asset">${esc(item.unit)}<small>${esc(item.zone)}</small></span>
        <span class="ac-case__why">${esc(item.why)}<small>${esc(item.observations.map((x) => x.rule_id).join(" + "))} · ${item.coverage_pct}% of readings received</small></span>
        <span class="ac-case__state">${esc(state)}</span>
      </button>`;
    }).join("");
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

  // Charts are drawn at the width they are shown at, so their labels stay readable on a phone.
  // L is the space kept on the left for the numbered y-axis.
  const L = 38, H = 120;
  const niceMax = (v) => { const step = v <= 1 ? 0.25 : v <= 2 ? 0.5 : v <= 5 ? 1 : 2; return Math.ceil(v / step) * step; };

  function chart(items, key, max, cls, W) {
    const n = items.length - 1, x = (i) => L + (i / n) * (W - L), y = (v) => H - (v / max) * H;
    const segs = []; let cur = [];
    items.forEach((p, i) => { if (p[key] == null) { if (cur.length) segs.push(cur); cur = []; } else cur.push(`${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`); });
    if (cur.length) segs.push(cur);
    const gaps = []; let g0 = null;
    items.forEach((p, i) => { if (p.kw == null && g0 == null) g0 = i; if (p.kw != null && g0 != null) { gaps.push([g0, i]); g0 = null; } });
    if (g0 != null) gaps.push([g0, n]);
    return `${gaps.map(([a, b]) => `<rect class="ac-chart__gap" x="${x(a)}" y="0" width="${x(b) - x(a)}" height="${H}"/>`).join("")}
      ${segs.map((s) => `<polyline class="${cls}" points="${s.join(" ")}"/>`).join("")}`;
  }

  function frame(W, max, ticks, unit) {
    const y = (v) => H - (v / max) * H;
    const band = `<rect class="ac-chart__hours" x="${L + (8 / 24) * (W - L)}" y="0" width="${(10 / 24) * (W - L)}" height="${H}"/>`;
    const grid = ticks.map((v) => `<line class="ac-chart__grid" x1="${L}" x2="${W}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/>
      <text class="ac-chart__axis" x="${L - 6}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${esc(num(v, v % 1 ? 1 : 0))}</text>`).join("");
    const hours = (W - L) < 360 ? [0, 8, 18, 24] : [0, 6, 8, 12, 18, 24];
    const time = hours.map((h) => `<text class="ac-chart__axis" x="${L + (h / 24) * (W - L)}" y="${H + 15}" text-anchor="${h === 0 ? "start" : h === 24 ? "end" : "middle"}">${String(h).padStart(2, "0")}:00</text>`).join("");
    const label = `<text class="ac-chart__axis" x="0" y="-6">${esc(unit)}</text>`;
    return { band, grid, time, label };
  }

  function charts(u, items) {
    const box = $("[data-ac-detail]");
    const W = Math.max(300, Math.min(760, Math.round((box && box.clientWidth) || 600) - 2));
    const view = `viewBox="0 -16 ${W} ${H + 36}" width="${W}" height="${H + 36}"`;
    const kws = items.filter((p) => p.kw != null);
    const peak = kws.reduce((a, p) => (p.kw > a.kw ? p : a), { kw: 0, t: "" });
    const kwMax = niceMax(Math.max(0.5, peak.kw * 1.05));
    const kf = frame(W, kwMax, [0, kwMax / 2, kwMax], "kW");
    const kwText = kws.length ? `Peak ${num(peak.kw, 2)} kW at ${peak.t}. Readings missing for ${items.length - kws.length} of ${items.length} five-minute steps.` : "No readings for this day.";
    let out = `<figure class="ac-chart"><figcaption>Power drawn through the day (kW). Shaded: agreed hours. Hatched: no readings.</figcaption>
      <svg ${view} role="img" aria-label="Power drawn by ${esc(u.unit)} through the example day. ${esc(kwText)}">${kf.band}${kf.grid}${chart(items, "kw", kwMax, "ac-chart__kw", W)}${kf.time}${kf.label}</svg>
      <p class="ac-chart__summary" data-ac-summary="kw">${esc(kwText)}</p></figure>`;
    if (u.has_temp) {
      const tMax = 32, tf = frame(W, tMax, [0, 16, 32], "°C");
      const run = items.filter((p) => p.running && p.return_c != null && p.supply_c != null);
      const splits = run.map((p) => p.return_c - p.supply_c);
      const tText = splits.length
        ? `While running, return minus supply air averaged ${num(splits.reduce((a, b) => a + b, 0) / splits.length, 1)} °C (lowest ${num(Math.min(...splits), 1)} °C, highest ${num(Math.max(...splits), 1)} °C).`
        : "The unit did not run with both air readings today.";
      out += `<figure class="ac-chart"><figcaption>Return air <span class="ac-key ac-key--ret"></span> and supply air <span class="ac-key ac-key--sup"></span> (°C).</figcaption>
        <svg ${view} role="img" aria-label="Return and supply air temperature of ${esc(u.unit)}. ${esc(tText)}">${tf.band}${tf.grid}${chart(items, "return_c", tMax, "ac-chart__ret", W)}${chart(items, "supply_c", tMax, "ac-chart__sup", W)}${tf.time}${tf.label}</svg>
        <p class="ac-chart__summary" data-ac-summary="temp">${esc(tText)}</p></figure>`;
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

  async function detail(moveFocus = false) {
    const request = ++detailRequest;
    const box = $("[data-ac-detail]"), u = st.floor.units.find((x) => x.unit === st.unit);
    if (!u) { box.innerHTML = '<p class="muted">Choose a unit to see its day, its alerts and the inspection record.</p>'; return; }
    if (!st.series[u.unit]) {
      box.innerHTML = `<p class="muted">Loading readings for ${esc(u.unit)}…</p>`;
      try {
        const { items } = await api(`${API}/units/${encodeURIComponent(u.unit)}/readings`);
        st.series[u.unit] = items;
      } catch {
        if (request === detailRequest) {
          box.innerHTML = `<p class="alert alert--error" role="alert">Could not load readings for ${esc(u.unit)}. Select the unit again to retry.</p>`;
        }
        return;
      }
    }
    if (request !== detailRequest) return;
    const gap = u.insufficient;
    const caseFile = st.floor.cases.find((item) => item.unit === u.unit);
    box.innerHTML = `<header class="ac-detail__head"><div><h2 class="h3-size">${esc(u.unit)} · ${esc(u.zone)}</h2>
        <p class="small muted">${u.capacity_kw} kW cassette unit · ${u.has_temp ? "air temperature sensor fitted" : "no air temperature sensor"}</p></div>
        <span class="ac-state ac-state--${esc(u.state_now.toLowerCase().replace(/\s+/g, "-"))}">${esc(u.state_now)} at ${esc(st.floor.now)}</span></header>
      ${caseFile ? `<section class="ac-assessment"><span class="eng-case__id">ENGINEER REVIEW · ${esc(caseFile.id)}</span>
        <h3 class="h4-size">${esc(caseFile.why)}</h3>
        <p><strong>Next check:</strong> ${esc(caseFile.next_check)}</p>
        <p class="small muted">Example review order: ${esc(caseFile.review)}. A possible cause is not a confirmed fault.</p></section>` : ""}
      <dl class="ac-facts"><div><dt>Ran today</dt><dd>${num(u.run_hours, 1)} h</dd></div><div><dt>Electricity</dt><dd>${num(u.kwh, 1)} kWh${u.kwh_is_partial ? "*" : ""}</dd></div>
        <div><dt>Estimated cost</dt><dd>${rp(u.cost)}</dd></div><div><dt>Readings received</dt><dd>${u.coverage_pct}%</dd></div></dl>
      ${u.kwh_is_partial ? '<p class="small muted">* Counted from the readings received; the hours without readings are not included.</p>' : ""}
      ${charts(u, st.series[u.unit])}
      ${gap.length ? `<div class="ac-insufficient"><h3 class="h4-size">Insufficient data</h3><ul>${gap.map((x) => `<li><strong>${esc(x.rule_id)}:</strong> ${esc(x.reading)} <span class="small muted">${esc(x.rule)}</span></li>`).join("")}</ul></div>` : ""}
      <h3 class="h4-size">${u.alerts.length ? `Alerts (${u.alerts.length})` : "No alert today"}</h3>
      ${u.alerts.length ? u.alerts.map((a) => alertCard(u, a)).join("") : '<p class="small muted">None of the rules found an unusual pattern for this unit on this day.</p>'}`;
    if (moveFocus) {
      box.focus({ preventScroll: true });
      if (matchMedia("(max-width: 900px)").matches) box.scrollIntoView({ block: "start" });
    }
  }

  async function load(tariff) {
    try {
      st.floor = await api(`${API}/floor?tariff=${encodeURIComponent(tariff)}`);
      tiles(st.floor); cases(); list(); await detail();
    } catch (err) {
      $("[data-ac-tiles]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`;
    }
  }

  root.addEventListener("click", (e) => {
    const b = e.target.closest("[data-ac-unit], [data-ac-case]");
    if (b) {
      st.unit = b.dataset.acUnit || b.dataset.acCase;
      history.replaceState(null, "", "#" + st.unit);
      list();
      cases();
      detail(true);
      return;
    }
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
        saveRecords([...records(), rec]); cases(); await detail();
        if (SQB.toast) SQB.toast({ title: "Inspection saved", body: `${rec.unit} · ${rec.outcome}` });
      } catch (ex) { err.textContent = ex.errors?.length ? ex.errors.map((x) => x.message).join(" ") : ex.message; }
    }
  });
  addEventListener("hashchange", () => { const v = location.hash.slice(1); if (st.floor?.units.some((u) => u.unit === v)) { st.unit = v; list(); cases(); detail(); } });
  load(Number($("[data-ac-tariff]").value) || 1450);
})();
