/* Shared helpers (window.SQB) + site navigation. No external dependencies. */
(() => {
  "use strict";
  const SQB = (window.SQB = {});
  SQB.$ = (sel, root = document) => root.querySelector(sel);
  SQB.$$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  SQB.esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  SQB.money = (v, digits = 0) => v == null ? "–" : "USD " + Number(v).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  SQB.num = (v, digits = 0) => v == null ? "–" : Number(v).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  SQB.date = (iso) => { if (!iso) return "–"; const d = new Date(iso + (iso.length === 10 ? "T00:00:00" : "")); return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }); };

  SQB.api = async (url, opts = {}) => {
    const headers = { Accept: "application/json", ...(opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...(opts.headers || {}) };
    let res;
    try { res = await fetch(url, { credentials: "same-origin", ...opts, headers }); }
    catch (e) { const err = new Error("Network error. Check your connection and try again."); err.status = 0; throw err; }
    const ct = res.headers.get("content-type") || "";
    const data = ct.includes("application/json") ? await res.json() : await res.text();
    if (!res.ok) {
      const err = new Error((data && data.detail) || `Request failed (${res.status})`);
      err.status = res.status; err.errors = data && data.errors; throw err;
    }
    return data;
  };

  SQB.download = (filename, content, type = "text/plain") => {
    const blob = content instanceof Blob ? content : new Blob([content], { type });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = filename; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  };

  SQB.errorBox = (err) => {
    const items = (err.errors || []).map((e) => `<li>${SQB.esc(e.field ? e.field.split(".").pop().replace(/_/g, " ") + ": " : "")}${SQB.esc(e.message)}</li>`).join("");
    return `<div class="alert alert--error" role="alert"><strong>${SQB.esc(err.message)}</strong>${items ? `<ul>${items}</ul>` : ""}</div>`;
  };

  /* ---------- navigation: mega menus + mobile menu */
  const header = SQB.$(".site-header");
  if (header) {
    const triggers = SQB.$$("[data-menu]", header);
    const close = (except) => triggers.forEach((t) => { if (t !== except) { t.setAttribute("aria-expanded", "false"); SQB.$("#" + t.getAttribute("aria-controls")).hidden = true; } });
    triggers.forEach((t) => t.addEventListener("click", () => {
      const open = t.getAttribute("aria-expanded") === "true";
      close(t); t.setAttribute("aria-expanded", String(!open)); SQB.$("#" + t.getAttribute("aria-controls")).hidden = open;
    }));
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") { const open = triggers.find((t) => t.getAttribute("aria-expanded") === "true"); close(); if (open) open.focus({ preventScroll: true }); } });
    document.addEventListener("click", (e) => { if (!header.contains(e.target)) close(); });
    header.addEventListener("focusout", (e) => { if (e.relatedTarget && !header.contains(e.relatedTarget)) close(); });
    const mt = SQB.$("[data-mobile-toggle]", header), mn = SQB.$("#mobile-nav");
    if (mt && mn) {
      // The phone menu is a fixed panel under the header with a backdrop. Every way of leaving it (toggle, backdrop,
      // a link, Escape, browser Back, a page restored from the back-forward cache, a wider screen) runs the same close,
      // so the page can never stay locked behind a closed menu.
      const root = document.documentElement, desktop = matchMedia("(min-width: 1081px)");
      const scrim = document.createElement("div");
      scrim.className = "menu-scrim"; scrim.hidden = true; scrim.setAttribute("data-menu-scrim", "");
      header.after(scrim);
      const outside = () => SQB.$$("body > :not(.site-header):not(.menu-scrim):not(script)");
      const place = () => { const r = SQB.$("[data-nav]", header).getBoundingClientRect(); root.style.setProperty("--menu-top", Math.round(r.bottom + 8) + "px"); };
      const isOpen = () => mt.getAttribute("aria-expanded") === "true";
      const setMobile = (open, focusToggle) => {
        open = Boolean(open) && !desktop.matches;
        if (open) place();
        mt.setAttribute("aria-expanded", String(open)); mn.hidden = !open; scrim.hidden = !open;
        SQB.$("[data-label]", mt).textContent = open ? "Close menu" : "Menu";
        root.classList.toggle("menu-open", open);
        outside().forEach((el) => { el.inert = open; });
        if (!open) SQB.$$("details[open]", mn).forEach((d) => { d.open = false; });
        if (!open && focusToggle) mt.focus({ preventScroll: true });  // a plain focus() on a sticky header scrolls the page
      };
      SQB.closeMobileMenu = () => setMobile(false);
      mt.addEventListener("click", () => setMobile(!isOpen()));
      scrim.addEventListener("click", () => setMobile(false, true));
      // a tap on a link closes first, so a Back from the next page never finds the menu open
      mn.addEventListener("click", (e) => { if (e.target.closest("a[href]")) setMobile(false); });
      document.addEventListener("keydown", (e) => { if (e.key === "Escape" && isOpen()) setMobile(false, true); });
      desktop.addEventListener("change", (e) => { if (e.matches) setMobile(false); });
      addEventListener("pageshow", () => setMobile(false));
      addEventListener("pagehide", () => setMobile(false));
      addEventListener("popstate", () => setMobile(false));
      addEventListener("resize", () => { if (isOpen()) place(); }, { passive: true });
      setMobile(false);
      // one open group at a time keeps the menu short on a phone
      SQB.$$("details", mn).forEach((d) => d.addEventListener("toggle", () => { if (d.open) SQB.$$("details", mn).forEach((x) => { if (x !== d) x.open = false; }); }));
    }
  }

  /* ---------- light / dark theme (initial value is set by theme-init.js before paint) */
  const root = document.documentElement, toggles = SQB.$$("[data-theme-toggle]");
  if (toggles.length && root.hasAttribute("data-theme")) {
    const KEY = "sqb-theme", meta = SQB.$('meta[name="theme-color"]');
    const saved = () => { try { return localStorage.getItem(KEY); } catch (e) { return null; } };
    const paint = (theme) => {
      root.setAttribute("data-theme", theme);
      if (meta) meta.setAttribute("content", theme === "dark" ? "#0B1310" : "#F4F3EE");
      const label = theme === "dark" ? "Switch to light mode" : "Switch to dark mode";
      toggles.forEach((b) => { b.setAttribute("aria-label", label); b.setAttribute("title", label); b.setAttribute("aria-pressed", String(theme === "dark")); });
    };
    paint(root.getAttribute("data-theme"));
    toggles.forEach((b) => b.addEventListener("click", () => {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
        root.classList.add("theme-anim"); clearTimeout(paint.t); paint.t = setTimeout(() => root.classList.remove("theme-anim"), 400);
      }
      paint(next);
      try { localStorage.setItem(KEY, next); } catch (e) { /* private mode: the choice lasts for this page only */ }
    }));
    // follow the device setting until the visitor picks a theme themselves
    const mq = matchMedia("(prefers-color-scheme: dark)");
    mq.addEventListener("change", (e) => { if (!saved()) paint(e.matches ? "dark" : "light"); });
  }

  /* ---------- solutions catalog filter */
  const filter = SQB.$("[data-catalog-filter]");
  if (filter) {
    const rows = SQB.$$("[data-suite]"), q = SQB.$("#suite-q"), count = SQB.$("[data-count]"), empty = SQB.$("[data-empty]");
    let group = "", status = "";
    const apply = () => {
      const term = q.value.trim().toLowerCase(); let n = 0;
      rows.forEach((r) => { const ok = (!group || r.dataset.group === group) && (!status || r.dataset.status === status) && (!term || r.dataset.text.includes(term)); r.hidden = !ok; if (ok) n++; });
      count.textContent = `${n} of ${rows.length} suites shown`; empty.hidden = n > 0;
    };
    const seg = (attr, set) => SQB.$$(`[data-${attr}]`, filter).forEach((b) => b.addEventListener("click", () => {
      SQB.$$(`[data-${attr}]`, filter).forEach((x) => x.setAttribute("aria-pressed", String(x === b))); set(b.dataset[attr]); apply();
    }));
    seg("group", (v) => (group = v)); seg("status", (v) => (status = v));
    q.addEventListener("input", apply); apply();
  }
})();
