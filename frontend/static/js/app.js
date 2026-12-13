/* App shell: sidebar groups, view routing by hash, breadcrumb, mobile drawer. window.SQBApp */
(() => {
  "use strict";
  const { $, $$ } = window.SQB;
  const frame = $("[data-app]"); if (!frame) return;
  const listeners = [];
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
    frame.classList.remove("nav-open"); $("[data-app-toggle]").setAttribute("aria-expanded", "false");
    if (focus) $("#app-content").focus({ preventScroll: true });
    window.scrollTo({ top: 0 });
    listeners.forEach((f) => f(btn.dataset.view));
  };
  items.forEach((b) => b.addEventListener("click", () => show(b.dataset.view, true)));
  $$("[data-reset-proxy]").forEach((b) => b.addEventListener("click", () => $("[data-reset]")?.click()));
  $$(".nav-group > button", frame).forEach((g) => g.addEventListener("click", () => {
    const grp = g.parentElement, open = grp.dataset.open !== "false"; grp.dataset.open = String(!open); g.setAttribute("aria-expanded", String(!open));
  }));
  $("[data-app-toggle]").addEventListener("click", (e) => { const o = !frame.classList.contains("nav-open"); frame.classList.toggle("nav-open", o); e.currentTarget.setAttribute("aria-expanded", String(o)); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") frame.classList.remove("nav-open"); });
  addEventListener("hashchange", () => { const v = location.hash.slice(1); if (items.some((b) => b.dataset.view === v)) show(v, false); });
  window.SQBApp = { onView: (f) => listeners.push(f), show, start: () => show(location.hash.slice(1) || items[0].dataset.view, false) };
})();
