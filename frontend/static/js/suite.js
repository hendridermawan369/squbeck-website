(() => {
  const sel = document.querySelector("[data-entity-select]");
  if (!sel) return;
  sel.addEventListener("change", () => document.querySelectorAll("[data-entity]").forEach((el) => { el.hidden = el.dataset.entity !== sel.value; }));
})();
