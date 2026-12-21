/* D3 chart helpers (window.SQBChart). Every chart: value labels, hover band + tooltip, responsive,
   aria-label on the SVG, and the caller keeps a data-table alternative next to it. */
(() => {
  "use strict";
  const d3 = window.d3;
  // Each demo has its own accent (static/css/brands.css); charts follow it, with the SQUBECK greens as fallback.
  const css = (name, fallback) => (getComputedStyle(document.body).getPropertyValue(name) || "").trim() || fallback;
  const C = { lime: css("--chart-soft", "#A9DD4F"), forest: css("--chart-main", "#2F6B45"), ink: "#0F1E17", warn: "#D98A2B", bad: "#C2413A", grey: "#C9CFC6" };
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fmtShort = (v) => Math.abs(v) >= 1e6 ? d3.format(".2~s")(v).replace("M", " M") : Math.abs(v) >= 1e3 ? d3.format(".3~s")(v).replace("k", " k") : d3.format(",.4~g")(v);

  function frame(el, height, label) {
    el.innerHTML = ""; el.classList.add("d3chart");
    const width = Math.max(280, el.clientWidth || 600);
    const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${height}`).attr("role", "img").attr("aria-label", label);
    const tip = d3.select(el).append("div").attr("class", "d3tip").style("opacity", 0);
    return { svg, tip, width };
  }
  function observe(el, draw) {
    let w = el.clientWidth;
    const ro = new ResizeObserver(() => { if (Math.abs(el.clientWidth - w) > 8) { w = el.clientWidth; draw(); } });
    ro.observe(el); el._ro?.disconnect?.(); el._ro = ro;
  }
  function tipAt(tip, el, x, y, html) {
    tip.html(html);
    tip.selectAll("i[data-c]").each(function () { this.style.background = this.dataset.c; }); // CSSOM, allowed by CSP
    tip.style("left", Math.max(70, Math.min(el.clientWidth - 70, x)) + "px").style("top", y + "px").style("opacity", 1);
  }

  /* Grouped bars with optional line on a right axis.
     opts: { labels, series:[{name, values, color}], line?:{name, values, color, format}, height, format, label, highlight? } */
  function bars(el, opts) {
    const draw = () => {
      const H = opts.height || 280, m = { t: 24, r: opts.line ? 44 : 8, b: 30, l: 52 };
      const { svg, tip, width } = frame(el, H, opts.label);
      const x0 = d3.scaleBand().domain(opts.labels).range([m.l, width - m.r]).paddingInner(0.28).paddingOuter(0.1);
      const x1 = d3.scaleBand().domain(opts.series.map((s) => s.name)).range([0, x0.bandwidth()]).padding(0.12);
      const max = d3.max(opts.series.flatMap((s) => s.values)) || 1;
      const y = d3.scaleLinear().domain([0, max * 1.15]).nice().range([H - m.b, m.t]);
      const fmt = opts.format || fmtShort;
      svg.append("g").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(4).tickSize(-(width - m.l - m.r)).tickFormat(fmt)).call((g) => g.selectAll(".tick line").attr("stroke-dasharray", "2,4"));
      const step = Math.ceil(opts.labels.length / Math.max(1, Math.floor((width - 80) / 64)));
      svg.append("g").attr("transform", `translate(0,${H - m.b})`).call(d3.axisBottom(x0).tickSize(0).tickPadding(10).tickFormat((d, i) => (i % step ? "" : d)));
      const groups = svg.append("g").selectAll("g").data(opts.labels).join("g").attr("transform", (d) => `translate(${x0(d)},0)`);
      groups.append("rect").attr("class", "band").attr("x", -x0.step() * x0.paddingInner() / 2).attr("width", x0.step()).attr("y", m.t - 14).attr("height", H - m.b - m.t + 14).attr("rx", 10);
      const showVals = x1.bandwidth() >= 16;
      opts.series.forEach((s, si) => {
        const r = groups.append("rect").attr("x", x1(s.name)).attr("width", x1.bandwidth()).attr("rx", Math.min(6, x1.bandwidth() / 3)).attr("fill", s.color)
          .attr("y", H - m.b).attr("height", 0);
        const tgt = (d, i) => y(s.values[opts.labels.indexOf(d)] || 0);
        (reduce ? r : r.transition().duration(500).delay((d, i) => i * 18)).attr("y", tgt).attr("height", (d) => H - m.b - tgt(d));
        if (showVals) groups.append("text").attr("class", "val").attr("text-anchor", "middle").attr("x", x1(s.name) + x1.bandwidth() / 2)
          .attr("y", (d) => tgt(d) - 5).text((d) => { const v = s.values[opts.labels.indexOf(d)]; return v ? fmt(v) : ""; });
      });
      if (opts.line) {
        const y2 = d3.scaleLinear().domain([0, (d3.max(opts.line.values.filter((v) => v != null)) || 1) * 1.25]).nice().range([H - m.b, m.t]);
        svg.append("g").attr("transform", `translate(${width - m.r},0)`).call(d3.axisRight(y2).ticks(4).tickSize(0).tickPadding(6));
        const pts = opts.labels.map((d, i) => [x0(d) + x0.bandwidth() / 2, opts.line.values[i]]).filter((p) => p[1] != null);
        const path = svg.append("path").attr("fill", "none").attr("stroke", opts.line.color).attr("stroke-width", 2.5).attr("stroke-linecap", "round")
          .attr("d", d3.line().curve(d3.curveMonotoneX).x((p) => p[0]).y((p) => y2(p[1]))(pts));
        if (!reduce) { const L = path.node().getTotalLength(); path.attr("stroke-dasharray", L).attr("stroke-dashoffset", L).transition().duration(900).attr("stroke-dashoffset", 0); }
        svg.append("g").selectAll("circle").data(pts).join("circle").attr("cx", (p) => p[0]).attr("cy", (p) => y2(p[1])).attr("r", 3).attr("fill", "#fff").attr("stroke", opts.line.color).attr("stroke-width", 2);
      }
      groups.append("rect").attr("x", -x0.step() * x0.paddingInner() / 2).attr("width", x0.step()).attr("y", 0).attr("height", H).attr("fill", "transparent")
        .on("pointerenter pointermove", function (ev, d) {
          groups.selectAll(".band").classed("on", (b) => b === d);
          const i = opts.labels.indexOf(d);
          const rows = opts.series.map((s) => `<div><i data-c="${s.color}"></i>${s.name}: <b>${fmt(s.values[i] || 0)}</b></div>`).join("") +
            (opts.line && opts.line.values[i] != null ? `<div><i data-c="${opts.line.color}"></i>${opts.line.name}: <b>${(opts.line.format || String)(opts.line.values[i])}</b></div>` : "");
          tipAt(tip, el, x0(d) + x0.bandwidth() / 2, y(d3.max(opts.series, (s) => s.values[i] || 0)) - 4, `<strong>${d}</strong>${rows}`);
        })
        .on("pointerleave", () => { groups.selectAll(".band").classed("on", false); tip.style("opacity", 0); });
    };
    draw(); observe(el, draw);
  }

  /* Horizontal bars with labels inside the plot. opts: { items:[{label, value, color?}], format, label, color } */
  function hbars(el, opts) {
    const draw = () => {
      const rowH = 30, m = { t: 6, r: 70, b: 6, l: Math.min(170, Math.max(90, (el.clientWidth || 400) * 0.32)) };
      const H = m.t + m.b + rowH * opts.items.length;
      const { svg, tip, width } = frame(el, H, opts.label);
      const lo = Math.min(0, d3.min(opts.items, (d) => d.value) || 0);
      const x = d3.scaleLinear().domain([lo, Math.max(d3.max(opts.items, (d) => d.value) || 1, lo < 0 ? 0.0001 : 1)]).range([m.l, width - m.r]);
      const y = d3.scaleBand().domain(opts.items.map((d) => d.label)).range([m.t, H - m.b]).padding(0.32);
      const fmt = opts.format || fmtShort;
      const g = svg.append("g").selectAll("g").data(opts.items).join("g");
      g.append("rect").attr("x", m.l).attr("y", (d) => y(d.label)).attr("width", width - m.r - m.l).attr("height", y.bandwidth()).attr("rx", y.bandwidth() / 2).attr("fill", "#F1F1EB");
      const x0 = x(0);
      const bar = g.append("rect").attr("x", (d) => (lo < 0 && d.value < 0 ? x(d.value) : lo < 0 ? x0 : m.l)).attr("y", (d) => y(d.label)).attr("height", y.bandwidth()).attr("rx", y.bandwidth() / 2)
        .attr("fill", (d) => d.color || (lo < 0 && d.value < 0 ? C.warn : opts.color || C.forest)).attr("width", 0);
      (reduce ? bar : bar.transition().duration(600)).attr("width", (d) => (lo < 0 ? Math.max(3, Math.abs(x(d.value) - x0)) : Math.max(y.bandwidth(), x(d.value) - m.l)));
      if (lo < 0) svg.append("line").attr("x1", x0).attr("x2", x0).attr("y1", m.t).attr("y2", H - m.b).attr("stroke", C.ink).attr("stroke-opacity", 0.35);
      const maxChars = Math.floor((m.l - 14) / 6.4);
      g.append("text").attr("x", m.l - 10).attr("y", (d) => y(d.label) + y.bandwidth() / 2).attr("dy", "0.35em").attr("text-anchor", "end").attr("font-size", 12).attr("fill", C.ink)
        .text((d) => (d.label.length > maxChars ? d.label.slice(0, maxChars - 1) + "…" : d.label)).append("title").text((d) => d.label);
      g.append("text").attr("class", "val").attr("x", width - m.r + 8).attr("y", (d) => y(d.label) + y.bandwidth() / 2).attr("dy", "0.35em").text((d) => fmt(d.value));
      g.on("pointerenter pointermove", (ev, d) => tipAt(tip, el, x(d.value), y(d.label), `<strong>${d.label}</strong>${fmt(d.value)}`)).on("pointerleave", () => tip.style("opacity", 0));
    };
    draw(); observe(el, draw);
  }

  /* Area/line trend. opts: { labels, series:[{name, values, color}], format, label, height } */
  function area(el, opts) {
    const draw = () => {
      const H = opts.height || 240, m = { t: 16, r: 12, b: 30, l: 52 };
      const { svg, tip, width } = frame(el, H, opts.label);
      const x = d3.scalePoint().domain(opts.labels).range([m.l, width - m.r]);
      const y = d3.scaleLinear().domain([0, (d3.max(opts.series.flatMap((s) => s.values)) || 1) * 1.12]).nice().range([H - m.b, m.t]);
      const fmt = opts.format || fmtShort;
      svg.append("g").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(4).tickSize(-(width - m.l - m.r)).tickFormat(fmt)).call((g) => g.selectAll(".tick line").attr("stroke-dasharray", "2,4"));
      const step = Math.ceil(opts.labels.length / Math.max(1, Math.floor((width - 80) / 64)));
      svg.append("g").attr("transform", `translate(0,${H - m.b})`).call(d3.axisBottom(x).tickSize(0).tickPadding(10).tickFormat((d, i) => (i % step ? "" : d)));
      opts.series.forEach((s, si) => {
        const id = "g" + Math.random().toString(36).slice(2, 8);
        const grad = svg.append("defs").append("linearGradient").attr("id", id).attr("x1", 0).attr("x2", 0).attr("y1", 0).attr("y2", 1);
        grad.append("stop").attr("offset", "0%").attr("stop-color", s.color).attr("stop-opacity", si ? 0.12 : 0.35);
        grad.append("stop").attr("offset", "100%").attr("stop-color", s.color).attr("stop-opacity", 0.02);
        const pts = opts.labels.map((d, i) => [x(d), s.values[i]]);
        svg.append("path").attr("fill", `url(#${id})`).attr("d", d3.area().curve(d3.curveMonotoneX).x((p) => p[0]).y0(H - m.b).y1((p) => y(p[1]))(pts));
        const p = svg.append("path").attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 2.5).attr("d", d3.line().curve(d3.curveMonotoneX).x((q) => q[0]).y((q) => y(q[1]))(pts));
        if (!reduce) { const L = p.node().getTotalLength(); p.attr("stroke-dasharray", L).attr("stroke-dashoffset", L).transition().duration(900).attr("stroke-dashoffset", 0); }
      });
      const guide = svg.append("line").attr("y1", m.t).attr("y2", H - m.b).attr("stroke", C.ink).attr("stroke-opacity", 0.15).style("opacity", 0);
      const dots = svg.append("g").selectAll("circle").data(opts.series).join("circle").attr("r", 4).attr("fill", "#fff").attr("stroke", (s) => s.color).attr("stroke-width", 2).style("opacity", 0);
      svg.append("rect").attr("x", m.l).attr("y", 0).attr("width", width - m.l - m.r).attr("height", H).attr("fill", "transparent")
        .on("pointermove", (ev) => {
          const [mx] = d3.pointer(ev); const i = Math.max(0, Math.min(opts.labels.length - 1, Math.round((mx - m.l) / (x.step() || 1)))); const d = opts.labels[i];
          guide.attr("x1", x(d)).attr("x2", x(d)).style("opacity", 1);
          dots.attr("cx", x(d)).attr("cy", (s) => y(s.values[i])).style("opacity", 1);
          tipAt(tip, el, x(d), y(d3.max(opts.series, (s) => s.values[i])), `<strong>${d}</strong>` + opts.series.map((s) => `<div><i data-c="${s.color}"></i>${s.name}: <b>${fmt(s.values[i])}</b></div>`).join(""));
        })
        .on("pointerleave", () => { guide.style("opacity", 0); dots.style("opacity", 0); tip.style("opacity", 0); });
    };
    draw(); observe(el, draw);
  }

  window.SQBChart = { bars, hbars, area, C, fmtShort };
})();
