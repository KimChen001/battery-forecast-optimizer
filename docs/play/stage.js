(function () {
  const $ = id => document.getElementById(id);
  const GAME = window.GAME, META = window.META, Y = window.YEAR, API = window.DEMO_API;
  const KEYS = ["baseline", "fc_rule", "fc_opt", "ceiling"];
  const LABELS = {
    baseline: "Yesterday's prices + rule of thumb",
    fc_rule: "Our forecast + rule of thumb",
    fc_opt: "Our forecast + optimizer",
    ceiling: "Perfect hindsight",
  };
  const LANE_COLOR = { baseline: "#5a5566", fc_rule: "#a29db0", fc_opt: "#bf9540", ceiling: "#ece8f4" };
  const rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const k$ = x => (x < 0 ? "−" : "") + "$" + Math.round(Math.abs(x) / 1000) + "k";
  let tab = "join";
  // ?demo=1 fills the class board with made-up players, to rehearse without phones
  const DEMO = new URLSearchParams(location.search).has("demo");
  const BOARD = !!API || DEMO;

  // ---------------- tabs and keys ----------------
  function setTab(t) {
    tab = t;
    document.querySelectorAll(".tabs button").forEach(b => b.classList.toggle("on", b.dataset.tab === t));
    ["join", "reveal", "any", "board"].forEach(x => ($("t-" + x).hidden = x !== t));
    if (t === "reveal") renderStep();
    if (t === "any") renderAny();
    if (t === "board") renderBoard(true);
  }
  document.querySelectorAll(".tabs button").forEach(b => b.addEventListener("click", () => setTab(b.dataset.tab)));
  document.addEventListener("keydown", e => {
    if (e.target.tagName === "INPUT") return;
    const fwd = ["ArrowRight", "PageDown", " ", "Enter"].includes(e.key), back = ["ArrowLeft", "PageUp"].includes(e.key);
    if (e.key === "1") setTab("join");
    else if (e.key === "2") setTab("reveal");
    else if (e.key === "3") setTab("any");
    else if (e.key === "4") setTab("board");
    else if (tab === "join" && fwd) { step = 0; setTab("reveal"); }
    else if (tab === "reveal" && fwd) next();
    else if (tab === "reveal" && back) prev();
    else if (tab === "any" && (e.key === "ArrowRight" || e.key === "ArrowLeft")) moveDay(e.key === "ArrowRight" ? 1 : -1);
    else return;
    e.preventDefault();
  });
  $("url").textContent = (window.DEMO_URL || location.href.replace(/stage\.html.*$/, "")).replace(/^https?:\/\//, "").replace(/\/$/, "");

  // ---------------- the race ----------------
  const STEPS = ["ready", "race", "split", "room", "year"];
  let day = 0, step = 0, hour = -1, raceToken = 0, isRunning = false, skipping = false, room = [];
  const cancel = () => { raceToken++; isRunning = false; };
  const dayChips = $("rv-days");
  GAME.forEach((g, i) => {
    const b = document.createElement("button");
    b.textContent = g.title;
    b.addEventListener("click", () => { day = i; step = 0; hour = -1; cancel(); renderStep(); });
    dayChips.appendChild(b);
  });

  function flows(g) { // hourly cash and running total for each strategy, settled at real prices
    const out = {};
    KEYS.forEach(k => {
      let cum = 0;
      const cash = g.plans[k].map((v, h) => g.actual[h] * v - Core.KAPPA * Math.abs(v));
      cash[23] += g.profits[k] - cash.reduce((a, b) => a + b, 0); // plans are stored to 0.1 MW; end on the backtest's exact profit
      out[k] = { cash, cum: cash.map(v => (cum += v)) };
    });
    return out;
  }

  function next() {
    if (STEPS[step] === "race" && isRunning && !skipping) { skipping = true; return; }
    if (STEPS[step] === "race" && hour < 23) return;
    if (step < STEPS.length - 1) { step++; renderStep(); }
  }
  function prev() {
    cancel();
    if (step === 0) { setTab("join"); return; }
    step--;
    if (STEPS[step] === "race") hour = 23;
    if (STEPS[step] === "ready") hour = -1;
    renderStep();
  }
  $("rv-next").addEventListener("click", next);
  $("rv-back").addEventListener("click", prev);

  function chartHeight(box, withPlan) {
    const avail = box.clientHeight || 360, fs = rem() * 0.85;
    return Math.max(120, (avail - 8 - fs * 2 - (withPlan ? 10 : 0)) / (withPlan ? 1.34 : 1));
  }

  function drawChart(g, upto, withPlan) {
    const box = $("rv-chart");
    Charts.priceChart(box, {
      forecast: g.forecast, actual: g.actual, upto, actualWidth: 3,
      plan: withPlan ? g.plans.fc_opt : undefined, planLabel: "Optimizer",
      height: chartHeight(box, withPlan), fontSize: rem() * 0.85,
      yFix: [Math.min(0, ...g.actual, ...g.forecast), Math.max(...g.actual, ...g.forecast) * 1.08],
    });
  }

  function lanesHTML(g) {
    return `<div class="side-title"><span class="mono">Four strategies, same day</span><span class="mono" id="lane-hour"></span></div>` +
      KEYS.map(k => `<div class="lane ${k === "fc_opt" ? "ours" : ""}" id="lane-${k}">
        <div class="lane-top"><span class="lane-name"><i style="background:${LANE_COLOR[k]}"></i>${LABELS[k]}<span class="lead-tag">Lead</span></span><span class="lane-cash" id="cash-${k}">$0</span></div>
        <div class="lane-track"><span class="zero" id="zero-${k}"></span><i id="bar-${k}" style="background:${LANE_COLOR[k]}"></i></div>
        <div class="strip" id="strip-${k}">${g.plans[k].map(v => `<i class="${v < -1 ? "c" : v > 1 ? "s" : ""} later"></i>`).join("")}</div>
      </div>`).join("");
  }

  function setLanes(g, F, h, animate) {
    let lo = 0, hi = g.profits.ceiling;
    KEYS.forEach(k => F[k].cum.forEach(v => { lo = Math.min(lo, v); hi = Math.max(hi, v); }));
    const pos = v => ((v - lo) / (hi - lo)) * 100;
    let lead = null, best = -Infinity;
    KEYS.forEach(k => {
      const v = h >= 0 ? F[k].cum[h] : 0, prevV = h > 0 ? F[k].cum[h - 1] : 0;
      const cash = $("cash-" + k);
      if (!cash) return;
      $("zero-" + k).style.left = pos(0) + "%";
      const a = pos(Math.min(0, v)), b = pos(Math.max(0, v));
      $("bar-" + k).style.left = a + "%";
      $("bar-" + k).style.width = Math.max(0, b - a) + "%";
      cash.classList.toggle("neg", v < -0.5);
      if (animate) countTo(cash, prevV, v, 300); else { cancelAnimationFrame(cash._raf); cash.textContent = Core.money(v); }
      [...$("strip-" + k).children].forEach((c, i) => c.classList.toggle("later", i > h));
      if (k !== "ceiling" && h >= 0) { if (v > best + 0.5) { best = v; lead = k; } else if (Math.abs(v - best) <= 0.5) lead = null; }
      if (animate && h >= 0 && Math.abs(F[k].cash[h]) >= 300) {
        const s = document.createElement("span");
        s.className = "pop " + (F[k].cash[h] > 0 ? "up" : "down");
        s.textContent = (F[k].cash[h] > 0 ? "+" : "−") + Core.money(Math.abs(F[k].cash[h]));
        $("lane-" + k).appendChild(s);
        setTimeout(() => s.remove(), 1000);
      }
    });
    KEYS.forEach(k => $("lane-" + k) && $("lane-" + k).classList.toggle("lead", k === lead));
    if ($("lane-hour")) $("lane-hour").textContent = h >= 0 ? `through ${Core.hourLabel(h + 1)}` : "";
  }

  function countTo(node, from, to, ms) {
    const t0 = performance.now();
    cancelAnimationFrame(node._raf);
    (function f(t) {
      const k = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - k, 3);
      node.textContent = Core.money(from + (to - from) * e);
      if (k < 1) node._raf = requestAnimationFrame(f);
    })(t0);
  }

  function setNow(g, h) {
    if (h < 0) { $("rv-now").textContent = "Ready"; $("rv-price").textContent = ""; return; }
    $("rv-now").textContent = h >= 23 && STEPS[step] !== "race" ? "Full day" : Core.rangeLabel(h, h);
    const spike = g.actual[h] > Math.max(...g.forecast) * 1.12;
    $("rv-price").textContent = Core.money(g.actual[h]) + "/MWh";
    $("rv-price").className = "now-price" + (spike ? " spike" : "");
  }

  async function runRace(g) {
    const token = ++raceToken, F = flows(g);
    isRunning = true;
    skipping = false;
    for (let h = hour + 1; h < 24; h++) {
      if (token !== raceToken) return;
      hour = h;
      const spike = g.actual[h] > Math.max(...g.forecast) * 1.12;
      drawChart(g, h, false);
      setNow(g, h);
      setLanes(g, F, h, !skipping);
      if (!skipping) await sleep(spike ? 1100 : 420);
    }
    if (token !== raceToken) return;
    isRunning = false;
    $("rv-hint").textContent = "→ to see what made the difference";
    drawChart(g, 23, false);
    setNow(g, 23);
    setLanes(g, F, 23, false);
  }

  function renderStep() {
    const g = GAME[day], P = g.profits, s = STEPS[step], F = flows(g);
    dayChips.querySelectorAll("button").forEach((b, i) => b.classList.toggle("on", i === day));
    $("rv-eyebrow").textContent = `Day-ahead auction · bids due 10 am the day before`;
    $("rv-title").textContent = g.label;
    $("rv-blurb").textContent = g.blurb;
    $("rv-dots").innerHTML = STEPS.map((_, i) => `<i class="${i === step ? "on" : ""}"></i>`).join("");
    $("rv-next").disabled = step === STEPS.length - 1;
    $("rv-hint").textContent = s === "ready" ? "→ to run the day, hour by hour" : s === "race" ? "→ to skip ahead" : "→ or clicker to advance · ← back";
    const side = $("rv-side");

    if (s === "ready" || s === "race") {
      side.innerHTML = lanesHTML(g);
      if (s === "ready") {
        hour = -1;
        drawChart(g, -1, false);
        setNow(g, -1);
        setLanes(g, F, -1, false);
      } else if (hour >= 23) {
        drawChart(g, 23, false); setNow(g, 23); setLanes(g, F, 23, false);
        $("rv-hint").textContent = "→ to see what made the difference";
      } else {
        runRace(g);
      }
      return;
    }
    cancel();
    hour = 23;
    drawChart(g, 23, s === "split");
    setNow(g, 23);
    if (s === "split") {
      const share = Math.round((P.fc_opt / P.ceiling) * 100);
      side.innerHTML = `<div class="hero">
        <div class="mono" style="color:var(--ink3)">Where the money came from</div>
        <div><div class="big">${share}%</div><div class="lbl">of the perfect-hindsight profit, from a forecast made the day before</div></div>
        <div class="row"><b${P.baseline < 0 ? ' class="neg"' : ""}>${Core.money(P.baseline)}</b><span>Copy yesterday's prices, rule of thumb${P.baseline < 0 ? ": <em>worse than doing nothing</em>" : ""}</span></div>
        <div class="row"><b class="volt">+${Core.money(P.fc_rule - P.baseline)}</b><span>Our forecast, same rule of thumb</span></div>
        <div class="row"><b class="volt">+${Core.money(P.fc_opt - P.fc_rule)}</b><span>Optimizer, same forecast: ${esc(Core.describe(g.plans.fc_opt).toLowerCase())}</span></div>
        <div class="row"><b>${Core.money(P.fc_opt)}</b><span>Our forecast + optimizer, out of ${Core.money(P.ceiling)} possible</span></div>
      </div>`;
    } else if (s === "room") {
      side.innerHTML = BOARD ? `<div class="hero"><div class="mono" style="color:var(--ink3)">The room vs. the optimizer</div><div id="room-box"></div></div>`
        : `<div class="hero"><div class="mono" style="color:var(--ink3)">Your turn</div>
           <div class="hands">Hands up if your phone shows more than <b>${Core.money(P.fc_opt)}</b>.</div>
           <div class="lbl">The optimizer used the same forecast you saw. It plans every day of the year like this, in under a second.</div></div>`;
      if (BOARD) renderRoom(g);
    } else if (s === "year") {
      const Yr = META.year;
      side.innerHTML = `<div class="mono" style="color:var(--ink3)">All 365 days of 2025, one battery</div><div class="yr">${["baseline", "fc_rule", "fc_opt", "ceiling"].map(key =>
        `<div class="yr-row ${key === "fc_opt" ? "ours" : ""}"><span>${LABELS[key]}</span><span class="v">${Core.moneyM(Yr[key])}</span><span class="t"><i data-w="${(Yr[key] / Yr.ceiling) * 100}"></i></span></div>`).join("")}</div>
        <div class="yr-note">A better forecast adds <b>${k$(Yr.fc_rule - Yr.baseline)}</b>. The optimizer adds <b>${k$(Yr.fc_opt - Yr.fc_rule)}</b> more. Together: <b>${(Math.round((Yr.fc_opt / Yr.ceiling) * 1000) / 10)}%</b> of perfect hindsight, every day of the year.</div>`;
      side.querySelectorAll(".yr-row i").forEach((i, n) => setTimeout(() => { i.style.width = i.dataset.w + "%"; }, 150 + n * 180));
    }
  }

  function renderRoom(g) {
    const box = $("room-box");
    if (!box) return;
    const P = g.profits, rows = firstTries(g.date);
    if (!rows.length) { box.innerHTML = `<div class="room-stats">Waiting for results from phones…</div>`; return; }
    const vals = [...rows.map(r => r.profit), P.baseline, P.ceiling];
    const lo = Math.min(0, ...vals), hi = Math.max(...vals), pos = v => ((v - lo) / (hi - lo)) * 100;
    const beatRule = rows.filter(r => r.profit > P.fc_rule).length, beatOpt = rows.filter(r => r.profit > P.fc_opt).length;
    const top = rows.slice().sort((a, b) => b.profit - a.profit).slice(0, 3);
    box.innerHTML = `<div class="hands"><b>${beatOpt}</b> of ${rows.length} beat the optimizer</div>` +
      `<div class="room-dots">${rows.map(r => `<i style="left:${pos(r.profit)}%"></i>`).join("")}</div>` +
      `<div class="room-stats"><b>${beatRule}</b> beat the rule of thumb · top: ${top.map(r => `${esc(r.name || "Anonymous")} <b>${Core.money(r.profit)}</b>`).join(" · ")}</div>`;
  }

  // ---------------- class board ----------------
  // Phones send every finished day; the board keeps each phone's first try since the last reset.
  const SINCE_KEY = "bfo_board_since";
  let since = 0;
  try { since = +localStorage.getItem(SINCE_KEY) || 0; } catch (e) { /* no storage: show everything */ }

  function firstTries(date) {
    const seen = new Set(), out = [];
    room.filter(r => r.day === date && r.ts >= since).sort((a, b) => a.ts - b.ts).forEach(r => {
      const key = r.pid || "n" + r.name + r.ts;
      if (seen.has(key)) return;
      seen.add(key);
      out.push(r);
    });
    return out;
  }

  function refreshRoom() {
    const players = new Set(room.filter(r => r.ts >= since).map(r => r.pid || r.name + r.ts)).size;
    $("room-count").hidden = false;
    $("room-count").textContent = `${players} player${players === 1 ? "" : "s"} in so far`;
    if (tab === "reveal" && STEPS[step] === "room") renderRoom(GAME[day]);
    if (tab === "board") renderBoard(false);
  }

  async function pollRoom() {
    try {
      const r = await fetch(API + "?since=" + since + "&t=" + Date.now());
      const j = await r.json();
      room = (j.rows || []).map(x => ({ ts: Number(x.ts) || 0, pid: String(x.pid || ""), day: String(x.day), name: String(x.name || ""),
        profit: Number(x.profit) || 0, attempt: Number(x.attempt) || 1 }));
      $("bd-hint").textContent = "Live · updates every 3 seconds · ties go to whoever finished first";
      refreshRoom();
    } catch (e) {
      $("bd-hint").textContent = "Can't reach the class board right now · showing the last results";
    }
  }
  if (API && !DEMO) { pollRoom(); setInterval(pollRoom, 3000); }
  if (DEMO) {
    const names = ["Peak Hunter", "Mia", "Grid Ghost", "Leo", "Sunny", "Watts Up", "Ana", "Volt Vibes", "Kai", "Night Owl",
      "Ravi", "Jo", "Battery Brain", "Noor", "Theo", "Lena", "Max", "Priya"];
    let n = 0;
    setInterval(() => {
      if (n >= names.length) return;
      const g = GAME[0], P = g.profits, u = Math.random();
      const v = u < 0.12 ? P.fc_opt * (1.02 + Math.random() * 0.12) : u < 0.3 ? -Math.random() * 3000 : P.fc_rule * (0.3 + Math.random() * 1.6);
      room.push({ ts: Date.now(), pid: "demo" + n, day: g.date, name: names[n], profit: Math.round(v), attempt: 1 });
      n++;
      refreshRoom();
    }, 1400);
    $("bd-hint").textContent = "Demo data · remove ?demo=1 from the address for the real class";
  }

  let bdDay = 0;
  GAME.forEach((g, i) => {
    const b = document.createElement("button");
    b.textContent = g.title;
    b.addEventListener("click", () => { bdDay = i; renderBoard(true); });
    $("bd-days").appendChild(b);
  });
  $("bd-reset").addEventListener("click", () => {
    if (!confirm("Start a fresh class board? Results so far stay in the sheet but leave the board.")) return;
    since = Date.now();
    try { localStorage.setItem(SINCE_KEY, String(since)); } catch (e) { /* this session only */ }
    renderBoard(true);
    refreshRoom();
  });

  function renderBoard(fresh) {
    const g = GAME[bdDay], P = g.profits, list = $("bd-list"), empty = $("bd-empty");
    $("bd-days").querySelectorAll("button").forEach((b, i) => b.classList.toggle("on", i === bdDay));
    $("bd-title").innerHTML = `${new Date(g.date + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })} · <em>${esc(g.title)}</em>`;
    const rows = firstTries(g.date);
    $("bd-n").textContent = rows.length;
    $("bd-opt").textContent = rows.filter(r => r.profit > P.fc_opt).length;
    $("bd-rule").textContent = rows.filter(r => r.profit > P.fc_rule).length;
    $("bd-optv").textContent = Core.money(P.fc_opt);
    $("bd-rulev").textContent = Core.money(P.fc_rule);
    if (!BOARD) $("bd-hint").textContent = "The class board is off: put the Apps Script web-app URL in config.js, or add ?demo=1 to rehearse";
    if (!rows.length) {
      list.innerHTML = "";
      list.hidden = true;
      empty.hidden = false;
      empty.innerHTML = BOARD ? "<b>Waiting for the first results</b><span>Scan the code, place your orders, watch the day play out.</span>"
        : "<b>Class board is off</b><span>Each phone still shows its own result.</span>";
      return;
    }
    list.hidden = false;
    empty.hidden = true;

    // everyone's first try, with the optimizer ranked among them
    const all = rows.map(r => ({ k: r.pid || r.name + r.ts, name: r.name || "Anonymous", v: r.profit, ts: r.ts }));
    all.push({ k: "_opt", name: "Optimizer", v: P.fc_opt, ts: -1, opt: true });
    all.sort((a, b) => b.v - a.v || a.ts - b.ts);
    all.forEach((e, i) => { e.rank = i + 1; });
    const rowH = rem() * 3.15 + 1, fit = Math.max(4, Math.floor((list.clientHeight || rowH * 9) / rowH));
    let shown = all.slice(0, fit);
    const opt = all.find(e => e.opt);
    if (!shown.includes(opt)) shown = all.slice(0, fit - 2).concat([{ gap: true }, opt]);

    const vals = all.map(e => e.v), lo = Math.min(0, ...vals), hi = Math.max(P.fc_opt, ...vals) * 1.04;
    const pos = v => ((v - lo) / (hi - lo)) * 100;
    const before = {};
    list.querySelectorAll(".bd-row").forEach(n => { before[n.dataset.k] = n.getBoundingClientRect().top; });
    list.innerHTML = shown.map(e => e.gap ? `<li class="bd-gap">···</li>` :
      `<li class="bd-row${e.opt ? " optr" : ""}${e.rank === 1 ? " top1" : ""}${!e.opt && e.v > P.fc_opt ? " won" : ""}" data-k="${esc(e.k)}">` +
      `<span class="rk">${e.rank}</span><span class="nm">${esc(e.name)}</span>` +
      `<span class="bar"><span class="zero" style="left:${pos(0)}%"></span><i style="left:${pos(Math.min(0, e.v))}%;width:${Math.max(0.6, pos(Math.max(0, e.v)) - pos(Math.min(0, e.v)))}%"></i>` +
      `<span class="opt" style="left:${pos(P.fc_opt)}%"></span></span>` +
      `<span class="v${e.v < -0.5 ? " neg" : ""}">${Core.money(e.v)}</span></li>`).join("");
    // slide rows from where they were, and flash newcomers
    list.querySelectorAll(".bd-row").forEach(n => {
      const was = before[n.dataset.k];
      if (was === undefined) { if (!fresh) n.classList.add("fresh"); return; }
      const dy = was - n.getBoundingClientRect().top;
      if (Math.abs(dy) < 1) return;
      n.style.transition = "none";
      n.style.transform = `translateY(${dy}px)`;
      requestAnimationFrame(() => requestAnimationFrame(() => { n.style.transition = "transform .7s cubic-bezier(.2,.8,.2,1)"; n.style.transform = ""; }));
    });
  }

  // ---------------- any day ----------------
  const PICKS = [["2025-02-20", "Cold snap"], ["2025-03-21", "Solar noon"], ["2025-07-30", "Summer peak"], ["2025-12-15", "Two peaks"]];
  let idx = Y.dates.indexOf("2025-12-15"), fc = null, edited = false, base = null;
  const picks = $("any-picks");
  PICKS.forEach(([d, t]) => {
    const b = document.createElement("button");
    b.textContent = t;
    b.dataset.d = d;
    b.addEventListener("click", () => loadDay(Y.dates.indexOf(d)));
    picks.appendChild(b);
  });

  function loadDay(i) {
    idx = Math.max(0, Math.min(Y.dates.length - 1, i));
    fc = Y.forecast[idx].slice();
    edited = false;
    const a = Y.actual[idx];
    base = { mae: Core.mae(fc, a), profit: Y.profits.fc_opt[idx],
      yFix: [Math.min(0, ...a, ...fc), Math.max(...a, ...fc) * 1.25 + 10] };
    renderAny();
  }
  function moveDay(d) { loadDay(idx + d); }
  $("any-prev").addEventListener("click", () => moveDay(-1));
  $("any-next").addEventListener("click", () => moveDay(1));
  $("any-date").addEventListener("change", e => { const i = Y.dates.indexOf(e.target.value); if (i >= 0) loadDay(i); });
  document.querySelectorAll(".presets button").forEach(b => b.addEventListener("click", () => {
    const a = Y.actual[idx], ours = Y.forecast[idx];
    if (b.dataset.p === "reset") { fc = ours.slice(); edited = false; }
    if (b.dataset.p === "shift") { fc = ours.map(v => v + 20); edited = true; }
    if (b.dataset.p === "yday") { fc = Y.yday[idx].slice(); edited = true; }
    if (b.dataset.p === "flat") { const mu = a.reduce((s, v) => s + v, 0) / 24; fc = new Array(24).fill(Math.round(mu * 10) / 10); edited = true; }
    renderAny();
  }));

  let raf = 0;
  function onEdit(h, price) {
    fc[h] = Math.round(Math.max(base.yFix[0], Math.min(base.yFix[1], price)) * 10) / 10;
    edited = true;
    if (!raf) raf = requestAnimationFrame(() => { raf = 0; renderAny(); });
  }

  function renderAny() {
    if (!fc) { loadDay(idx); return; }
    const a = Y.actual[idx], date = Y.dates[idx];
    const dt = new Date(date + "T12:00:00");
    $("any-day").textContent = dt.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" });
    $("any-date").value = date;
    picks.querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.d === date));
    const net = edited ? Core.optimize(fc) : Y.opt[idx];
    const profit = edited ? Core.profitNet(a, net) : base.profit;
    const mae = Core.mae(fc, a);
    const box = $("any-chart");
    Charts.priceChart(box, { forecast: fc, actual: a, plan: net, planLabel: "Plan", height: chartHeight(box, true),
      fontSize: rem() * 0.85, yFix: base.yFix, onEdit });

    $("k-mae").textContent = "$" + mae.toFixed(2);
    $("k-profit").textContent = Core.money(profit);
    const dm = mae - base.mae, dp = profit - base.profit;
    const md = $("k-mae-d"), pd = $("k-profit-d");
    md.className = "d " + (Math.abs(dm) < 0.005 ? "" : dm > 0 ? "up" : "down");
    md.textContent = Math.abs(dm) < 0.005 ? "per MWh, our forecast" : (dm > 0 ? "+" : "−") + "$" + Math.abs(dm).toFixed(2) + " vs. our forecast";
    pd.className = "d " + (Math.abs(dp) < 1 ? "" : dp > 0 ? "gain" : "loss");
    pd.textContent = Math.abs(dp) < 1 ? "at the real prices" : (dp > 0 ? "+" : "−") + Core.money(Math.abs(dp)) + " vs. our forecast";
    $("r-ours").textContent = Core.money(Y.profits.fc_opt[idx]);
    $("r-best").textContent = Core.money(Y.profits.ceiling[idx]);
    $("r-base").textContent = Core.money(Y.profits.baseline[idx]);

    let msg;
    const same = Math.abs(dp) <= Math.max(25, 0.01 * Math.abs(base.profit));
    if (!edited) msg = `Our forecast is off by $${mae.toFixed(2)}/MWh on average and still earns ${Math.round((base.profit / Y.profits.ceiling[idx]) * 100)}% of perfect hindsight.`;
    else if (dm > 0.5 && same) msg = "A bigger error, about the same profit. The hours keep their order, so the optimizer still picks the same hours.";
    else if (dm < -0.5 && dp < -25) msg = "A smaller error, yet less profit. What pays is ranking the hours right, not the average error.";
    else if (dp < -25) msg = `This forecast loses ${Core.money(-dp)} against ours: the optimizer now picks the wrong hours.`;
    else if (dp > 25) msg = `This forecast earns ${Core.money(dp)} more than ours on this day.`;
    else msg = "About the same profit as our forecast.";
    $("insight").textContent = msg;
  }

  window.addEventListener("resize", () => { if (tab === "reveal") { const s = STEPS[step]; if (s !== "race" || !isRunning) renderStep(); } if (tab === "any") renderAny(); });
  const t = new URLSearchParams(location.search).get("tab");
  if (t) setTab(t);
})();
