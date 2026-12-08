// Shared logic for the phone game and the presenter screen.
// Battery and profit follow src/battery.py: 100 MW, 200 MWh, 90% round trip, $5/MWh wear.
(function (root) {
  const RTE = 0.9, KAPPA = 5, PMAX = 100, EMAX = 200;
  const ETA = Math.sqrt(RTE);

  // Player plan: actions[h] is 0 idle, 1 charge, 2 sell. Full power whenever possible.
  // Energy still stored at midnight is sold in the last hour, as in the report's rule of thumb.
  function simulate(actions) {
    const c = new Array(24).fill(0), d = new Array(24).fill(0), soc = new Array(24).fill(0);
    const flag = new Array(24).fill("");
    let s = 0;
    for (let h = 0; h < 24; h++) {
      if (actions[h] === 1) {
        c[h] = Math.min(PMAX, (EMAX - s) / ETA);
        if (c[h] < 0.5) { c[h] = 0; flag[h] = "full"; }
      } else if (actions[h] === 2) {
        d[h] = Math.min(PMAX, s * ETA);
        if (d[h] < 0.5) { d[h] = 0; flag[h] = "empty"; }
      }
      s += ETA * c[h] - d[h] / ETA;
      soc[h] = s;
    }
    let leftover = 0;
    if (s > 0.5) { leftover = s; d[23] += s * ETA; soc[23] = 0; }
    return { c, d, soc, flag, leftover };
  }

  function profit(prices, c, d) {
    let v = 0;
    for (let h = 0; h < 24; h++) v += prices[h] * (d[h] - c[h]) - KAPPA * (c[h] + d[h]);
    return v;
  }

  function netToCD(net) {
    return { c: net.map(x => (x < 0 ? -x : 0)), d: net.map(x => (x > 0 ? x : 0)) };
  }

  function profitNet(prices, net) {
    const { c, d } = netToCD(net);
    return profit(prices, c, d);
  }

  // Exact-enough optimizer for the presenter's what-if view: dynamic programming over the
  // state of charge in steps of about 0.25 MWh (start and end empty). Over 2025 it earns within 0.01% of
  // the MILP in total; the game itself shows the MILP plans from the backtest.
  function optimize(prices, res) {
    // Grid aligned to one hour of full-power charging, so full-power hours are exact.
    const K = res || 380, step = (PMAX * ETA) / K, N = Math.floor(EMAX / step + 1e-9) + 1;
    const up = K, dn = Math.floor((PMAX / ETA) / step + 1e-9);
    const NEG = -1e18;
    let V = new Float64Array(N).fill(NEG); V[0] = 0;
    const pol = [];
    for (let t = 23; t >= 0; t--) {
      const p = prices[t];
      const W = new Float64Array(N).fill(NEG), P = new Int32Array(N);
      for (let s = 0; s < N; s++) {
        let best = NEG, arg = 0;
        const lo = Math.max(0, s - dn), hi = Math.min(N - 1, s + up);
        for (let s2 = lo; s2 <= hi; s2++) {
          const v = V[s2];
          if (v === NEG) continue;
          const delta = (s2 - s) * step;
          const r = delta > 0 ? -(p + KAPPA) * (delta / ETA) : delta < 0 ? (p - KAPPA) * (-delta * ETA) : 0;
          if (r + v > best) { best = r + v; arg = s2; }
        }
        W[s] = best; P[s] = arg;
      }
      pol[t] = P; V = W;
    }
    const net = new Array(24).fill(0);
    let s = 0;
    for (let t = 0; t < 24; t++) {
      const s2 = pol[t][s], delta = (s2 - s) * step;
      net[t] = delta > 0 ? -delta / ETA : delta < 0 ? -delta * ETA : 0;
      s = s2;
    }
    return net;
  }

  function hourLabel(h) {
    const x = ((h % 24) + 24) % 24;
    if (x === 0) return "12 am";
    if (x === 12) return "12 pm";
    return x < 12 ? x + " am" : (x - 12) + " pm";
  }

  function rangeLabel(a, b) { // hours a..b inclusive, as clock times "6–8 am"
    const A = hourLabel(a), B = hourLabel(b + 1);
    const [an, ap] = A.split(" "), [bn, bp] = B.split(" ");
    return ap === bp ? an + "–" + bn + " " + bp : A + "–" + B;
  }

  // "Charge 1–4 am, sell 6–8 am, ..." from a net schedule (MW, + sells, − charges)
  function describe(net, minMW) {
    const m = minMW || 5, parts = [];
    let h = 0;
    while (h < 24) {
      const k = net[h] < -m ? "charge" : net[h] > m ? "sell" : null;
      if (!k) { h++; continue; }
      let e = h;
      while (e + 1 < 24 && (k === "charge" ? net[e + 1] < -m : net[e + 1] > m)) e++;
      parts.push(k + " " + rangeLabel(h, e));
      h = e + 1;
    }
    if (!parts.length) return "Stay idle all day";
    const s = parts.join(", ");
    return s.charAt(0).toUpperCase() + s.slice(1);
  }

  function money(x, digits) {
    const v = Math.round(x);
    const s = "$" + Math.abs(v).toLocaleString("en-US");
    return v < 0 ? "−" + s : s;
  }

  function moneyM(x) { return "$" + (x / 1e6).toFixed(2) + "M"; }

  function mae(a, b) {
    let s = 0;
    for (let h = 0; h < 24; h++) s += Math.abs(a[h] - b[h]);
    return s / 24;
  }

  const api = { RTE, KAPPA, PMAX, EMAX, ETA, simulate, profit, profitNet, netToCD, optimize,
    hourLabel, rangeLabel, describe, money, moneyM, mae };
  if (typeof module !== "undefined") module.exports = api; else root.Core = api;
})(typeof window !== "undefined" ? window : globalThis);
