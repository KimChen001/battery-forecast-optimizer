// Small SVG chart for 24 hourly prices: forecast (dashed), actual (solid), optional plan strip.
(function (root) {
  const NS = "http://www.w3.org/2000/svg";
  const COLORS = { actual: "#ece8f4", forecast: "#c8bfdc", charge: "#6f86f2", sell: "#f2561d",
    chargeSoft: "rgba(111,134,242,.2)", sellSoft: "rgba(242,86,29,.2)", grid: "rgba(255,255,255,.06)",
    zero: "rgba(255,255,255,.2)", axis: "rgba(236,232,244,.42)", dot: "#0d0b16", cross: "rgba(255,255,255,.35)",
    now: "#e2c48a", bg: "#08060c" };

  function el(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }

  function niceStep(span, maxTicks) {
    const steps = [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000];
    for (const s of steps) if (span / s <= maxTicks) return s;
    return 1000;
  }

  // opts: forecast, actual (optional), shade (net MW per hour, optional), plan (net MW, optional),
  //       planLabel, height, fontSize, onEdit(h, price) to make forecast points draggable,
  //       tooltip (bool), yFix: [lo, hi] to freeze the scale while editing
  function priceChart(container, o) {
    const W = Math.max(280, container.clientWidth), fs = o.fontSize || 11;
    const plotH = o.height || 170, stripH = o.plan ? Math.round(plotH * 0.34) + 10 : 0;
    const m = { l: fs * 3.7, r: 8, t: 8, b: fs * 2 };
    const H = m.t + plotH + stripH + m.b;
    container.innerHTML = "";
    container.style.position = "relative";
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img",
      "aria-label": o.aria || "Hourly prices" }, container);
    svg.style.display = "block";
    svg.style.fontFamily = "inherit";

    const vals = [...o.forecast, ...(o.actual || [])];
    let lo = o.yFix ? o.yFix[0] : Math.min(0, ...vals), hi = o.yFix ? o.yFix[1] : Math.max(...vals) * 1.08;
    const step = niceStep(hi - lo, 4);
    lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
    const pw = W - m.l - m.r, bw = pw / 24;
    const x = h => m.l + (h + 0.5) * bw;
    const y = v => m.t + plotH - ((v - lo) / (hi - lo)) * plotH;

    // shading for the player's plan
    if (o.shade) o.shade.forEach((v, h) => {
      if (Math.abs(v) < 1) return;
      el("rect", { x: m.l + h * bw + 0.5, y: m.t, width: bw - 1, height: plotH,
        fill: v < 0 ? COLORS.chargeSoft : COLORS.sellSoft }, svg);
    });

    // grid and y labels
    for (let v = lo; v <= hi + 1e-9; v += step) {
      el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: v === 0 ? COLORS.zero : COLORS.grid, "stroke-width": 1 }, svg);
      const t = el("text", { x: m.l - 6, y: y(v) + fs * 0.35, "text-anchor": "end", "font-size": fs, fill: COLORS.axis }, svg);
      t.textContent = (v < 0 ? "−$" : "$") + Math.abs(v);
    }
    // x labels every 3 hours, at the hour boundary
    const xb = m.t + plotH + stripH + fs * 1.5;
    for (let h = 0; h <= 24; h += 6) {
      const t = el("text", { x: m.l + h * bw, y: xb, "text-anchor": h === 0 ? "start" : h === 24 ? "end" : "middle",
        "font-size": fs, fill: COLORS.axis }, svg);
      t.textContent = Core.hourLabel(h).replace(" ", " ");
    }

    function line(values, color, dash, width) {
      const d = values.map((v, h) => (h ? "L" : "M") + x(h).toFixed(1) + " " + y(v).toFixed(1)).join(" ");
      return el("path", { d, fill: "none", stroke: color, "stroke-width": width || 2,
        "stroke-dasharray": dash || "", "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
    }
    line(o.forecast, COLORS.forecast, "5 4", 2);
    const upto = o.upto === undefined ? 23 : o.upto;
    if (o.actual && upto >= 0) {
      line(o.actual.slice(0, upto + 1), COLORS.actual, "", o.actualWidth || 2.25);
      if (o.upto !== undefined) {
        el("line", { x1: x(upto), x2: x(upto), y1: m.t, y2: m.t + plotH, stroke: COLORS.now, "stroke-width": 1.5, "stroke-dasharray": "2 3", opacity: 0.8 }, svg);
        el("circle", { cx: x(upto), cy: y(o.actual[upto]), r: fs * 0.45, fill: COLORS.now, stroke: COLORS.bg, "stroke-width": 2 }, svg);
      }
    }

    // editable forecast points
    if (o.onEdit) o.forecast.forEach((v, h) => {
      el("circle", { cx: x(h), cy: y(v), r: Math.max(3.5, fs * 0.36), fill: COLORS.dot, stroke: COLORS.forecast, "stroke-width": 2 }, svg);
    });

    // plan strip: sell above the line (orange), charge below (blue), scaled to 100 MW
    if (o.plan) {
      const top = m.t + plotH + 10, mid = top + (stripH - 10) / 2, half = (stripH - 10) / 2 - 1;
      el("line", { x1: m.l, x2: W - m.r, y1: mid, y2: mid, stroke: COLORS.zero, "stroke-width": 1 }, svg);
      const lab = el("text", { x: m.l - 6, y: mid + fs * 0.35, "text-anchor": "end", "font-size": fs, fill: COLORS.axis }, svg);
      lab.textContent = o.planLabel || "Plan";
      o.plan.forEach((v, h) => {
        if (Math.abs(v) < 1) return;
        const hgt = Math.max(2, (Math.abs(v) / 100) * half), r = Math.min(3, bw * 0.15);
        const bx = m.l + h * bw + bw * 0.14, bwid = bw * 0.72;
        el("rect", { x: bx, y: v > 0 ? mid - hgt : mid, width: bwid, height: hgt, rx: r,
          fill: v > 0 ? COLORS.sell : COLORS.charge }, svg);
      });
    }

    // hover / drag layer
    const tip = document.createElement("div");
    tip.className = "chart-tip";
    tip.hidden = true;
    container.appendChild(tip);
    const cross = el("line", { y1: m.t, y2: m.t + plotH + stripH, stroke: COLORS.cross, "stroke-width": 1, visibility: "hidden" }, svg);
    const hit = el("rect", { x: m.l, y: 0, width: pw, height: m.t + plotH + stripH, fill: "transparent" }, svg);
    if (o.onEdit) hit.style.cursor = "ns-resize";
    container._geom = { svg, W, H, m, bw, plotH, lo, hi };
    container._opts = o;
    function hourAt(evt) { return geoHour(container, evt); }
    function show(evt) {
      if (o.tooltip === false) return;
      const h = hourAt(evt);
      cross.setAttribute("x1", x(h)); cross.setAttribute("x2", x(h)); cross.setAttribute("visibility", "visible");
      const rows = [`<b>${Core.rangeLabel(h, h)}</b>`];
      if (o.actual) rows.push(`Real price <span class="num">${Core.money(o.actual[h])}</span>`);
      rows.push(`Forecast <span class="num">${Core.money(o.forecast[h])}</span>`);
      if (o.plan && Math.abs(o.plan[h]) >= 1) rows.push((o.plan[h] > 0 ? "Sell " : "Charge ") + Math.round(Math.abs(o.plan[h])) + " MW");
      tip.innerHTML = rows.join("<br>");
      tip.hidden = false;
      const left = (x(h) / W) * container.clientWidth;
      tip.style.left = Math.min(container.clientWidth - tip.offsetWidth - 4, Math.max(4, left + 10)) + "px";
      tip.style.top = "4px";
    }
    hit.addEventListener("pointermove", e => { if (!drag) show(e); });
    hit.addEventListener("pointerleave", () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); });
    if (o.onEdit) {
      svg.style.touchAction = "none";
      hit.addEventListener("pointerdown", e => {
        e.preventDefault();
        drag = container;
        container._opts.onEdit(geoHour(container, e), geoPrice(container, e));
      });
    }
    return { lo, hi };
  }

  // Dragging survives re-renders: the container keeps the latest geometry and options.
  let drag = null;
  function geoHour(c, evt) {
    const g = c._geom, r = g.svg.getBoundingClientRect(), px = ((evt.clientX - r.left) / r.width) * g.W;
    return Math.max(0, Math.min(23, Math.floor((px - g.m.l) / g.bw)));
  }
  function geoPrice(c, evt) {
    const g = c._geom, r = g.svg.getBoundingClientRect(), py = ((evt.clientY - r.top) / r.height) * g.H;
    return g.lo + ((g.m.t + g.plotH - py) / g.plotH) * (g.hi - g.lo);
  }
  window.addEventListener("pointermove", e => { if (drag) drag._opts.onEdit(geoHour(drag, e), geoPrice(drag, e)); });
  window.addEventListener("pointerup", () => {
    if (!drag) return;
    const c = drag; drag = null;
    if (c._opts.onEditEnd) c._opts.onEditEnd();
  });

  root.Charts = { priceChart, COLORS };
})(window);
