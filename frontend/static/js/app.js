/* App shell: sidebar groups, view routing by hash, breadcrumb, mobile drawer. window.SQBApp */
(() => {
  "use strict";
  const { $, $$ } = window.SQB;
  const frame = $("[data-app]"); if (!frame) return;
  const listeners = [];
  // Phone drawer: the sidebar slides over the page with a backdrop. While it is open the page behind cannot scroll or be
  // tapped (inert); the sidebar's own list scrolls. Every way out runs setNav(false), so nothing stays locked.
  const toggle = $("[data-app-toggle]"), sidebar = $(".sidebar", frame), main = $(".app-main", frame), narrow = matchMedia("(max-width: 960px)");
  const scrim = document.createElement("div");
  scrim.className = "app-scrim"; scrim.hidden = true; scrim.setAttribute("data-app-scrim", ""); frame.append(scrim);
  const setNav = (open, focusToggle) => {
    open = Boolean(open) && Boolean(sidebar) && narrow.matches;
    frame.classList.toggle("nav-open", open); scrim.hidden = !open;
    document.documentElement.classList.toggle("app-nav-open", open);
    if (toggle) { toggle.setAttribute("aria-expanded", String(open)); toggle.setAttribute("aria-label", open ? "Close navigation" : "Open navigation"); }
    if (main) main.inert = open;
    if (sidebar && narrow.matches) sidebar.inert = !open; else if (sidebar) sidebar.inert = false;
    if (open) $("[aria-current=\"page\"]", sidebar)?.scrollIntoView({ block: "nearest" });
    if (!open && focusToggle) toggle?.focus();
  };
  const items = $$("[data-view]", frame);
  const show = (name, focus) => {
    const btn = items.find((b) => b.dataset.view === name) || items[0];
    items.forEach((b) => (b === btn ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")));
    $$(".view").forEach((v) => (v.hidden = v.id !== "v-" + btn.dataset.view));
    const cg = $("[data-crumb-group]"), cp = $("[data-crumb-page]");
    if (cg) cg.textContent = btn.closest(".nav-group")?.querySelector("button span")?.textContent || "";
    if (cp) cp.textContent = btn.dataset.title || btn.textContent.trim();
    document.title = `${btn.dataset.title || btn.textContent.trim()} · ${document.title.split(" · ").slice(-2).join(" · ")}`;
    history.replaceState(null, "", "#" + btn.dataset.view);
    setNav(false);
    if (focus) $("#app-content").focus({ preventScroll: true });
    window.scrollTo({ top: 0 });
    listeners.forEach((f) => f(btn.dataset.view));
  };
  items.forEach((b) => b.addEventListener("click", () => show(b.dataset.view, true)));
  $$("[data-reset-proxy]").forEach((b) => b.addEventListener("click", () => $("[data-reset]")?.click()));
  $$(".nav-group > button", frame).forEach((g) => g.addEventListener("click", () => {
    const grp = g.parentElement, open = grp.dataset.open !== "false"; grp.dataset.open = String(!open); g.setAttribute("aria-expanded", String(!open));
  }));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && frame.classList.contains("nav-open")) setNav(false, true); });
  toggle?.addEventListener("click", () => setNav(!frame.classList.contains("nav-open")));
  scrim.addEventListener("click", () => setNav(false, true));
  $("[data-app-close]", frame)?.addEventListener("click", () => setNav(false, true));
  narrow.addEventListener("change", () => setNav(false));
  addEventListener("pageshow", () => setNav(false));
  addEventListener("pagehide", () => setNav(false));
  addEventListener("hashchange", () => { const v = location.hash.slice(1); if (items.some((b) => b.dataset.view === v)) show(v, false); });
  setNav(false);
  // one sample-data note per demo, at the top of the content; hiding it is remembered for this tab only
  const note = $("[data-demo-notice]", frame), again = $("[data-demo-notice-show]", frame), KEY = "sqb-note-hidden:" + location.pathname;
  const showNote = (on) => { if (!note) return; note.hidden = !on; if (again) again.hidden = on; try { on ? sessionStorage.removeItem(KEY) : sessionStorage.setItem(KEY, "1"); } catch (e) { /* storage off */ } };
  if (note) {
    let hidden = false; try { hidden = sessionStorage.getItem(KEY) === "1"; } catch (e) { /* storage off */ }
    note.hidden = hidden; if (again) again.hidden = !hidden;
    $("[data-demo-notice-hide]", note)?.addEventListener("click", () => { showNote(false); $("#app-content")?.focus({ preventScroll: true }); });
    again?.addEventListener("click", () => { showNote(true); note.scrollIntoView({ block: "nearest" }); });
  }
  window.SQBApp = { onView: (f) => listeners.push(f), show, start: () => show(location.hash.slice(1) || items[0].dataset.view, false) };
})();
