/* Shared demo helpers: tables with paging, status chips, session state. Charts live in ../charts.js (D3). */
(() => {
  "use strict";
  const { $, $$, esc } = window.SQB;
  const D = (window.SQBDemo = {});
  D.COLORS = { petrol: "#145E63", ink: "#14212B", slate: "#94A3B8", warn: "#B45309", bad: "#B91C1C", ok: "#15803D", grid: "#E5E9EB" };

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
    const cls = /breached|missed|expired|investigate|^lost$|declining|incomplete|blocked|over budget|over plan|not linked|absent|unmapped|inactive|no receipt|above receipt|above tolerance|suspended|responded late/i.test(t) ? "bad"
      : /paid|matched$|accepted|\bcomplete|verified|active|approved|delivered|hired|checked in|settled|exceeds|registered|met$|on track|on time|within budget|within tolerance|growing|above target|^ok$|^done$|^linked$|^moving$|^received$|variance approved|responded on time|^resolved$|^current$/i.test(t) ? "ok"
      : /exception|partial|short|missing|rework|overdue|separated|rejected|cancel|no show|below|^E\d|full/i.test(t) ? "bad"
      : /ready|awaiting|pending|unidentified|withholding|submitted|in progress|review|open|interview|shipped|processing|scheduled|waitlist|at risk|watch|order|excess|adjust|within 10%|needs|returned|waiting|held|within 30|unassigned|not received|partly received|not invoiced|past due|due soon|invited/i.test(t) ? "warn" : /invoiced|draft|new|assigned/i.test(t) ? "info" : "";
    return `<span class="chip ${cls ? "chip--" + cls : ""}">${esc(t || "–")}</span>`;
  };
})();
