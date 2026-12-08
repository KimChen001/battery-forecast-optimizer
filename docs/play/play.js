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
    $("intro-lede").innerHTML = `It is <b>${dayBefore(g)}</b>, and you run a big battery. Orders for tomorrow's auction are due at 10 am: buy power when it is cheap, sell it when it is dear.`;
    // worked example: buy in the cheapest hour before the dearest one, sell in the dearest
    const F = g.forecast, hi = F.indexOf(Math.max(...F));
    let lo = 0;
    for (let h = 1; h < hi; h++) if (F[h] < F[lo]) lo = h;
    const ex = new Array(24).fill(0);
    ex[lo] = 1; ex[hi] = 2;
    const sim = Core.simulate(ex);
    $("ex-h1").textContent = Core.hourLabel(lo); $("ex-p1").textContent = Core.money(F[lo]);
    $("ex-m1").textContent = `you pay ${Core.money(F[lo] * sim.c[lo])}`;
    $("ex-s1").style.height = (sim.soc[lo] / Core.EMAX) * 100 + "%";
    $("ex-h2").textContent = Core.hourLabel(hi); $("ex-p2").textContent = Core.money(F[hi]);
    $("ex-m2").textContent = `you earn ${Core.money(F[hi] * sim.d[hi])}`;
    $("ex-wait").textContent = hi - lo > 1 ? `battery holds the power for ${hi - lo} hours` : "";
    $("ex-profit").textContent = "+" + Core.money(Core.profit(F, sim.c, sim.d));
    if (API) { $("nick-wrap").hidden = false; $("fine").textContent = "Only your name and profit go to the class board"; }
    if (BID_SECONDS) $("fine").textContent = `Auction closes in ${BID_SECONDS} seconds · real ERCOT North hub prices, 2025`;
  }

  // ---------------- orders ----------------
  function startBid() {
    const g = GAME[round];
    actions = new Array(24).fill(0);
    submitted = false;
    tries[g.date] = (tries[g.date] || 0) + 1;
    $("bid-round").textContent = `Day ${round + 1} of ${GAME.length} · ${g.title}` + (tries[g.date] > 1 ? ` · try ${tries[g.date]}` : "");
    $("bid-day").textContent = `Orders for ${shortDay(g)}`;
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
      li.innerHTML =
        `<span class="hr">${Core.hourLabel(h)}</span>` +
        `<span class="px"><i class="depth" style="width:${Math.max(3, (Math.max(0, p) / hi) * 100).toFixed(1)}%"></i>` +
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
      $("timer-arc").setAttribute("stroke", left <= 10 ? "#ee7430" : "#d4ff3a");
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
      ? `Your battery is empty at ${Core.hourLabel(h)}. Buy power in an earlier hour first.`
      : `Your battery is already full at ${Core.hourLabel(h)}. Sell in an earlier hour first.`;
    clearTimeout(warnTimer);
    warnTimer = setTimeout(update, 2600);
  }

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
      else if (a === 1) { m.textContent = `you pay ${Core.money(p * sim.c[h])}` + (sim.c[h] < 99 ? ` · ${Math.round(sim.c[h])} MW, then full` : ""); m.classList.add("c"); }
      else if (a === 2 || sim.d[h] > 0.5) {
        const gain = sim.d[h] * (p - K) - avg * (sim.d[h] / E);
        m.innerHTML = (a === 2 ? "you earn " : "leftover sold: ") + Core.money(p * sim.d[h]) +
          ` · <b class="${gain >= 0 ? "up" : "down"}">${gain >= 0 ? "profit +" : "loss "}${Core.money(gain)}</b>`;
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
    const share = target > 0 ? v / target : 0, bar = $("tg-bar"), pct = $("tg-pct");
    bar.style.width = Math.max(0, Math.min(1, share)) * 100 + "%";
    bar.classList.toggle("full", share >= 0.999);
    pct.className = "mono" + (v < -0.5 ? " neg" : "");
    pct.textContent = !nc && !ns ? "$0 if you do nothing" : v < -0.5 ? "losing money" : share >= 0.999 ? "matches our plan" : `${Math.round(share * 100)}% of target`;
    const hint = $("hint");
    hint.className = "hint";
    if (!nc && !ns) hint.textContent = "Tap Buy in cheap hours to charge your battery. Then Sell in pricier hours later in the day.";
    else if (sim.flag.includes("empty") || sim.flag.includes("full")) { hint.textContent = "Striped orders do nothing. Change the hours before them, or cancel them."; hint.classList.add("warn"); }
    else if (!ns) hint.textContent = "Battery charged. Green prices are hours where selling makes money; the rest would lose it.";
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
    $("race-day").textContent = g.label;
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
    if (API) post(g.date, y);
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
    $("strips").innerHTML = `<span class="mono">You</span>${strip(net)}<span class="mono">Ours</span>${strip(g.plans.fc_opt)}` +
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
    $("year-note").textContent = `A better forecast adds ${k(Y.fc_rule - Y.baseline)}. Planning the hours with our model adds ${k(Y.fc_opt - Y.fc_rule)} more: ${Math.round((Y.fc_opt / Y.ceiling) * 1000) / 10}% of perfect hindsight, every day of 2025.`;

    const nxt = (round + 1) % GAME.length;
    $("next").innerHTML = (nxt === 0 ? `Back to day 1: ${GAME[0].title}` : `Next day: ${GAME[nxt].title}`) + ' <span class="arrow">→</span>';
    const won = you > P.fc_opt; // after a win, moving on is the natural next step; otherwise trying again is
    $("next").className = "btn " + (won ? "primary" : "ghost");
    $("again").className = "btn " + (won ? "ghost" : "primary");
    $("next").parentNode.prepend(won ? $("next") : $("again"));
    if (tier >= 2) confetti(tier >= 3 ? 220 : 120);
  }

  function post(day, profit) {
    const name = ($("nick").value || "").trim().slice(0, 16);
    const body = JSON.stringify({ day, name, profit: Math.round(profit) });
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
    const cols = ["#d4ff3a", "#1aa7dd", "#ee7430", "#9479f2", "#ffffff"];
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
  $("start").addEventListener("click", startBid);
  $("submit").addEventListener("click", submit);
  $("to-result").addEventListener("click", result);
  $("again").addEventListener("click", startBid);
  $("next").addEventListener("click", () => { round = (round + 1) % GAME.length; startBid(); });
  window.addEventListener("resize", () => {
    if ($("s-result").classList.contains("on")) {
      const g = GAME[round], sim = Core.simulate(actions);
      Charts.priceChart($("res-chart"), { forecast: g.forecast, actual: g.actual, shade: sim.d.map((d, h) => d - sim.c[h]), height: 150 });
    }
  });
  intro();
})();
