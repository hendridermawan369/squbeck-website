/* Distributor ordering portal (B2B e-commerce). Catalogue and pricing rules live on the server (/api/v1/demos/ordering/*);
   the cart and placed orders stay in sessionStorage. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, money, date } = window.SQB;
  const D = window.SQBDemo;
  if (!$("[data-app]") || !$("[data-products]")) return;
  const API = "/api/v1/demos/ordering", store = D.session("sqb-ordering");
  const st = { category: "", q: "", sort: "name", page: 1, products: {}, dists: [] };
  const cart = () => store.get().cart || {};
  const setCart = (c) => { store.set("cart", c); badge(); };
  const dist = () => $("[data-dist]").value;
  const placed = () => (store.get().orders || []).filter((o) => o.distributor === dist());
  const glyph = { Household: '<path d="M8 3h8v4l2 3v11H6V10l2-3z"/><path d="M6 13h12"/>', "Personal Care": '<path d="M9 3h6v3H9z"/><path d="M8 6h8l1 15H7z"/>', "Packaged Goods": '<rect x="4" y="7" width="16" height="13" rx="2"/><path d="M4 11h16M9 7V4h6v3"/>', Beverages: '<path d="M8 3h8l-1 18H9z"/><path d="M8.5 9h7"/>' };
  const icon = (cat) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">${glyph[cat] || glyph["Packaged Goods"]}</svg>`;
  const slug = (s) => s.toLowerCase().replace(/[^a-z]+/g, "-");
  function badge() { const n = Object.keys(cart()).length; $('[data-count="cart"]').textContent = n || ""; }

  async function catalog() {
    const p = new URLSearchParams({ sort: st.sort, page: st.page, size: 24 }); if (st.category) p.set("category", st.category); if (st.q) p.set("q", st.q);
    const d = await api(`${API}/catalog?${p}`);
    d.items.forEach((x) => (st.products[x.sku] = x));
    const cats = $("[data-cats]");
    if (!cats.dataset.ready) {
      cats.innerHTML = ["", ...d.categories].map((c) => `<button type="button" aria-pressed="${c === "" ? "true" : "false"}" data-cat="${esc(c)}">${esc(c || "All")}</button>`).join("");
      cats.dataset.ready = "1"; SQB.liquid(cats);
      $$("[data-cat]", cats).forEach((b) => b.addEventListener("click", () => { $$("[data-cat]", cats).forEach((x) => x.setAttribute("aria-pressed", String(x === b))); st.category = b.dataset.cat; st.page = 1; catalog(); }));
    }
    const c = cart();
    $("[data-products]").innerHTML = d.items.length ? d.items.map((x) => `<article class="prod"><div class="prod__img c-${slug(x.category)}">${icon(x.category)}</div>
      <span class="meta">${esc(x.brand)} · ${esc(x.sku)}</span><h3>${esc(x.name)}</h3><span class="meta">${esc(x.pack)} · order in multiples of ${x.min_order}</span>
      <div class="row"><span class="price">${money(x.price, 2)}</span>${x.available_units ? `<span class="meta">${num(x.available_units)} in stock</span>` : D.chip("Out of stock")}</div>
      <div class="row"><span class="stepper-qty"><button type="button" data-step="-1" data-sku="${esc(x.sku)}" aria-label="Decrease ${esc(x.name)}">−</button><input type="number" inputmode="numeric" min="0" step="${x.min_order}" value="${c[x.sku] || x.min_order}" aria-label="Quantity for ${esc(x.name)}" data-qty="${esc(x.sku)}"><button type="button" data-step="1" data-sku="${esc(x.sku)}" aria-label="Increase ${esc(x.name)}">+</button></span>
      <button class="btn btn--${c[x.sku] ? "secondary" : "primary"} btn--small" type="button" data-add="${esc(x.sku)}" ${x.available_units ? "" : "disabled"}>${c[x.sku] ? "Update" : "Add"}</button></div></article>`).join("")
      : '<div class="empty">No products match these filters.</div>';
    const pg = $("[data-od-pager]"); pg.replaceChildren(D.pager(d.total, d.page, d.size, (n) => { st.page = n; catalog(); }));
    const n = Object.keys(c).length, value = Object.entries(c).reduce((s, [k, q]) => s + (st.products[k]?.price || 0) * q, 0);
    const dd = st.dists.find((x) => x.code === dist());
    $("[data-od-tiles]").innerHTML = [["Products", num(d.total), st.category || "all categories"], ["Cart lines", num(n), money(value, 2) + " before discount"],
      ["Credit limit", money(dd?.credit_limit || 0), dd ? dd.region + " region" : ""], ["Delivery lead time", (dd?.lead_days || "–") + " days", "from order confirmation"]]
      .map(([l, v, s], i) => `<div class="tile ${i === 0 ? "tile--lime" : ""}"><span class="tile__label">${l}</span><span class="tile__value">${v}</span><span class="tile__sub">${esc(s)}</span></div>`).join("");
  }

  document.addEventListener("click", (e) => {
    const s = e.target.closest("[data-step]");
    if (s) { const p = st.products[s.dataset.sku], inp = $(`[data-qty="${s.dataset.sku}"]`); inp.value = Math.max(0, Number(inp.value || 0) + Number(s.dataset.step) * p.min_order); }
    const a = e.target.closest("[data-add]");
    if (a) {
      const sku = a.dataset.add, q = Number($(`[data-qty="${sku}"]`).value || 0), c = cart();
      if (q > 0) c[sku] = q; else delete c[sku];
      setCart(c); a.textContent = q > 0 ? "Update" : "Add"; a.className = `btn btn--${q > 0 ? "secondary" : "primary"} btn--small`;
      SQB.toast({ title: q > 0 ? "Cart updated" : "Removed from cart", body: `${st.products[sku].name} · ${num(q)} units` });
    }
    const r = e.target.closest("[data-remove]");
    if (r) { const before = cart(), c = { ...before }; delete c[r.dataset.remove]; setCart(c); renderCart(); SQB.toast({ title: "Line removed", undo: () => { setCart(before); renderCart(); } }); }
  });

  async function renderCart() {
    const c = cart(), skus = Object.keys(c);
    const lines = skus.map((k) => ({ sku: k, quantity: c[k], ...(st.products[k] || { name: k, price: 0 }) }));
    $("[data-cart]").innerHTML = D.table([{ label: "Product", render: (r) => `${esc(r.name)}<br><span class="small muted">${esc(r.sku)}</span>` }, { label: "Unit price", num: true, render: (r) => money(r.price, 2) },
      { label: "Quantity", num: true, render: (r) => num(r.quantity) }, { label: "Amount", num: true, render: (r) => money(r.price * r.quantity, 2) },
      { label: "", render: (r) => `<button class="icon-btn" type="button" data-remove="${esc(r.sku)}" aria-label="Remove ${esc(r.name)}"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg></button>` }], lines, { empty: "The cart is empty. Add products from the catalogue." });
    const q = $("[data-quote]");
    if (!skus.length) { q.innerHTML = '<p class="sub">Add products, then check the order.</p>'; return; }
    try {
      const d = await api(`${API}/quote`, { method: "POST", body: JSON.stringify({ distributor: dist(), lines: skus.map((k) => ({ sku: k, quantity: c[k] })) }) });
      q.innerHTML = `<div class="quote-line"><span>Subtotal</span><span>${money(d.subtotal, 2)}</span></div>
        <div class="quote-line"><span>Volume discount${d.discount ? "" : " (from USD 2,000)"}</span><span>− ${money(d.discount, 2)}</span></div>
        <div class="quote-line"><span>Delivery by</span><span>${date(d.delivery_by)}</span></div>
        <p class="row-between"><span>Total</span><span class="quote-total">${money(d.total, 2)}</span></p>
        ${d.problems.map((p) => `<div class="alert alert--error">${esc(p)}</div>`).join("")}
        <div data-place></div>`;
      if (d.can_submit) SQB.slideConfirm($("[data-place]"), "Slide to place order", () => {
        const o = { order_id: "WEB-" + Date.now().toString(36).toUpperCase(), distributor: dist(), order_date: new Date().toISOString().slice(0, 10), lines: d.lines.length, value: d.total, status: "Submitted", delivery_by: d.delivery_by };
        store.set("orders", [o, ...(store.get().orders || [])]); setCart({});
        SQB.toast({ title: "Order placed", body: `${o.order_id} · ${money(o.value, 2)}` }); setTimeout(() => SQBApp.show("orders", true), 700);
      });
    } catch (err) { q.innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; }
  }

  async function orders() {
    const d = await api(`${API}/orders?distributor=${encodeURIComponent(dist())}`);
    const mine = placed().map((o) => ({ order_id: o.order_id, order_date: o.order_date, name: `${o.lines} line(s) · placed in this tab`, quantity: null, value: o.value, status: o.status }));
    $("[data-orders]").innerHTML = D.table([{ key: "order_id", label: "Order" }, { label: "Date", render: (r) => date(r.order_date) }, { key: "name", label: "Product" },
      { label: "Qty", num: true, render: (r) => (r.quantity == null ? "–" : num(r.quantity)) }, { label: "Value", num: true, render: (r) => money(r.value, 2) }, { label: "Status", render: (r) => D.chip(r.status) }],
      [...mine, ...d.items], { caption: "Order history" });
  }

  let qt; $("[data-od-q]").addEventListener("input", (e) => { clearTimeout(qt); qt = setTimeout(() => { st.q = e.target.value; st.page = 1; catalog(); }, 250); });
  $("[data-od-sort]").addEventListener("change", (e) => { st.sort = e.target.value; catalog(); });
  $("[data-dist]").addEventListener("change", (e) => { store.set("dist", e.target.value); catalog(); const v = location.hash.slice(1); if (v === "cart") renderCart(); if (v === "orders") orders(); });
  $("[data-reset]").addEventListener("click", () => { const d = dist(); store.clear(); store.set("dist", d); catalog(); badge(); const v = location.hash.slice(1); if (v === "cart") renderCart(); if (v === "orders") orders(); SQB.toast({ title: "Demo reset", body: "Cart and placed orders cleared." }); });
  SQBApp.onView((v) => { if (v === "cart") renderCart(); if (v === "orders") orders(); });
  api(`${API}/distributors`).then(async (d) => {
    st.dists = d.items;
    $("[data-dist]").innerHTML = d.items.map((x) => `<option value="${esc(x.code)}">${esc(x.name)}</option>`).join("");
    if (store.get().dist) $("[data-dist]").value = store.get().dist;
    // products in the cart from an earlier visit may sit on other pages: fetch them once for pricing
    const missing = Object.keys(cart()).filter((k) => !st.products[k]);
    for (const k of missing.slice(0, 30)) { const r = await api(`${API}/catalog?q=${encodeURIComponent(k)}&size=6`); r.items.forEach((x) => (st.products[x.sku] = x)); }
    await catalog(); badge(); SQBApp.start();
  }).catch((err) => { $("[data-products]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
