/* Distributor ordering: a B2B storefront for a distributor's buyer.
   Catalogue, prices and order rules live on the server (/api/v1/demos/ordering/*); the cart and orders placed in the
   demo stay in sessionStorage. Nothing is shipped, invoiced or charged. */
(() => {
  "use strict";
  const { $, $$, api, esc, num, money, date } = window.SQB;
  const D = window.SQBDemo;
  if (!$("[data-app]") || !$("[data-products]")) return;
  const API = "/api/v1/demos/ordering", store = D.session("sqb-ordering");
  const st = { category: "", type: "", q: "", sort: "featured", inStock: false, page: 1, products: {}, dists: [], openValue: 0 };
  const cart = () => store.get().cart || {};
  const dist = () => $("[data-dist]").value;
  const acct = () => st.dists.find((x) => x.code === dist());
  const placed = () => (store.get().orders || []).filter((o) => o.distributor === dist());
  const pack = (p, size) => (window.SQBPack ? window.SQBPack(p, size) : "");
  const cartValue = () => Object.entries(cart()).reduce((s, [k, q]) => s + (st.products[k]?.price || 0) * q, 0);
  const placedOpen = () => placed().reduce((s, o) => s + o.value, 0);
  const available = () => (acct()?.credit_limit || 0) - st.openValue - placedOpen();
  const deliveryDate = () => { const d = new Date((st.asOf || "2026-09-30") + "T00:00:00"); d.setDate(d.getDate() + (acct()?.lead_days || 0)); return d.toISOString().slice(0, 10); };

  function setCart(c) { store.set("cart", c); badge(); miniCart(); }
  function badge() {
    const n = Object.keys(cart()).length;
    $('[data-count="cart"]').textContent = n || "";
    $("[data-cart-val]").textContent = n ? money(cartValue(), 0) : "";
    $('[data-count="orders"]').textContent = placed().length || "";
  }

  function stockNote(p) {
    if (p.available_units < p.min_order) return '<span class="stock stock--out">Out of stock</span>';
    if (p.available_units < p.min_order * 4) return `<span class="stock stock--low">Low: ${num(p.available_units)} left</span>`;
    return `<span class="stock">${num(p.available_units)} in stock</span>`;
  }

  async function catalog() {
    const p = new URLSearchParams({ sort: st.sort, page: st.page, size: 24 });
    if (st.category) p.set("category", st.category); if (st.type) p.set("type", st.type); if (st.q) p.set("q", st.q); if (st.inStock) p.set("in_stock", "true");
    const ticket = (st.ticket = (st.ticket || 0) + 1);
    const d = await api(`${API}/catalog?${p}`);
    d.items.forEach((x) => (st.products[x.sku] = x));
    if (ticket !== st.ticket) return;  // a newer filter or search is already loading: do not show stale results
    const cats = $("[data-cats]");
    if (!cats.dataset.ready) {
      const total = Object.values(d.category_counts).reduce((a, b) => a + b, 0);
      cats.innerHTML = [["", "All products", total], ...d.categories.map((c) => [c, c, d.category_counts[c]])]
        .map(([v, l, n]) => `<button type="button" class="cat cat--${esc((v || "all").toLowerCase().replace(/\s+/g, "-"))}" aria-pressed="${v === st.category}" data-cat="${esc(v)}"><span>${esc(l)}</span><small>${num(n)}</small></button>`).join("");
      cats.dataset.ready = "1";
    }
    $("[data-types]").innerHTML = [["", "All types"], ...d.types.map((t) => [t.label, `${t.label} (${t.count})`])]
      .map(([v, l]) => `<label class="check"><input type="radio" name="ptype" value="${esc(v)}" ${v === st.type ? "checked" : ""} data-type> ${esc(l)}</label>`).join("");
    const c = cart();
    $("[data-od-result]").textContent = `${num(d.total)} product${d.total === 1 ? "" : "s"}${st.category ? " in " + st.category : ""}${st.type ? " · " + st.type : ""}${st.q ? ` matching “${st.q}”` : ""}`;
    $("[data-products]").innerHTML = d.items.length ? d.items.map((x) => {
      const inCart = c[x.sku] || 0, out = x.available_units < x.min_order;
      return `<article class="prod ${inCart ? "is-in-cart" : ""}"><div class="prod__img">${pack(x, 116)}</div>
        <div class="prod__body"><span class="meta">${esc(x.brand)} · ${esc(x.sku)}</span><h3>${esc(x.name)}</h3>
        <div class="row"><span class="price">${money(x.price, 2)}<small>/unit</small></span>${stockNote(x)}</div>
        <span class="meta">Case of ${x.min_order} · ${money(x.price * x.min_order, 2)} per case</span></div>
        <div class="prod__buy"><span class="stepper-qty"><button type="button" data-step="-1" data-sku="${esc(x.sku)}" aria-label="One case fewer of ${esc(x.name)}" ${out ? "disabled" : ""}>−</button>
          <input type="number" inputmode="numeric" min="0" step="${x.min_order}" value="${inCart || x.min_order}" data-qty="${esc(x.sku)}" aria-label="Units of ${esc(x.name)}" ${out ? "disabled" : ""}>
          <button type="button" data-step="1" data-sku="${esc(x.sku)}" aria-label="One case more of ${esc(x.name)}" ${out ? "disabled" : ""}>+</button></span>
          <button class="btn btn--${inCart ? "secondary" : "primary"} btn--small" type="button" data-add="${esc(x.sku)}" ${out ? "disabled" : ""}>${inCart ? "Update" : "Add"}</button></div>
        <p class="prod__err" data-err="${esc(x.sku)}" role="status"></p></article>`;
    }).join("") : '<div class="empty">No products match. Clear the search or choose another category.</div>';
    $("[data-od-pager]").replaceChildren(D.pager(d.total, d.page, d.size, (n) => { st.page = n; catalog().then(() => $("[data-od-result]").scrollIntoView({ block: "start" })); }));
  }

  function miniCart() {
    const c = cart(), skus = Object.keys(c), v = cartValue();
    $("[data-mini-cart]").innerHTML = skus.length ? skus.map((k) => { const p = st.products[k] || { name: k, price: 0 };
      return `<li><span class="mini-cart__name">${esc(p.name)}</span><span>${num(c[k])} × ${money(p.price, 2)}</span><strong>${money(p.price * c[k], 2)}</strong></li>`; }).join("")
      : '<li class="muted">Your cart is empty. Add full cases from the catalogue.</li>';
    const next = v < 2000 ? [2000, "1.5%"] : v < 5000 ? [5000, "3%"] : null;
    const pct = Math.min(100, (v / 5000) * 100);
    $("[data-disc]").innerHTML = skus.length ? `<div class="disc-bar" role="img" aria-label="Progress to the 3% volume discount"><i></i><b></b></div>
      <p class="small">${next ? `Add ${money(next[0] - v, 2)} more for ${next[1]} volume discount.` : "3% volume discount applies."}</p>
      <div class="split-line"><span>Subtotal</span><strong>${money(v, 2)}</strong></div>
      <div class="split-line ${v > available() ? "is-bad" : ""}"><span>Credit left after this order</span><strong>${money(available() - v, 0)}</strong></div>
      <div class="split-line"><span>Estimated delivery</span><strong>${date(deliveryDate())}</strong></div>` : "";
    const bar = $("[data-disc] .disc-bar i"); if (bar) bar.style.width = pct.toFixed(1) + "%";
    $("[data-go-cart]").disabled = !skus.length;
  }

  function account() {
    const a = acct(); if (!a) return;
    const avail = available();
    $("[data-credit-line]").textContent = `${money(avail, 0)} credit available`;
    $("[data-credit-line]").classList.toggle("is-low", avail < 3000);
    $("[data-acct]").innerHTML = `<dt>Account</dt><dd>${esc(a.name)} · ${esc(a.region)}</dd>
      <dt>Credit limit</dt><dd>${money(a.credit_limit, 0)}</dd><dt>Open orders</dt><dd>${money(st.openValue + placedOpen(), 0)}</dd>
      <dt>Available</dt><dd><strong>${money(avail, 0)}</strong></dd><dt>Delivery</dt><dd>${a.lead_days} days after confirmation · by ${date(deliveryDate())}</dd>`;
  }

  async function loadAccount() {
    const d = await api(`${API}/orders?distributor=${encodeURIComponent(dist())}`);
    st.openValue = d.open_value; st.history = d.items;
    account(); miniCart(); badge();
  }

  /* ---------- checkout */
  async function renderCart() {
    const c = cart(), skus = Object.keys(c), box = $("[data-cart]");
    $("[data-step-rules]").classList.remove("on"); $("[data-step-confirm]").classList.remove("on");
    if (!skus.length) { box.innerHTML = '<div class="empty">Your cart is empty. <button class="linklike" type="button" data-back-shop>Go to the catalogue</button></div>'; $("[data-quote]").innerHTML = '<p class="sub">Add products, then check the order.</p>'; return; }
    box.innerHTML = skus.map((k) => { const p = st.products[k] || { name: k, price: 0, min_order: 1, brand: "", category: "" };
      return `<article class="cline">${p.brand ? `<div class="cline__img">${pack(p, 64)}</div>` : "<div></div>"}<div class="cline__name"><strong>${esc(p.name)}</strong><small>${esc(k)} · case of ${p.min_order}</small></div>
        <span class="stepper-qty"><button type="button" data-cstep="-1" data-sku="${esc(k)}" aria-label="One case fewer">−</button><input type="number" value="${c[k]}" min="0" step="${p.min_order}" data-cqty="${esc(k)}" aria-label="Units of ${esc(p.name)}"><button type="button" data-cstep="1" data-sku="${esc(k)}" aria-label="One case more">+</button></span>
        <span class="cline__amt">${money(p.price * c[k], 2)}</span><button class="icon-btn" type="button" data-remove="${esc(k)}" aria-label="Remove ${esc(p.name)}">✕</button></article>`; }).join("");
    const q = $("[data-quote]");
    try {
      const d = await api(`${API}/quote`, { method: "POST", body: JSON.stringify({ distributor: dist(), lines: skus.map((k) => ({ sku: k, quantity: c[k] })) }) });
      $("[data-step-rules]").classList.add("on");
      const avail = available();
      const extra = placedOpen() && d.total > avail ? [`Order would exceed the credit available after orders placed in this tab (USD ${Math.round(avail).toLocaleString("en-US")})`] : [];
      const problems = [...d.problems, ...extra], ok = !problems.length;
      q.innerHTML = `<div class="quote-line"><span>Subtotal</span><span>${money(d.subtotal, 2)}</span></div>
        <div class="quote-line"><span>Volume discount${d.discount ? "" : " (from USD 2,000)"}</span><span>− ${money(d.discount, 2)}</span></div>
        <div class="quote-line"><span>Delivery by</span><span>${date(d.delivery_by)}</span></div>
        <div class="quote-line"><span>Credit available</span><span>${money(avail, 0)}</span></div>
        <p class="row-between"><span>Total</span><span class="quote-total">${money(d.total, 2)}</span></p>
        <ul class="rule-list">${[["Full cases only", !problems.some((p) => /multiples/.test(p))], ["Enough stock", !problems.some((p) => /available/.test(p))], ["Within credit", !problems.some((p) => /credit/.test(p))]]
          .map(([l, pass]) => `<li class="${pass ? "r-ok" : "r-bad"}">${pass ? "✓" : "✕"} ${l}</li>`).join("")}</ul>
        ${problems.map((p) => `<div class="alert alert--error">${esc(p)}</div>`).join("")}
        <div data-place></div><p class="small muted">Placing the order here is a demo: nothing is sent to a warehouse.</p>`;
      if (ok) SQB.slideConfirm($("[data-place]"), "Slide to place order", () => {
        const o = { order_id: "WEB-" + Date.now().toString(36).toUpperCase(), distributor: dist(), order_date: st.asOf || new Date().toISOString().slice(0, 10), lines: d.lines.length,
          units: d.lines.reduce((s, l) => s + l.quantity, 0), value: d.total, status: "Submitted", delivery_by: d.delivery_by, items: d.lines.map((l) => ({ name: l.name, quantity: l.quantity, amount: l.amount })) };
        store.set("orders", [o, ...(store.get().orders || [])]); setCart({}); account(); badge();
        confirmation(o);
      });
    } catch (err) { q.innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; }
  }

  function confirmation(o) {
    $("[data-step-confirm]").classList.add("on");
    $("[data-cart]").innerHTML = `<div class="confirm-card"><span class="confirm-tick" aria-hidden="true">✓</span><h2>Order ${esc(o.order_id)} placed</h2>
      <p>${o.lines} line(s), ${num(o.units)} units, ${money(o.value, 2)}. Expected delivery by <strong>${date(o.delivery_by)}</strong>.</p>
      <ol class="next-steps"><li><strong>Now:</strong> the order is <em>Submitted</em> and reserves your credit.</li><li><strong>Supplier:</strong> confirms stock and picks the cases (simulated).</li><li><strong>Delivery:</strong> the driver hands over the delivery note; the invoice follows.</li></ol>
      <div class="btn-row"><button class="btn btn--primary btn--small" type="button" data-show-orders>See my orders</button><button class="btn btn--secondary btn--small" type="button" data-back-shop>Order more</button></div></div>`;
    $("[data-quote]").innerHTML = `<p class="small">Credit available now: <strong>${money(available(), 0)}</strong>.</p>`;
    SQB.toast({ title: "Order placed", body: `${o.order_id} · ${money(o.value, 2)}` });
  }

  async function orders() {
    if (!st.history) await loadAccount();
    const mine = placed(), hist = st.history || [];
    $("[data-orders]").innerHTML = (mine.length ? `<h2 class="h3-size">Placed in this tab</h2><div class="order-cards">${mine.map((o) => `<article class="order-card"><header><strong>${esc(o.order_id)}</strong>${D.chip(o.status)}</header>
      <p>${date(o.order_date)} · ${o.lines} line(s) · ${num(o.units || 0)} units · placed in this tab</p><p class="order-card__val">${money(o.value, 2)}</p><p class="small muted">Delivery by ${date(o.delivery_by)}</p>
      <details><summary>Lines</summary><ul>${(o.items || []).map((i) => `<li>${esc(i.name)} · ${num(i.quantity)} · ${money(i.amount, 2)}</li>`).join("")}</ul></details></article>`).join("")}</div>` : "") +
      `<h2 class="h3-size">Earlier orders</h2>` + D.table([{ key: "order_id", label: "Order" }, { label: "Date", render: (r) => date(r.order_date) }, { key: "name", label: "Product" },
        { label: "Qty", num: true, render: (r) => num(r.quantity) }, { label: "Value", num: true, render: (r) => money(r.value, 2) }, { label: "Status", render: (r) => D.chip(r.status) }], hist, { caption: "Order history" });
  }

  /* ---------- events */
  const addLine = (sku, qty) => {
    const p = st.products[sku], c = cart(), err = $(`[data-err="${sku}"]`);
    if (qty % p.min_order) { if (err) err.textContent = `Order in full cases of ${p.min_order}.`; return false; }
    if (qty > p.available_units) { if (err) err.textContent = `Only ${num(p.available_units)} units in stock.`; return false; }
    if (err) err.textContent = "";
    if (qty > 0) c[sku] = qty; else delete c[sku];
    setCart(c); account();
    SQB.toast({ title: qty > 0 ? "Added to order" : "Removed", body: `${p.name} · ${num(qty)} units` });
    return true;
  };
  document.addEventListener("click", (e) => {
    const s = e.target.closest("[data-step]");
    if (s) { const p = st.products[s.dataset.sku], inp = $(`[data-qty="${s.dataset.sku}"]`); inp.value = Math.max(0, Number(inp.value || 0) + Number(s.dataset.step) * p.min_order); return; }
    const a = e.target.closest("[data-add]");
    if (a) { if (addLine(a.dataset.add, Number($(`[data-qty="${a.dataset.add}"]`).value || 0))) catalog(); return; }
    const cs = e.target.closest("[data-cstep]");
    if (cs) { const p = st.products[cs.dataset.sku], c = cart(); c[cs.dataset.sku] = Math.max(0, (c[cs.dataset.sku] || 0) + Number(cs.dataset.cstep) * (p?.min_order || 1)); if (!c[cs.dataset.sku]) delete c[cs.dataset.sku]; setCart(c); renderCart(); return; }
    const r = e.target.closest("[data-remove]");
    if (r) { const before = cart(), c = { ...before }; delete c[r.dataset.remove]; setCart(c); renderCart(); SQB.toast({ title: "Line removed", undo: () => { setCart(before); renderCart(); } }); return; }
    const cat = e.target.closest("[data-cat]");
    if (cat) { $$("[data-cat]").forEach((x) => x.setAttribute("aria-pressed", String(x === cat))); st.category = cat.dataset.cat; st.type = ""; st.page = 1; catalog(); return; }
    if (e.target.closest("[data-go-cart]")) { SQBApp.show("cart", true); return; }
    if (e.target.closest("[data-back-shop]")) { SQBApp.show("catalog", true); return; }
    if (e.target.closest("[data-show-orders]")) { SQBApp.show("orders", true); }
  });
  document.addEventListener("change", (e) => {
    if (e.target.matches("[data-type]")) { st.type = e.target.value; st.page = 1; catalog(); }
    if (e.target.matches("[data-cqty]")) { const c = cart(), v = Number(e.target.value || 0); if (v > 0) c[e.target.dataset.cqty] = v; else delete c[e.target.dataset.cqty]; setCart(c); renderCart(); }
  });
  let qt; $("[data-od-q]").addEventListener("input", (e) => { clearTimeout(qt); qt = setTimeout(() => { st.q = e.target.value.trim(); st.page = 1; if (location.hash.slice(1) !== "catalog") SQBApp.show("catalog"); catalog(); }, 250); });
  $("[data-store-search]").addEventListener("submit", (e) => e.preventDefault());
  $("[data-od-sort]").addEventListener("change", (e) => { st.sort = e.target.value; catalog(); });
  $("[data-instock]").addEventListener("change", (e) => { st.inStock = e.target.checked; st.page = 1; catalog(); });
  $("[data-dist]").addEventListener("change", async (e) => { store.set("dist", e.target.value); st.history = null; await loadAccount(); const v = location.hash.slice(1); if (v === "cart") renderCart(); if (v === "orders") orders(); });
  $("[data-reset]").addEventListener("click", async () => { const d = dist(); store.clear(); store.set("dist", d); await loadAccount(); catalog(); const v = location.hash.slice(1); if (v === "cart") renderCart(); if (v === "orders") orders(); SQB.toast({ title: "Demo reset", body: "Cart and orders cleared." }); });
  SQBApp.onView((v) => { if (v === "cart") renderCart(); if (v === "orders") orders(); });

  api(`${API}/distributors`).then(async (d) => {
    st.dists = d.items;
    $("[data-dist]").innerHTML = d.items.map((x) => `<option value="${esc(x.code)}">${esc(x.name)}</option>`).join("");
    if (store.get().dist) $("[data-dist]").value = store.get().dist;
    st.asOf = (await api("/api/v1/demos/workforce/filters").catch(() => ({}))).max_date || "2026-09-30";
    // products in the cart from an earlier visit may sit on other pages: fetch them once for pricing
    const missing = Object.keys(cart()).filter((k) => !st.products[k]);
    for (const k of missing.slice(0, 30)) { const r = await api(`${API}/catalog?q=${encodeURIComponent(k)}&size=6`); r.items.forEach((x) => (st.products[x.sku] = x)); }
    await Promise.all([catalog(), loadAccount()]); SQBApp.start();
  }).catch((err) => { $("[data-products]").innerHTML = `<div class="alert alert--error">${esc(err.message)}</div>`; });
})();
