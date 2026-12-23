/* Micro-interactions from the owner's reference set: toast stack + undo countdown, liquid tabs,
   exclusive accordion, command palette (Ctrl/⌘+K), tilt cards, slide to confirm, bell ring. */
(() => {
  "use strict";
  const { $, $$, esc, api } = window.SQB;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- toast stack with undo countdown ring */
  let stack;
  SQB.toast = ({ title, body = "", undo = null, seconds = 6 }) => {
    if (!stack) { stack = document.createElement("div"); stack.className = "toasts"; stack.setAttribute("role", "status"); stack.setAttribute("aria-live", "polite"); document.body.append(stack); }
    const t = document.createElement("div"); t.className = "toast";
    t.innerHTML = `<strong>${esc(title)}</strong>${body ? `<p>${esc(body)}</p>` : ""}` + (undo ? `<button class="undo" type="button"><svg class="ring" viewBox="0 0 22 22" aria-hidden="true"><circle class="bg" cx="11" cy="11" r="9"/><circle class="fg" cx="11" cy="11" r="9"/></svg>Undo <span class="sr-only">(${seconds} seconds)</span></button>` : "");
    stack.append(t);
    const close = () => { if (!t.isConnected) return; t.classList.add("leaving"); setTimeout(() => t.remove(), 250); };
    if (undo) {
      const fg = $(".fg", t);
      requestAnimationFrame(() => { fg.style.transitionDuration = seconds + "s"; fg.style.strokeDashoffset = "56.5"; });
      $(".undo", t).addEventListener("click", () => { undo(); close(); });
    }
    setTimeout(close, seconds * 1000);
    return close;
  };
  /* drops every toast at once, e.g. when a confirmation card takes over the screen */
  SQB.clearToasts = () => { if (stack) stack.replaceChildren(); };

  /* ---------- liquid tabs: a blob slides to the active item */
  SQB.liquid = (group) => {
    let blob = $(".liquid__blob", group);
    if (!blob) { blob = document.createElement("span"); blob.className = "liquid__blob"; blob.setAttribute("aria-hidden", "true"); group.prepend(blob); }
    const place = () => {
      const on = $('[aria-pressed="true"], [aria-selected="true"], [aria-current="true"]', group);
      if (!on) { blob.style.width = "0"; return; }
      blob.style.left = on.offsetLeft + "px"; blob.style.width = on.offsetWidth + "px"; blob.style.top = on.offsetTop + "px"; blob.style.height = on.offsetHeight + "px";
    };
    place(); new ResizeObserver(place).observe(group);
    group.addEventListener("click", (e) => requestAnimationFrame(() => {
      place();
      const hit = e.target.closest && e.target.closest("button, a");
      if (hit && group.scrollWidth > group.clientWidth) group.scrollTo({ left: hit.offsetLeft - (group.clientWidth - hit.offsetWidth) / 2, behavior: "smooth" });
    }));
    group._place = place;
  };
  $$(".liquid").forEach(SQB.liquid);

  /* ---------- data tables become labelled cards on phones (CSS reads data-label) */
  const labelTables = () => {
    $$("table.data:not(.abc)").forEach((t) => {
      const heads = $$("thead th", t).map((th) => th.textContent.trim());
      if (!heads.length) return;
      $$("tbody tr:not([data-l])", t).forEach((tr) => {
        tr.setAttribute("data-l", "");
        let i = 0;
        Array.from(tr.children).forEach((td) => { if (heads[i]) td.setAttribute("data-label", heads[i]); i += td.colSpan || 1; });
      });
      t.setAttribute("data-cards", "");
    });
  };
  labelTables();
  let tableTick = 0;
  new MutationObserver(() => { if (!tableTick) tableTick = requestAnimationFrame(() => { tableTick = 0; labelTables(); }); })
    .observe(document.body, { childList: true, subtree: true });

  /* ---------- accordion: one opens, the others close */
  $$(".accordion").forEach((acc) => acc.addEventListener("toggle", (e) => {
    if (e.target.open) $$("details", acc).forEach((d) => { if (d !== e.target) d.open = false; });
  }, true));

  /* ---------- tilt cards (pointer only) */
  if (!reduce && matchMedia("(hover: hover)").matches) $$("[data-tilt]").forEach((el) => {
    el.addEventListener("pointermove", (e) => {
      const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
      el.style.transform = `perspective(900px) rotateY(${x * 6}deg) rotateX(${-y * 6}deg)`;
    });
    el.addEventListener("pointerleave", () => (el.style.transform = ""));
  });

  /* ---------- slide to confirm (button fallback: Enter/Space on the thumb confirms) */
  SQB.slideConfirm = (host, label, onConfirm) => {
    host.className = "slide-confirm"; host.innerHTML = `<span class="label">${esc(label)}</span><button class="thumb" type="button" aria-label="${esc(label)}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg></button>`;
    const thumb = $(".thumb", host); let startX = 0, dx = 0, max = 0;
    const done = () => { host.classList.add("done"); thumb.style.left = max + 4 + "px"; $(".label", host).textContent = "Confirmed"; thumb.disabled = true; onConfirm(); };
    thumb.addEventListener("pointerdown", (e) => { max = host.clientWidth - thumb.offsetWidth - 8; startX = e.clientX; host.classList.add("dragging"); thumb.setPointerCapture(e.pointerId); });
    thumb.addEventListener("pointermove", (e) => { if (!host.classList.contains("dragging")) return; dx = Math.max(0, Math.min(max, e.clientX - startX)); thumb.style.left = 4 + dx + "px"; });
    thumb.addEventListener("pointerup", () => { host.classList.remove("dragging"); if (dx >= max * 0.85) done(); else { thumb.style.left = "4px"; } dx = 0; });
    thumb.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); max = host.clientWidth - thumb.offsetWidth - 8; done(); } });
  };

  /* ---------- bell ring */
  SQB.bell = (btn, n) => {
    const badge = $(".badge-n", btn), prev = Number(btn.dataset.n || 0); btn.dataset.n = n;
    badge.textContent = n > 99 ? "99+" : n; badge.hidden = !n;
    btn.setAttribute("aria-label", `${n} items need review`);
    if (n !== prev && !reduce) { btn.classList.remove("ring"); void btn.offsetWidth; btn.classList.add("ring"); }
  };

  /* ---------- command palette */
  let index = null, dlg = null, sel = 0, shown = [];
  const open = async () => {
    if (!dlg) {
      dlg = document.createElement("dialog"); dlg.className = "cmdk"; dlg.setAttribute("aria-label", "Search the site");
      dlg.innerHTML = `<div class="cmdk__input"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
        <input type="search" placeholder="Search pages, suites, demos…" aria-label="Search" aria-controls="cmdk-list" aria-autocomplete="list" enterkeyhint="go">
        <button class="cmdk__close" type="button" aria-label="Close search">Cancel</button></div>
        <ul id="cmdk-list" role="listbox"></ul><div class="cmdk__foot" aria-hidden="true"><span><span class="kbd">↑↓</span> move</span><span><span class="kbd">Enter</span> open</span><span><span class="kbd">Esc</span> close</span></div>`;
      document.body.append(dlg);
      $(".cmdk__close", dlg).addEventListener("click", () => dlg.close());
      const input = $("input", dlg), list = $("ul", dlg);
      const render = () => {
        const q = input.value.trim().toLowerCase();
        shown = (index || []).filter((i) => !q || (i.t + " " + i.k).toLowerCase().includes(q)).slice(0, 40); sel = 0;
        list.innerHTML = shown.length ? shown.map((i, n) => `<li role="option" id="cmdk-${n}" aria-selected="${n === 0}"><a href="${esc(i.u)}"><span>${esc(i.t)}</span><span>${esc(i.k)}</span></a></li>`).join("") : '<li class="empty">No matches</li>';
        input.setAttribute("aria-activedescendant", shown.length ? "cmdk-0" : "");
      };
      input.addEventListener("input", render);
      input.addEventListener("keydown", (e) => {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault(); sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + shown.length) % Math.max(shown.length, 1);
          $$("li[role=option]", list).forEach((li, n) => li.setAttribute("aria-selected", String(n === sel)));
          $(`#cmdk-${sel}`, list)?.scrollIntoView({ block: "nearest" }); input.setAttribute("aria-activedescendant", `cmdk-${sel}`);
        }
        if (e.key === "Enter" && shown[sel]) location.href = shown[sel].u;
      });
      dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
      dlg._render = render;
    }
    if (!index) { try { index = (await api("/api/v1/search-index")).items; } catch { index = []; } }
    dlg.showModal(); $("input", dlg).value = ""; dlg._render(); $("input", dlg).focus();
  };
  document.addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); open(); } });
  $$("[data-cmdk]").forEach((b) => b.addEventListener("click", open));
})();
/* home showcase switcher */
(() => {
  const g = document.querySelector("[data-showcase]"); if (!g) return;
  const img = document.querySelector("[data-showcase-img]"), link = document.querySelector("[data-showcase-link]");
  g.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
    g.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    img.src = b.dataset.shot; link.href = b.dataset.href;
  }));
})();
/* scroll reveal, header state, page visuals, gallery lightbox */
(() => {
  "use strict";
  const { $, $$ } = window.SQB;
  document.documentElement.classList.replace("no-js", "js");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const header = $(".site-header");
  if (header) { const onScroll = () => header.classList.toggle("scrolled", scrollY > 24); addEventListener("scroll", onScroll, { passive: true }); onScroll(); }
  $$(".page-visual").forEach((v) => requestAnimationFrame(() => v.classList.add("is-in")));
  if (reduce || !("IntersectionObserver" in window) || document.body.classList.contains("app-body")) return;
  const SEL = [".section-head", ".rows > li", ".line", ".pipeline > li", ".process > li", ".project-card", ".accordion details", ".showcase",
    ".cta-panel", ".modules section", ".def", ".panel", ".index-list > div", ".suite-table tbody tr", ".grid-2 > *", ".gallery figure",
    ".channels > div", ".split > div > h2", ".prose > *", ".lines + .index-list", ".showcase-meta"].join(",");
  const io = new IntersectionObserver((entries) => entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("is-in"); io.unobserve(e.target); } }), { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
  const fold = innerHeight;
  $$(SEL).forEach((el) => {
    if (el.getBoundingClientRect().top < fold * 0.9) return; // already on screen: never hide it
    const sibs = el.parentElement ? [...el.parentElement.children] : [];
    el.style.transitionDelay = Math.min(sibs.indexOf(el), 6) * 70 + "ms";
    el.classList.add("reveal"); io.observe(el);
  });
})();
(() => {
  const { $, $$ } = window.SQB;
  const shots = $$("[data-zoom]"); if (!shots.length) return;
  const dlg = document.createElement("dialog"); dlg.className = "lightbox"; dlg.setAttribute("aria-label", "Screenshot");
  dlg.innerHTML = '<button class="icon-round" type="button" aria-label="Close">✕</button><img alt=""><p></p>';
  document.body.append(dlg);
  $("button", dlg).addEventListener("click", () => dlg.close());
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  shots.forEach((b) => b.addEventListener("click", () => { $("img", dlg).src = b.dataset.zoom; $("img", dlg).alt = b.dataset.caption; $("p", dlg).textContent = b.dataset.caption; dlg.showModal(); }));
})();
