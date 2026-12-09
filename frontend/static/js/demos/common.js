/* Shared demo helpers: ARIA tabs, tables with paging, charts, session state. */
(() => {
  "use strict";
  const { $, $$, esc } = window.SQB;
  const D = (window.SQBDemo = {});
  D.COLORS = { petrol: "#145E63", ink: "#14212B", slate: "#94A3B8", warn: "#B45309", bad: "#B91C1C", ok: "#15803D", grid: "#E5E9EB" };

  D.tabs = (onChange) => {
    const tabs = $$('[role="tab"]');
    const select = (t, focus) => {
      tabs.forEach((x) => { const on = x === t; x.setAttribute("aria-selected", String(on)); x.tabIndex = on ? 0 : -1; $("#" + x.getAttribute("aria-controls")).hidden = !on; });
      if (focus) t.focus(); onChange && onChange(t.id.replace("t-", ""));
      history.replaceState(null, "", "#" + t.id.replace("t-", ""));
    };
    tabs.forEach((t, i) => {
      t.addEventListener("click", () => select(t));
      t.addEventListener("keydown", (e) => {
        const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
        if (k) { e.preventDefault(); select(tabs[(i + k + tabs.length) % tabs.length], true); }
        if (e.key === "Home") { e.preventDefault(); select(tabs[0], true); }
        if (e.key === "End") { e.preventDefault(); select(tabs[tabs.length - 1], true); }
      });
    });
    const initial = tabs.find((t) => "#" + t.id.replace("t-", "") === location.hash);
    if (initial) select(initial);
  };

  /* columns: [{key, label, num?, render?(row) -> html}] */
  D.table = (cols, rows, opts = {}) => {
    if (!rows.length) return `<div class="empty">${esc(opts.empty || "No records match these filters.")}</div>`;
    const head = cols.map((c) => `<th scope="col" class="${c.num ? "n" : ""}">${esc(c.label)}</th>`).join("");
    const body = rows.map((r) => `<tr>${cols.map((c) => `<td class="${c.num ? "n" : ""}">${c.render ? c.render(r) : esc(r[c.key] ?? "–")}</td>`).join("")}</tr>`).join("");
    return `<div class="table-wrap"><table class="data">${opts.caption ? `<caption class="sr-only">${esc(opts.caption)}</caption>` : ""}<thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  };

  D.pager = (total, page, size, onPage) => {
    const pages = Math.max(1, Math.ceil(total / size));
    const wrap = document.createElement("div"); wrap.className = "pager";
    wrap.innerHTML = `<span>${total.toLocaleString("en-US")} records · page ${page} of ${pages}</span><span class="btn-row">
      <button class="btn btn--secondary btn--small" type="button" ${page <= 1 ? "disabled" : ""} data-p="${page - 1}">Previous</button>
      <button class="btn btn--secondary btn--small" type="button" ${page >= pages ? "disabled" : ""} data-p="${page + 1}">Next</button></span>`;
    $$("[data-p]", wrap).forEach((b) => b.addEventListener("click", () => onPage(Number(b.dataset.p))));
    return wrap;
  };

  D.bars = (el, items, fmt = (v) => v.toLocaleString("en-US")) => {
    const max = Math.max(1, ...items.map((i) => i.count));
    el.innerHTML = items.map((i) => `<li><span>${esc(i.label)}</span><span class="track" aria-hidden="true"><span class="fill" data-w="${(i.count / max) * 100}"></span></span><span class="n">${fmt(i.count)}</span></li>`).join("");
    $$(".fill", el).forEach((f) => (f.style.width = f.dataset.w + "%")); // CSSOM: allowed under CSP
  };

  D.chart = (id, config) => {
    const el = document.getElementById(id); if (!el || !window.Chart) return null;
    const prev = window.Chart.getChart(el); if (prev) prev.destroy();
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.Chart.defaults.font.family = '"Public Sans", system-ui, sans-serif';
    window.Chart.defaults.color = "#4A5868";
    config.options = Object.assign({ responsive: true, maintainAspectRatio: false, animation: reduce ? false : { duration: 300 },
      plugins: { legend: { position: "bottom", labels: { boxWidth: 10, boxHeight: 10 } }, tooltip: { mode: "index", intersect: false } } }, config.options || {});
    return new window.Chart(el, config);
  };

  D.session = (key) => {
    const read = () => { try { return JSON.parse(sessionStorage.getItem(key) || "{}"); } catch { return {}; } };
    return {
      get: read,
      set: (k, v) => { const s = read(); s[k] = v; try { sessionStorage.setItem(key, JSON.stringify(s)); } catch { /* storage blocked */ } },
      clear: () => { try { sessionStorage.removeItem(key); } catch { /* ignore */ } },
    };
  };

  D.chip = (text) => {
    const t = String(text || "");
    const cls = /paid|matched$|accepted|complete|verified|active/i.test(t) ? "ok" : /exception|partial|short|missing|rework|overdue|separated/i.test(t) ? "bad"
      : /ready|awaiting|pending|unidentified|withholding/i.test(t) ? "warn" : /invoiced|draft/i.test(t) ? "info" : "";
    return `<span class="chip ${cls ? "chip--" + cls : ""}">${esc(t || "–")}</span>`;
  };
})();
