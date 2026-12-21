/* Runs in <head> before the page paints, so the chosen theme never flashes.
   Order: the visitor's saved choice, then the device setting, then light. Kept tiny and dependency-free. */
(function () {
  var root = document.documentElement, theme = "light";
  try {
    var saved = localStorage.getItem("sqb-theme");
    if (saved === "dark" || saved === "light") theme = saved;
    else if (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches) theme = "dark";
  } catch (e) { /* storage blocked: fall back to light */ }
  root.setAttribute("data-theme", theme);
  var meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", theme === "dark" ? "#0B1310" : "#F4F3EE");
})();
