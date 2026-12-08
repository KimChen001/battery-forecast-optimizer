(function () {
  const $ = id => document.getElementById(id);
  const GAME = window.GAME, META = window.META, API = window.DEMO_API;
  const params = new URLSearchParams(location.search);
  // no countdown unless the presenter adds ?t=60 to the link: the real auction gives traders hours, not a minute
  const BID_SECONDS = params.has("t") ? +params.get("t") : 0;
  const LABELS = {
    ceiling: "Perfect hindsight",
    fc_opt: "Optimizer with our forecast",
    you: "You",
    fc_rule: "Rule of thumb with our forecast",
    baseline: "Rule of thumb with yesterday's prices",
    idle: "Do nothing",
  };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const buzz = ms => { if (navigator.vibrate) navigator.vibrate(ms); };

  let round = Math.max(0, GAME.findIndex(g => g.date === params.get("day")));
  let actions = new Array(24).fill(0), timerId = 0, submitted = false, skip = false, target = 0;
  const tries = {}, best = {};
  let spot = null; // hours flashed by the "cheapest / priciest" chips
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode: nothing kept */ } },
  };
  // an anonymous id per phone, so the class board can tell a first try from a replay
  const PID = store.get("bfo_pid") || (() => {
    const id = Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
    store.set("bfo_pid", id);
    return id;
  })();
  let lastAttempt = 0;

  function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }

  function show(id) {
    document.querySelectorAll(".screen").forEach(s => s.classList.toggle("on", s.id === id));
    window.scrollTo(0, 0);
  }

  function animateNumber(node, from, to, ms) {
    const t0 = performance.now();
    cancelAnimationFrame(node._raf);
    (function frame(t) {
      const k = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - k, 3), v = from + (to - from) * e;
      node.textContent = Core.money(v);
      if (k < 1) node._raf = requestAnimationFrame(frame);
    })(t0);
    node._v = to;
  }

  function dayBefore(g) {
    const d = new Date(g.date + "T12:00:00");
    d.setDate(d.getDate() - 1);
    return d.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" });
  }
  function shortDay(g) {
    return new Date(g.date + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  }

  // ---------------- intro ----------------
  function intro() {
    const g = GAME[round];
    $("intro-lede").innerHTML = `It is <b>${dayBefore(g)}</b>, and you run a big battery. Orders for tomorrow's auction are due at 10 am: buy power when it's cheap, sell it when it's dear.`;
    // worked example: the single best buy-then-sell pair in tomorrow's forecast
    const F = g.forecast;
    let lo = 0, hi = 1;
    for (let a = 0; a < 24; a++) for (let b = a + 1; b < 24; b++) if (F[b] - F[a] > F[hi] - F[lo]) { lo = a; hi = b; }
    const ex = new Array(24).fill(0);
    ex[lo] = 1; ex[hi] = 2;
    const sim = Core.simulate(ex), gain = Core.profit(F, sim.c, sim.d);
    heroSky($("hero-sky"), F, lo, hi, gain);
    $("ex-h1").textContent = Core.hourLabel(lo); $("ex-p1").textContent = Core.money(F[lo]);
    $("ex-h2").textContent = Core.hourLabel(hi); $("ex-p2").textContent = Core.money(F[hi]);
    $("hero-cap").innerHTML = `Pay ${Core.money(F[lo] * sim.c[lo])} for 100 MW at ${Core.hourLabel(lo)}, get ${Core.money(F[hi] * sim.d[hi])} for it at ${Core.hourLabel(hi)}. ` +
      `About a tenth is lost inside the battery and wear costs $5/MWh, so you keep <b>${Core.money(gain)}</b>.`;
    if (API) {
      $("nick-wrap").hidden = false;
      $("nick").value = store.get("bfo_name") || "";
      $("fine").textContent = "Your first try goes on the class board. Only your name and profit are sent.";
    }
    if (BID_SECONDS) $("fine").textContent = `Auction closes in ${BID_SECONDS} seconds · real ERCOT North hub prices, 2025`;
  }

  // Tomorrow's forecast as a row of glowing columns, with the trade drawn as an arc from buy to sell.
  function heroSky(box, F, lo, hi, gain) {
    const W = 340, base = 176, top = Math.max(...F), bw = W / 24, H = base + 16;
    const y = p => base - Math.max(4, (Math.max(0, p) / top) * 96);
    const f1 = v => v.toFixed(1);
    let s = `<svg viewBox="0 0 ${W} ${H}" aria-hidden="true"><defs>` +
      `<linearGradient id="hcol" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ece8f4" stop-opacity=".3"/><stop offset="1" stop-color="#ece8f4" stop-opacity=".04"/></linearGradient>` +
      `<filter id="hglow" x="-200%" y="-50%" width="500%" height="200%"><feGaussianBlur stdDeviation="3.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>`;
    F.forEach((p, h) => {
      const w = bw * 0.56, x = h * bw + (bw - w) / 2, yy = y(p), cls = h === lo ? "buy" : h === hi ? "sell" : "";
      s += `<rect class="hc ${cls}" x="${f1(x)}" y="${f1(yy)}" width="${f1(w)}" height="${f1(base - yy)}" rx="${f1(w / 2)}"` +
        (cls ? ` filter="url(#hglow)"` : ` fill="url(#hcol)"`) + ` style="animation-delay:${h * 22}ms"/>`;
    });
    const x1 = (lo + 0.5) * bw, x2 = (hi + 0.5) * bw, y1 = y(F[lo]) - 7, y2 = y(F[hi]) - 7;
    const cy = Math.min(y1, y2) - 34 - Math.min(26, (x2 - x1) * 0.12), cx = (x1 + x2) / 2;
    s += `<path id="harc" class="arc" d="M${f1(x1)} ${f1(y1)} Q${f1(cx)} ${f1(cy)} ${f1(x2)} ${f1(y2)}"/>`;
    s += `<circle class="spark" r="3" filter="url(#hglow)"><animateMotion dur="2.2s" repeatCount="indefinite"><mpath href="#harc"/></animateMotion></circle>`;
    // the profit pill floats just above the arc's highest point, so the whole arc stays visible
    let ym = Math.min(y1, y2), xm = cx;
    for (let t = 0; t <= 1; t += 0.02) {
      const yy = (1 - t) * (1 - t) * y1 + 2 * (1 - t) * t * cy + t * t * y2;
      if (yy < ym) { ym = yy; xm = (1 - t) * (1 - t) * x1 + 2 * (1 - t) * t * cx + t * t * x2; }
    }
    ym -= 22;
    const label = "+" + Core.money(gain), pw = 22 + label.length * 8.4;
    const px = Math.min(W - pw / 2 - 2, Math.max(pw / 2 + 2, xm));
    s += `<g class="hpill" transform="translate(${f1(px)} ${f1(ym)})"><rect x="${f1(-pw / 2)}" y="-14" width="${f1(pw)}" height="28" rx="14"/>` +
      `<text y="5.5" text-anchor="middle">${label}</text></g>`;
    [[0, "12a", "start"], [6, "6a", "middle"], [12, "12p", "middle"], [18, "6p", "middle"], [24, "12a", "end"]].forEach(([h, t, a]) => {
      s += `<text class="hax" x="${f1(h * bw)}" y="${H - 2}" text-anchor="${a}">${t}</text>`;
    });
    box.innerHTML = s + "</svg>";
  }

  // ---------------- orders ----------------
  function startBid() {
    const g = GAME[round];
    actions = new Array(24).fill(0);
    submitted = false;
    tries[g.date] = (tries[g.date] || 0) + 1;
    $("bid-round").textContent = `Day ${round + 1} of ${GAME.length} · ${g.title}` + (tries[g.date] > 1 ? ` · try ${tries[g.date]}` : "");
    $("bid-day").innerHTML = `Orders for <em>${shortDay(g)}</em>`;
    spot = null;
    buildRows(g);
    target = Core.profitNet(g.forecast, g.plans.fc_opt); // what the optimizer's plan earns if the forecast is right
    $("sum-target").textContent = Core.money(target);
    show("s-bid");
    $("sum-profit")._v = 0;
    update();
    startTimer();
  }

  function buildRows(g) {
    const list = $("orders"), F = g.forecast, hi = Math.max(...F), lo = Math.min(...F);
    list.innerHTML = "";
    F.forEach((p, h) => {
      const li = document.createElement("li");
      li.className = "row";
      li.dataset.h = h;
      const tag = p === lo ? '<em class="tag lo">Lowest</em>' : p === hi ? '<em class="tag hi">Highest</em>' : "";
      const heat = (0.03 + 0.2 * Math.pow(Math.max(0, p - lo) / Math.max(1, hi - lo), 1.5)).toFixed(3); // pricier hours glow warmer
      li.innerHTML =
        `<span class="hr">${Core.hourLabel(h)}</span>` +
        `<span class="px"><i class="depth" style="width:${Math.max(8, (Math.max(0, p) / hi) * 100).toFixed(1)}%;--heat:${heat}"></i>` +
        `<b>${Core.money(p)}</b>${tag}<span class="money"></span></span>` +
        `<span class="act"><button class="ob buy" data-a="1" aria-pressed="false">Buy</button>` +
        `<button class="ob sell" data-a="2" aria-pressed="false">Sell</button></span>` +
        `<span class="soc"><i></i></span>`;
      list.appendChild(li);
    });
  }

  function startTimer() {
    clearInterval(timerId);
    const box = $("timer");
    box.hidden = !BID_SECONDS;
    if (!BID_SECONDS) return;
    const end = performance.now() + BID_SECONDS * 1000, C = 169.6;
    box.classList.remove("hurry");
    timerId = setInterval(() => {
      const left = Math.max(0, (end - performance.now()) / 1000);
      $("timer-t").textContent = Math.ceil(left);
      $("timer-arc").setAttribute("stroke-dashoffset", (C * (1 - left / BID_SECONDS)).toFixed(1));
      $("timer-arc").setAttribute("stroke", left <= 10 ? "#f2561d" : "#ece8f4");
      box.classList.toggle("hurry", left <= 10);
      if (left <= 0) { clearInterval(timerId); submit(); }
    }, 100);
  }

  // one tap = one order; a second tap on the same button cancels it
  let warnTimer = 0;
  $("orders").addEventListener("click", e => {
    const btn = e.target.closest(".ob");
    if (!btn || submitted) return;
    const row = btn.closest(".row"), h = +row.dataset.h, a = +btn.dataset.a;
    if (actions[h] === a) { actions[h] = 0; buzz(5); update(); return; }
    const trial = actions.slice();
    trial[h] = a;
    const f = Core.simulate(trial).flag[h];
    if (f) { refuse(row, h, f); return; }
    actions[h] = a;
    buzz(8);
    update();
    row.classList.remove("bump"); void row.offsetWidth; row.classList.add("bump");
  });

  function refuse(row, h, f) {
    buzz([30, 30, 30]);
    row.classList.remove("shake"); void row.offsetWidth; row.classList.add("shake");
    const hint = $("hint");
    hint.className = "hint warn";
    hint.textContent = f === "empty"
      ? `Nothing left to sell at ${Core.hourLabel(h)}. The battery holds about 2 hours of buying, and about a tenth is lost on the way. Buy in an earlier hour first.`
      : `The battery is already full at ${Core.hourLabel(h)}. It holds about 2 hours of buying. Sell in an earlier hour first.`;
    clearTimeout(warnTimer);
    warnTimer = setTimeout(update, 4500);
  }

  // The whole day at a glance above the list: forecast columns lit by your orders, the battery's charge
  // underneath, and a frame over the hours currently on screen. Tap a column to jump to that hour.
  function renderSky(sim) {
    const g = GAME[round], F = g.forecast, box = $("sky");
    const W = Math.max(240, box.clientWidth), base = 46, top = Math.max(...F), bw = W / 24;
    const y = p => base - Math.max(3, (Math.max(0, p) / top) * 40);
    const f1 = v => v.toFixed(1);
    let s = `<svg viewBox="0 0 ${W} 68" preserveAspectRatio="none"><defs><linearGradient id="socg" x1="0" y1="0" x2="0" y2="1">` +
      `<stop offset="0" stop-color="#c8bfdc" stop-opacity=".75"/><stop offset="1" stop-color="#c8bfdc" stop-opacity=".2"/></linearGradient></defs>` +
      `<rect class="sk-view" id="sk-view" x="0" y="0" width="0" height="${base + 3}" rx="7"/>`;
    F.forEach((p, h) => {
      const a = actions[h], cls = sim.flag[h] ? "void" : a === 1 ? "buy" : a === 2 ? "sell" : sim.d[h] > 0.5 ? "left" : "";
      const w = bw * 0.58, x = h * bw + (bw - w) / 2, yy = y(p);
      s += `<rect class="sk ${cls}${spot && spot.has(h) ? " spot" : ""}" x="${f1(x)}" y="${f1(yy)}" width="${f1(w)}" height="${f1(base - yy)}" rx="${f1(Math.min(3, w / 2))}"/>`;
    });
    const bt = base + 8, bh = 10;
    let d = `M0 ${bt + bh}`;
    for (let h = 0; h < 24; h++) d += ` L${f1((h + 1) * bw)} ${f1(bt + bh - (sim.soc[h] / Core.EMAX) * bh)}`;
    s += `<rect class="sk-band" x="0" y="${bt}" width="${W}" height="${bh}" rx="3"/><path class="sk-soc" d="${d} L${W} ${bt + bh} Z"/>`;
    box.innerHTML = s + "</svg>";
    syncView();
  }

  // frame the hours that are visible between the sticky header and the dock
  let viewRaf = 0;
  function syncView() {
    const v = document.getElementById("sk-view");
    if (!v || !$("s-bid").classList.contains("on")) return;
    const top = $("s-bid").querySelector(".bid-top").getBoundingClientRect().bottom;
    const bot = $("s-bid").querySelector(".dock").getBoundingClientRect().top;
    const rows = $("orders").children, W = $("sky").clientWidth, bw = W / 24;
    let a = -1, b = -1;
    for (let h = 0; h < rows.length; h++) {
      const r = rows[h].getBoundingClientRect(), mid = (r.top + r.bottom) / 2;
      if (mid > top && mid < bot) { if (a < 0) a = h; b = h; }
    }
    if (a < 0) { v.setAttribute("width", 0); return; }
    v.setAttribute("x", (a * bw).toFixed(1));
    v.setAttribute("width", ((b - a + 1) * bw).toFixed(1));
  }
  window.addEventListener("scroll", () => { cancelAnimationFrame(viewRaf); viewRaf = requestAnimationFrame(syncView); }, { passive: true });

  function jumpTo(h) {
    const row = $("orders").children[h];
    if (!row) return;
    row.scrollIntoView({ block: "center", behavior: "smooth" });
    row.classList.remove("spot"); void row.offsetWidth; row.classList.add("spot");
  }
  $("sky").addEventListener("click", e => {
    const r = $("sky").getBoundingClientRect();
    jumpTo(Math.max(0, Math.min(23, Math.floor(((e.clientX - r.left) / r.width) * 24))));
    buzz(5);
  });

  $("tools").addEventListener("click", e => {
    const b = e.target.closest(".chip");
    if (!b || submitted) return;
    buzz(6);
    if (b.dataset.tool === "clear") { actions.fill(0); update(); return; }
    const F = GAME[round].forecast, cheap = b.dataset.tool === "lo";
    const hours = F.map((p, h) => h).sort((p, q) => (cheap ? F[p] - F[q] : F[q] - F[p])).slice(0, 3).sort((p, q) => p - q);
    spot = new Set(hours);
    update();
    hours.forEach(h => { const row = $("orders").children[h]; row.classList.remove("spot"); void row.offsetWidth; row.classList.add("spot"); });
    $("orders").children[hours[0]].scrollIntoView({ block: "center", behavior: "smooth" });
    const mine = spot;
    setTimeout(() => { if (spot === mine) { spot = null; update(); } }, 2400);
  });

  function update() {
    const g = GAME[round], sim = Core.simulate(actions), rows = $("orders").children;
    const K = Core.KAPPA, E = Core.ETA;
    let e = 0, cost = 0; // energy in the battery (MWh) and what it cost to buy, wear included
    for (let h = 0; h < 24; h++) {
      const r = rows[h], a = actions[h], f = sim.flag[h], p = g.forecast[h];
      const avg = e > 0.5 ? cost / e : 0; // cost of each stored MWh
      r.classList.remove("good");
      r.classList.toggle("buy", a === 1);
      r.classList.toggle("sell", a === 2);
      r.classList.toggle("void", !!f);
      r.querySelectorAll(".ob").forEach(b => { const on = +b.dataset.a === a; b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); });
      const m = r.querySelector(".money");
      m.className = "money";
      if (f) m.textContent = f === "full" ? "battery full: does nothing" : "battery empty: does nothing";
      //   keeps "11 MW, then full" and "profit +$X" whole when the narrow column wraps
      else if (a === 1) { m.textContent = `you pay ${Core.money(p * sim.c[h])}` + (sim.c[h] < 99 ? ` · ${Math.round(sim.c[h])} MW, then full` : ""); m.classList.add("c"); }
      else if (a === 2 || sim.d[h] > 0.5) {
        const gain = sim.d[h] * (p - K) - avg * (sim.d[h] / E);
        m.innerHTML = (a === 2 ? "you earn " : "leftover sold: ") + Core.money(p * sim.d[h]) +
          ` · <b class="${gain >= 0 ? "up" : "down"}">${gain >= 0 ? "profit&nbsp;+" : "loss&nbsp;"}${Core.money(gain)}</b>` +
          (a === 2 && sim.d[h] < 99 ? `<br>${Math.round(sim.d[h])}&nbsp;MW, then&nbsp;empty` : "");
        m.classList.add("s");
      } else if (e > 0.5) {
        // no order here yet: what one hour of selling would make, against what the stored power cost
        const d = Math.min(Core.PMAX, e * E), gain = d * (p - K) - avg * (d / E);
        if (gain > 0.5) { m.textContent = `sell here: +${Core.money(gain)}`; m.classList.add("gain"); r.classList.add("good"); }
        else { m.textContent = `needs ${Core.money(Math.ceil(avg / E + K))} to profit`; m.classList.add("lose"); }
      } else m.textContent = "";
      if (sim.c[h] > 0.5) { cost += sim.c[h] * (p + K); e += sim.c[h] * E; }
      if (sim.d[h] > 0.5 && e > 0) {
        const out = Math.min(e, sim.d[h] / E);
        cost -= avg * out; e -= out;
        if (e < 0.5) { e = 0; cost = 0; }
      }
      r.querySelector(".soc i").style.height = ((sim.soc[h] / Core.EMAX) * 100).toFixed(1) + "%";
    }
    const v = Core.profit(g.forecast, sim.c, sim.d), b = $("sum-profit");
    b.className = "v " + (v < -0.5 ? "neg" : v > 0.5 ? "pos" : "");
    animateNumber(b, b._v || 0, v, 350);
    const nc = actions.filter(x => x === 1).length, ns = actions.filter(x => x === 2).length;
    const share = target > 0 ? v / target : 0, fill = Math.max(0, Math.min(1, share)) * 100 + "%", pct = $("tg-pct");
    $("tg-bar").style.width = fill;
    $("tg-dot").style.left = fill;
    $("meter").classList.toggle("full", share >= 0.999);
    $("meter").classList.toggle("neg", v < -0.5);
    pct.textContent = !nc && !ns ? "$0 if you do nothing" : v < -0.5 ? "losing money" : share >= 0.999 ? "target reached" : `${Math.round(share * 100)}% of target`;
    renderSky(sim);
    const hint = $("hint");
    hint.className = "hint";
    if (!nc && !ns) hint.textContent = "Tap Buy in cheap hours to charge your battery. Then Sell in pricier hours later in the day.";
    else if (sim.flag.includes("empty") || sim.flag.includes("full")) { hint.textContent = "Striped orders do nothing. Change the hours before them, or cancel them."; hint.classList.add("warn"); }
    else if (!ns) hint.textContent = "Battery charged. Glowing prices are hours where selling makes money; the rest would lose it.";
    else if (sim.leftover > 1) { hint.textContent = "Still charged at midnight: the rest is sold at 11 pm's price."; hint.classList.add("warn"); }
    else if (v < -0.5) { hint.textContent = "These orders lose money even if the forecast is right. Buy cheaper or sell pricier."; hint.classList.add("warn"); }
    else if (share < 0.75) hint.textContent = "There's more in this forecast. Look for another cheap-then-pricey stretch.";
    else if (share < 0.999) hint.textContent = "Close to the target. Orders settle at tomorrow's real prices, not the forecast.";
    else hint.textContent = "You hit the target. Now see what tomorrow's real prices do.";
    $("submit").disabled = !(nc || ns);
  }

  async function submit() {
    if (submitted) return;
    submitted = true;
    clearInterval(timerId);
    clearTimeout(warnTimer);
    buzz([20, 40, 60]);
    $("closing").classList.add("on");
    await sleep(1500);
    $("closing").classList.remove("on");
    race();
  }

  // ---------------- race ----------------
  function cashflows(prices, c, d) {
    return prices.map((p, h) => p * (d[h] - c[h]) - Core.KAPPA * (c[h] + d[h]));
  }

  async function race() {
    const g = GAME[round], P = g.profits, sim = Core.simulate(actions);
    const opt = Core.netToCD(g.plans.fc_opt);
    const cy = cashflows(g.actual, sim.c, sim.d), co = cashflows(g.actual, opt.c, opt.d);
    co[23] += P.fc_opt - co.reduce((a, b) => a + b, 0); // stored plan is rounded to 0.1 MW; end on the backtest's exact profit
    skip = false;
    $("race-day").innerHTML = `${shortDay(g)} · <em>${esc(g.title)}</em>`;
    $("to-result").hidden = true;
    $("skip").hidden = false;
    $("ck-k").textContent = "Hour";
    $("ck-k2").textContent = "Real price";
    const youNet = sim.d.map((d, h) => d - sim.c[h]);
    const cells = (box, net) => {
      box.innerHTML = net.map(v => `<i class="${v < -1 ? "c" : v > 1 ? "s" : ""}"></i>`).join("");
      return Array.from(box.children);
    };
    const sy = cells($("rs-you"), youNet), so = cells($("rs-opt"), g.plans.fc_opt);
    const rec = $("receipt");
    rec.innerHTML = '<li class="wait">Your orders settle here as each hour clears.</li>';
    show("s-race");
    const drawRace = upto => Charts.priceChart($("race-chart"), { forecast: g.forecast, actual: g.actual, upto, shade: youNet, height: 120, fontSize: 10, tooltip: false });
    drawRace(-1);

    // lane scale: zero to the best possible, with room for losses
    let cumY = 0, cumO = 0, minC = 0, maxC = Math.max(P.ceiling, 1);
    cy.forEach(v => { cumY += v; minC = Math.min(minC, cumY); maxC = Math.max(maxC, cumY); });
    co.forEach(v => { cumO += v; minC = Math.min(minC, cumO); maxC = Math.max(maxC, cumO); });
    const pos = v => ((v - minC) / (maxC - minC)) * 100;
    ["you", "opt"].forEach(k => { $("zero-" + k).style.left = pos(0) + "%"; setBar(k, 0); $("cash-" + k).textContent = "$0"; $("cash-" + k)._v = 0; });
    function setBar(k, v) {
      const a = pos(Math.min(0, v)), b = pos(Math.max(0, v));
      $("bar-" + k).style.left = a + "%";
      $("bar-" + k).style.width = Math.max(0, b - a) + "%";
    }
    function popAt(lane, v) {
      if (Math.abs(v) < 150) return;
      const s = document.createElement("span");
      s.className = "pop " + (v > 0 ? "up" : "down");
      s.textContent = (v > 0 ? "+" : "−") + Core.money(Math.abs(v));
      $(lane).appendChild(s);
      setTimeout(() => s.remove(), 1000);
    }
    const signed = v => (v > 0.5 ? "+" : v < -0.5 ? "−" : "") + Core.money(Math.abs(v));
    const hiF = Math.max(...g.forecast);

    let y = 0, o = 0;
    for (let h = 0; h < 24; h++) {
      const pr = g.actual[h], spike = pr > hiF * 1.6;
      $("ck-h").textContent = Core.hourLabel(h).toUpperCase();
      const pv = $("ck-p");
      pv.className = "v" + (spike ? " spike" : "");
      pv.innerHTML = `${Core.money(pr)}<small>/MWh</small>`;
      const miss = pr - g.forecast[h];
      $("ck-f").textContent = `forecast ${Core.money(g.forecast[h])}` + (Math.abs(miss) >= 10 ? (miss > 0 ? " · higher" : " · lower") : "");
      if (!skip) drawRace(h);
      sy.forEach((c, i) => { c.classList.toggle("lit", i <= h); c.classList.toggle("now", i === h); });
      so.forEach((c, i) => { c.classList.toggle("lit", i <= h); c.classList.toggle("now", i === h); });
      if (sim.c[h] > 0.5 || sim.d[h] > 0.5) {
        const w = rec.querySelector(".wait");
        if (w) w.remove();
        const li = document.createElement("li");
        const buy = sim.c[h] > 0.5, mw = Math.round(buy ? sim.c[h] : sim.d[h]);
        li.className = "rc-row " + (buy ? "buy" : "sell") + (skip ? "" : " new");
        li.innerHTML = `<span class="t">${Core.hourLabel(h)}</span>` +
          `<span class="w">${buy ? "Bought" : h === 23 && actions[h] !== 2 ? "Sold leftover" : "Sold"} ${mw} MW at <b>${Core.money(pr)}</b></span>` +
          `<span class="m ${cy[h] >= 0 ? "up" : "down"}">${signed(cy[h])}</span>`;
        rec.prepend(li);
      }
      const y0 = y, o0 = o;
      y += cy[h]; o += co[h];
      if (!skip) {
        animateNumber($("cash-you"), y0, y, 260);
        animateNumber($("cash-opt"), o0, o, 260);
        popAt("lane-you", cy[h]);
        popAt("lane-opt", co[h]);
        if (spike) buzz(80);
      }
      setBar("you", y); setBar("opt", o);
      $("lane-you").classList.toggle("lead", y > o + 0.5);
      $("lane-opt").classList.toggle("lead", o > y + 0.5);
      if (!skip) await sleep(spike ? 1100 : 480);
    }
    [["cash-you", y], ["cash-opt", o]].forEach(([id, v]) => { const n = $(id); cancelAnimationFrame(n._raf); n._v = v; n.textContent = Core.money(v); });
    sy.concat(so).forEach(c => c.classList.remove("now"));
    drawRace(undefined);
    if (rec.querySelector(".wait")) rec.querySelector(".wait").textContent = "No orders placed. Your battery sat idle all day.";
    $("ck-k").textContent = "Day settled";
    const traded = sim.c.some(x => x > 0.5) || sim.d.some(x => x > 0.5);
    $("ck-h").textContent = y >= o - 0.5 ? "You win!" : !traded ? "Sat it out" : y > 0.5 ? "In the money" : "Tough day";
    $("ck-k2").textContent = "vs. optimizer";
    $("ck-p").className = "v";
    $("ck-p").textContent = Core.money(y - o).replace("$", y >= o ? "+$" : "$");
    $("ck-f").textContent = y >= o - 0.5 ? "you're ahead" : "see what it did differently";
    $("skip").hidden = true;
    $("to-result").hidden = false;
    if (API) {
      // every finished day is sent; the class board ranks each phone's first try
      lastAttempt = (+store.get("bfo_done_" + g.date) || 0) + 1;
      store.set("bfo_done_" + g.date, lastAttempt);
      post(g.date, y, lastAttempt);
    }
  }
  $("skip").addEventListener("click", () => { skip = true; });

  // ---------------- result ----------------
  function result() {
    const g = GAME[round], P = g.profits, sim = Core.simulate(actions);
    const you = Core.profit(g.actual, sim.c, sim.d), net = sim.d.map((d, h) => d - sim.c[h]);
    show("s-result");
    $("res-eyebrow").textContent = `Day ${round + 1} · ${g.title} · ${shortDay(g)}`;
    const traded = sim.c.some(x => x > 0.5) || sim.d.some(x => x > 0.5);
    const tiers = [
      [!traded, 0, "Sat it out", "idle"],
      [you >= P.ceiling - 1, 4, "Perfect hindsight", "b4"],
      [you > P.fc_opt, 3, "Grid oracle · beat the optimizer", "b3"],
      [you >= P.fc_rule && you > 0.5, 2, "Peak hunter · beat the rule of thumb", "b2"],
      [you > 0.5, 1, "In the money", "b1"],
      [true, 0, "Burned by the market", "b0"],
    ];
    const [, tier, name, cls] = tiers.find(t => t[0]);
    const badge = $("res-badge");
    badge.className = "badge " + cls;
    badge.textContent = name;
    const big = $("res-big");
    big.className = "res-big " + (you < 0 ? "neg" : "pos");
    big._v = 0;
    animateNumber(big, 0, you, 1100);
    const share = Math.round((you / P.ceiling) * 100);
    $("res-sub").textContent = !traded ? `Your battery sat idle. Perfect hindsight would have made ${Core.money(P.ceiling)} on this day.`
      : you > 0 ? `${share}% of the most anyone could have made with perfect hindsight (${Core.money(P.ceiling)}).`
      : `Perfect hindsight would have made ${Core.money(P.ceiling)} on this day.`;

    $("vs-you").textContent = Core.money(you);
    $("vs-opt").textContent = Core.money(P.fc_opt);
    const a = Math.max(0, you), b = Math.max(0, P.fc_opt), tot = a + b || 1;
    $("tug-a").style.width = "50%"; $("tug-b").style.width = "50%";
    setTimeout(() => { $("tug-a").style.width = (a / tot) * 100 + "%"; $("tug-b").style.width = (b / tot) * 100 + "%"; }, 300);
    let verdict;
    const plan = Core.describe(g.plans.fc_opt).toLowerCase();
    const tip = `<span class="tip"><b>Tip:</b> the optimizer's orders today were to ${esc(plan)}.</span>`;
    if (!traded) verdict = `Playing it safe earns $0. This day had up to ${Core.money(P.ceiling)} in it.` + tip;
    else if (you >= P.ceiling - 1) verdict = "You matched perfect hindsight. Nobody does that two days in a row.";
    else if (you > P.fc_opt) verdict = `You beat the optimizer by ${Core.money(you - P.fc_opt)}. It plans every day of the year like this, in under a second, so now try the next day.`;
    else if (you >= P.fc_rule && you > 0.5) verdict = `Nice: you beat the rule of thumb. The optimizer made ${Core.money(P.fc_opt - you)} more.` + tip;
    else if (you > 0.5) verdict = `You made money. The optimizer made ${Core.money(P.fc_opt - you)} more.` + tip;
    else verdict = `The market got you this time. Buy in the cheapest hours and sell in the priciest ones after them.` + tip;
    $("verdict").innerHTML = verdict;
    const prev = best[g.date];
    best[g.date] = prev === undefined ? you : Math.max(prev, you);
    if (prev !== undefined) $("res-sub").textContent += you > prev + 0.5 ? ` New personal best (was ${Core.money(prev)}).` : ` Your best on this day: ${Core.money(best[g.date])}.`;
    if (API && lastAttempt) $("res-sub").textContent += lastAttempt === 1 ? " This first try is on the class board." : " Practice round: the class board keeps your first try.";

    // ladder
    const items = [{ k: "ceiling", v: P.ceiling }, { k: "fc_opt", v: P.fc_opt, cls: "ours" }, { k: "you", v: you, cls: "you" },
      { k: "fc_rule", v: P.fc_rule }, { k: "baseline", v: P.baseline }];
    if (traded) items.push({ k: "idle", v: 0, cls: "idle" });
    items.sort((p, q) => q.v - p.v || (p.k === "idle" ? 1 : -1));
    $("lad-title").textContent = `${items.length === 6 ? "Six" : "Five"} ways to play the same day`;
    const lo = Math.min(0, ...items.map(i => i.v)), hi = Math.max(...items.map(i => i.v));
    const pos = v => ((v - lo) / (hi - lo)) * 100;
    const lad = $("ladder");
    lad.innerHTML = "";
    items.forEach((it, i) => {
      const d = document.createElement("div");
      d.className = "lad " + (it.cls || "");
      const x0 = pos(Math.min(0, it.v)), x1 = pos(Math.max(0, it.v));
      d.innerHTML = `<div class="lad-top"><span></span><span class="v">${Core.money(it.v)}</span></div>` +
        `<div class="lad-track"><span class="zero" style="left:${pos(0)}%"></span><i style="left:${x0}%;width:${Math.max(0.8, x1 - x0)}%"></i></div>`;
      d.querySelector(".lad-top span").textContent = LABELS[it.k];
      if (it.v < -0.5 && it.k !== "you") d.querySelector(".lad-top span").insertAdjacentHTML("beforeend", '<small class="worse">worse than doing nothing</small>');
      lad.appendChild(d);
      setTimeout(() => d.classList.add("in"), 500 + i * 160);
    });

    Charts.priceChart($("res-chart"), { forecast: g.forecast, actual: g.actual, shade: net, height: 150 });

    const strip = arr => `<div class="strip">${arr.map(v => `<i class="${v < -1 ? "c" : v > 1 ? "s" : ""}"></i>`).join("")}</div>`;
    $("strips").innerHTML = `<span class="mono">You</span>${strip(net)}<span class="mono">Optimizer</span>${strip(g.plans.fc_opt)}` +
      `<span></span><div class="strip-axis"><span>12a</span><span>6a</span><span>12p</span><span>6p</span><span>12a</span></div>`;
    const cycles = g.plans.fc_opt.reduce((n, v, h, arr) => n + (v > 1 && !(arr[h - 1] > 1) ? 1 : 0), 0);
    $("opt-note").textContent = `Optimizer: ${Core.describe(g.plans.fc_opt)}.` +
      (cycles > 1 ? ` ${cycles === 2 ? "Two" : cycles} rounds of buying and selling, from the same forecast you saw.` : "");

    const Y = META.year, yr = $("year");
    yr.innerHTML = "";
    [["baseline", ""], ["fc_rule", ""], ["fc_opt", "ours"], ["ceiling", ""]].forEach(([k, cls], i) => {
      const r = document.createElement("div");
      r.className = "yr-row " + cls;
      r.innerHTML = `<span></span><span class="v">${Core.moneyM(Y[k])}</span><span class="t"><i></i></span>`;
      r.querySelector("span").textContent = LABELS[k];
      yr.appendChild(r);
      setTimeout(() => { r.querySelector("i").style.width = (Y[k] / Y.ceiling) * 100 + "%"; }, 700 + i * 150);
    });
    const k = x => "$" + Math.round(x / 1000) + "k";
    $("year-note").textContent = `A better forecast adds ${k(Y.fc_rule - Y.baseline)}. Letting the optimizer plan the hours adds ${k(Y.fc_opt - Y.fc_rule)} more: ${Math.round((Y.fc_opt / Y.ceiling) * 1000) / 10}% of perfect hindsight, every day of 2025.`;

    const nxt = (round + 1) % GAME.length;
    $("next").textContent = (nxt === 0 ? `Back to day 1: ${GAME[0].title}` : `Next day: ${GAME[nxt].title}`) + " →";
    const won = you > P.fc_opt; // after a win, moving on is the natural next step; otherwise trying again is
    $("next").className = "cta" + (won ? "" : " ghost");
    $("again").className = "cta" + (won ? " ghost" : "");
    $("next").parentNode.prepend(won ? $("next") : $("again"));
    if (tier >= 2) confetti(tier >= 3 ? 220 : 120);
  }

  function post(day, profit, attempt) {
    const name = ($("nick").value || "").trim().slice(0, 16);
    const body = JSON.stringify({ pid: PID, day, name, profit: Math.round(profit), attempt });
    let tries = 0;
    (function send() {
      fetch(API, { method: "POST", mode: "no-cors", headers: { "Content-Type": "text/plain;charset=utf-8" }, body })
        .catch(() => { if (++tries < 3) setTimeout(send, 1500 * tries); });
    })();
  }

  // ---------------- confetti ----------------
  function confetti(n) {
    const cv = $("confetti"), ctx = cv.getContext("2d"), dpr = window.devicePixelRatio || 1;
    cv.hidden = false;
    cv.width = innerWidth * dpr; cv.height = innerHeight * dpr;
    const cols = ["#ece8f4", "#c8bfdc", "#e2c48a", "#f2561d", "#6f86f2"];
    const ps = Array.from({ length: n }, () => ({
      x: innerWidth * (0.2 + Math.random() * 0.6), y: innerHeight * 0.32, vx: (Math.random() - 0.5) * 9, vy: -6 - Math.random() * 9,
      w: 5 + Math.random() * 6, h: 3 + Math.random() * 4, r: Math.random() * 6, vr: (Math.random() - 0.5) * 0.4, c: cols[(Math.random() * cols.length) | 0],
    }));
    const t0 = performance.now();
    (function frame(t) {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, innerWidth, innerHeight);
      ps.forEach(p => {
        p.vy += 0.28; p.vx *= 0.99; p.x += p.vx; p.y += p.vy; p.r += p.vr;
        ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r); ctx.fillStyle = p.c; ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h); ctx.restore();
      });
      if (t - t0 < 3200) requestAnimationFrame(frame); else { ctx.clearRect(0, 0, innerWidth, innerHeight); cv.hidden = true; }
    })(t0);
  }

  // ---------------- wiring ----------------
  $("start").addEventListener("click", () => { if (API) store.set("bfo_name", ($("nick").value || "").trim().slice(0, 16)); startBid(); });
  $("submit").addEventListener("click", submit);
  $("to-result").addEventListener("click", result);
  $("again").addEventListener("click", startBid);
  $("next").addEventListener("click", () => { round = (round + 1) % GAME.length; startBid(); });
  window.addEventListener("resize", () => {
    if ($("s-bid").classList.contains("on")) renderSky(Core.simulate(actions));
    if ($("s-result").classList.contains("on")) {
      const g = GAME[round], sim = Core.simulate(actions);
      Charts.priceChart($("res-chart"), { forecast: g.forecast, actual: g.actual, shade: sim.d.map((d, h) => d - sim.c[h]), height: 150 });
    }
  });
  intro();
})();
