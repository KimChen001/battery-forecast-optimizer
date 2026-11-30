"""Figures for the final report (figures/report/*.png), in colour with one fixed colour per forecast.

Every figure is built from files in results/ or data/processed/, so it can be regenerated after a rerun.
Run: python src/report_figures.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES, OUT = ROOT / "results", ROOT / "figures" / "report"
OUT.mkdir(parents=True, exist_ok=True)

# one colour per forecast, used in every chart
COL = {"perfect": "#222222", "ensemble": "#1F77B4", "lgbm": "#2CA02C", "lasso": "#FF7F0E", "xgb": "#9467BD",
       "lstm": "#17BECF", "naive": "#8C8C8C"}
NAME = {"perfect": "Perfect hindsight", "ensemble": "Ensemble", "lgbm": "LightGBM", "lasso": "LASSO",
        "xgb": "XGBoost", "lstm": "LSTM", "naive": "Copy yesterday"}
RED, GREEN = "#D62728", "#2CA02C"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
HOURS = ["12am", "3am", "6am", "9am", "12pm", "3pm", "6pm", "9pm"]
plt.rcParams.update({"font.family": ["Calibri", "Arial", "DejaVu Sans"], "font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": "#808080", "axes.labelcolor": "#262626",
                     "xtick.color": "#404040", "ytick.color": "#404040", "savefig.dpi": 220, "savefig.bbox": "tight",
                     "axes.grid": True, "grid.color": "#E5E5E5", "grid.linewidth": 0.6, "axes.axisbelow": True,
                     "text.parse_math": False})


def save(fig, name):
    fig.savefig(OUT / name, facecolor="white")
    plt.close(fig)


def hourly():
    return pd.read_csv(ROOT / "data/processed/ercot_hb_north_hourly.csv")


def heat(ax, data, fmt=None, cmap="YlOrRd", vmin=None, vmax=None, fs=7, dark_text_on_light=True):
    ax.grid(False)
    im = ax.imshow(data.values, aspect="auto", cmap=cmap, vmin=vmin, vmax=vmax)
    if fmt:
        norm = im.norm
        for i in range(data.shape[0]):
            for j in range(data.shape[1]):
                v = data.values[i, j]
                if pd.notna(v):
                    r, g, b, _ = plt.get_cmap(cmap)(norm(v))
                    lum = 0.299 * r + 0.587 * g + 0.114 * b
                    ax.text(j, i, fmt.format(v), ha="center", va="center", fontsize=fs, color="#1F1F1F" if lum > 0.5 else "white")
    for s in ax.spines.values():
        s.set_visible(False)
    return im


def process():
    steps = ["1. Collect data\nknown by 10:00\nthe day before", "2. Forecast\ntomorrow’s 24\nhourly prices",
             "3. Optimizer plans\nwhen to charge\nand when to sell", "4. The plan is\npaid at the\nactual prices",
             "5. Compare with\nperfect hindsight\nand a simple rule"]
    fills = ["#DCEAF7", "#D5EFD5", "#1F77B4", "#FFE8CC", "#EADFF2"]
    fig, ax = plt.subplots(figsize=(6.5, 1.35))
    ax.set_xlim(0, 10); ax.set_ylim(0, 1); ax.axis("off")
    for i, s in enumerate(steps):
        x = 0.02 + i * 2.0
        ax.add_patch(plt.Rectangle((x, 0.06), 1.76, 0.88, facecolor=fills[i], edgecolor="#5A5A5A", lw=0.8))
        ax.text(x + 0.88, 0.5, s, ha="center", va="center", fontsize=8, linespacing=1.25, color="white" if i == 2 else "#1F1F1F")
        if i < 4:
            ax.annotate("", xy=(x + 2.0, 0.5), xytext=(x + 1.78, 0.5), arrowprops=dict(arrowstyle="->", color="#404040", lw=1))
    save(fig, "fig1_process.png")


def price_heatmap():
    h = hourly()
    y = h[h.date_local.str[:4] == "2025"].copy()
    y["month"] = pd.to_datetime(y.date_local).dt.month
    t = y.pivot_table(index="month", columns="he", values="price", aggfunc="mean")
    fig, ax = plt.subplots(figsize=(6.5, 2.6))
    im = heat(ax, t, cmap="YlOrRd")
    ax.set_yticks(range(12)); ax.set_yticklabels(MONTHS, fontsize=8)
    ax.set_xticks([0, 3, 6, 9, 12, 15, 18, 21]); ax.set_xticklabels(HOURS, fontsize=8); ax.set_xlabel("Hour of the day")
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02); cb.set_label("Average price ($/MWh)", fontsize=8); cb.ax.tick_params(labelsize=7)
    save(fig, "fig2_price_heatmap.png")


def monthly_price():
    h = hourly()
    h["month"] = pd.to_datetime(h.date_local).dt.to_period("M").dt.to_timestamp()
    m = h.groupby("month").price.mean()
    fig, ax = plt.subplots(figsize=(6.5, 2.3))
    for start, end, lab, col in (("2022-01-01", "2023-12-31", "Train: 2022–2023", "#EFEFEF"),
                                 ("2024-01-01", "2024-12-31", "Tune: 2024", "#FFE8CC"),
                                 ("2025-01-01", "2025-12-31", "Test: 2025", "#DCEAF7")):
        ax.axvspan(pd.Timestamp(start), pd.Timestamp(end), color=col, zorder=0)
        ax.text(pd.Timestamp(start) + (pd.Timestamp(end) - pd.Timestamp(start)) / 2, m.max() * 1.02, lab, ha="center", fontsize=8.5, color="#404040")
    ax.plot(m.index, m.values, color=RED, lw=1.7)
    ax.set_ylabel("Monthly average price ($/MWh)"); ax.set_ylim(0, m.max() * 1.12); ax.grid(axis="x", visible=False)
    save(fig, "fig3_monthly_price.png")


def price_distribution():
    h = hourly()
    spr = h.groupby("date_local").price.agg(lambda s: s.max() - s.min()).sort_values(ascending=False)
    n, tot = len(spr), spr.sum()
    groups = [("Top 5% of days", 0, int(n * .05)), ("Next 15%", int(n * .05), int(n * .20)), ("Next 30%", int(n * .20), int(n * .50)), ("Bottom 50%", int(n * .50), n)]
    share = [spr.iloc[a:b].sum() / tot * 100 for _, a, b in groups]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.5, 2.3), gridspec_kw={"width_ratios": [1.25, 1]})
    a1.hist(h.price.clip(lower=1), bins=np.logspace(0, np.log10(4300), 50), color="#1F77B4", edgecolor="white", lw=0.3)
    a1.set_xscale("log"); a1.set_xlabel("Hourly price ($/MWh, log scale; hours at or below $1 in the first bar)"); a1.set_ylabel("Hours")
    a1.set_xticks([1, 10, 100, 1000]); a1.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v:,.0f}"))
    a1.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    for v, lab in ((h.price.median(), "Median $26"), (h.price.quantile(.99), "99th percentile $320")):
        a1.axvline(v, color=RED, lw=1, ls="--"); a1.text(v * 1.12, a1.get_ylim()[1] * 0.9, lab, fontsize=7.5, color=RED)
    a1.set_title("(a) Distribution of hourly prices, 2022–2025", fontsize=9, loc="left")
    a2.barh(range(4), share, color=["#B2182B", "#EF8A62", "#FDDBC7", "#D1D1D1"], height=0.6, edgecolor="#808080", lw=0.4)
    a2.set_yticks(range(4)); a2.set_yticklabels([g[0] for g in groups], fontsize=8); a2.invert_yaxis(); a2.grid(axis="y", visible=False)
    for i, v in enumerate(share):
        a2.text(v + 1, i, f"{v:.0f}%", va="center", fontsize=8.5)
    a2.set_xlim(0, 60); a2.set_xlabel("Share of all daily price swings (%)")
    a2.set_title("(b) Where the daily price swings are", fontsize=9, loc="left")
    fig.tight_layout(w_pad=2)
    save(fig, "fig_price_distribution.png")


def accuracy():
    b = pd.read_csv(RES / "backtest_summary_base.csv")
    b = b[b.method == "milp"].set_index("forecast")
    h = hourly()
    mean25 = h[h.date_local.str[:4] == "2025"].price.abs().mean()
    keys = ["ensemble", "xgb", "lgbm", "lasso", "lstm", "naive"]
    mae = [b.loc[k, "MAE"] for k in keys]
    fig, ax = plt.subplots(figsize=(6.5, 2.3))
    ax.barh(range(6), mae, color=[COL[k] for k in keys], height=0.62)
    ax.set_yticks(range(6)); ax.set_yticklabels([NAME[k] for k in keys]); ax.invert_yaxis(); ax.grid(axis="y", visible=False)
    for i, x in enumerate(mae):
        ax.text(x + 0.12, i, f"${x:.2f}   ({x / mean25:.1%} of average price)", va="center", fontsize=9)
    ax.set_xlim(0, 17.5); ax.set_xlabel("Average error per hour, 2025 ($/MWh)")
    save(fig, "fig5_accuracy.png")


def mae_vs_profit():
    """Each forecast's 2025 error against its profit share: similar errors, different profits."""
    b = pd.read_csv(RES / "backtest_summary_base.csv")
    b = b[b.method == "milp"].set_index("forecast")
    pts = [("naive", "Copy yesterday", COL["naive"], (6, -3)), ("lstm", "LSTM", COL["lstm"], (6, -3)), ("lasso", "LASSO", COL["lasso"], (6, -3)),
           ("lgbm", "LightGBM", COL["lgbm"], (6, 2)), ("xgb", "XGBoost", COL["xgb"], (-48, -3)), ("ensemble", "Ensemble (ours)", COL["ensemble"], (7, 4)),
           ("avg4", None, "#9ECAE1", None), ("stack_ols", None, "#9ECAE1", None), ("stack_mae", None, "#9ECAE1", None), ("stack_profit", None, "#9ECAE1", None)]
    fig, ax = plt.subplots(figsize=(6.5, 2.5))
    for k, lab, c, off in pts:
        x, y = b.loc[k, "MAE"], b.loc[k, "capture_%"]
        ax.scatter(x, y, s=40 if lab else 30, color=c, zorder=3 if lab else 2, edgecolor="white", lw=0.6)
        if lab:
            ax.annotate(lab, (x, y), textcoords="offset points", xytext=off, fontsize=7.5, color="#262626")
    ax.text(8.32, 88.6, "Four other combinations\n(light blue)", fontsize=7.5, color="#3182BD")
    for a, z in (("xgb", "lgbm"), ("lgbm", "ensemble")):
        ax.annotate("", xy=(b.loc[z, "MAE"], b.loc[z, "capture_%"]), xytext=(b.loc[a, "MAE"], b.loc[a, "capture_%"]),
                    arrowprops=dict(arrowstyle="->", color=RED, lw=0.9, shrinkA=4, shrinkB=4))
    ax.text(10.05, 89.2, "Red arrows: forecasts whose accuracy cannot be\ntold apart, yet earn $61k and $83k more", fontsize=7.5, color=RED)
    ax.set_xlabel("Average error per hour, 2025 (MAE, $/MWh)"); ax.set_ylabel("Share of best possible\n2025 profit (%)")
    ax.set_xlim(8.3, 12.0); ax.set_ylim(81, 92)
    save(fig, "fig5_mae_vs_profit.png")


def error_heatmap():
    f = pd.read_csv(RES / "forecast_ensemble.csv")
    sch = pd.read_csv(RES / "schedules_base.csv")
    m = f.merge(sch[sch.forecast == "perfect"][["date", "he", "actual"]], on=["date", "he"])
    m["err"] = (m.pred - m.actual).abs(); m["month"] = pd.to_datetime(m.date).dt.month
    t = m.pivot_table(index="month", columns="he", values="err", aggfunc="mean")
    fig, ax = plt.subplots(figsize=(6.5, 2.6))
    im = heat(ax, t, cmap="magma_r", vmin=0, vmax=40)
    ax.set_yticks(range(12)); ax.set_yticklabels(MONTHS, fontsize=8)
    ax.set_xticks([0, 3, 6, 9, 12, 15, 18, 21]); ax.set_xticklabels(HOURS, fontsize=8); ax.set_xlabel("Hour of the day")
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02); cb.set_label("Average error ($/MWh)", fontsize=8); cb.ax.tick_params(labelsize=7)
    save(fig, "fig_error_heatmap.png")


def drivers():
    """Coefficient plot: effect on tomorrow's price with 95% intervals (OLS, Newey-West standard errors)."""
    e = pd.read_csv(RES / "ols_drivers_effects.csv")
    pick = {"all recent price levels 10% higher": "All recent prices 10% higher",
            "a warm day 1 C hotter (above 18.3 C)": "1 °C hotter (above 18.3 °C)",
            "same hour yesterday 10% dearer": "Same hour yesterday 10% higher",
            "a cool day 1 C colder (below 18.3 C)": "1 °C colder (below 18.3 °C)",
            "1,000 MW more load two and seven days earlier": "1,000 MW more load (2 and 7 days earlier)",
            "weekend day vs weekday": "Weekend instead of weekday",
            "federal holiday vs ordinary day": "Federal holiday instead of ordinary day"}
    e = e[e.scenario.isin(pick)].copy(); e["label"] = e.scenario.map(pick)
    e = e.set_index("label").loc[list(pick.values())]
    fig, ax = plt.subplots(figsize=(6.5, 2.5))
    for i, (lab, r) in enumerate(e.iterrows()):
        sig = r["p_value"] < 0.05
        c = (RED if r["price_change_%"] > 0 else "#1F77B4") if sig else "#9E9E9E"
        ax.plot([r["ci95_low_%"], r["ci95_high_%"]], [i, i], color=c, lw=2.2, solid_capstyle="round")
        ax.plot(r["price_change_%"], i, "o", color=c, ms=6)
        ax.text(max(r["ci95_high_%"], r["price_change_%"]) + 0.6, i, f"{r['price_change_%']:+.1f}%" + ("" if sig else "  (not significant)"), va="center", fontsize=8.5, color="#262626")
    ax.axvline(0, color="#606060", lw=0.9)
    ax.set_yticks(range(len(e))); ax.set_yticklabels(e.index, fontsize=8.5); ax.invert_yaxis(); ax.grid(axis="y", visible=False)
    ax.set_xlim(-14, 18); ax.set_xlabel("Change in tomorrow’s price (%), with 95% interval")
    save(fig, "fig4_drivers.png")


def ablation():
    # written by src/ablation_check.py: change in profit when a group is removed, with week-block 95% ranges
    e = pd.read_csv(RES / "ablation_check.csv").set_index("variant")
    rows = [("Without calendar", "Calendar (8 features)"), ("Without temperature forecast", "Temperature forecast (5)"),
            ("Without observed weather", "Observed weather (3)"), ("Without load", "Grid load (4)")]
    ph = e.loc["Without price history"]
    fig, ax = plt.subplots(figsize=(6.5, 2.4))
    for j, (yr, col, lab) in enumerate((("2024", "#9ECAE1", "2024 (tuning year: where a feature decision is made)"), ("2025", "#1F77B4", "2025 (test year)"))):
        y = np.arange(len(rows)) + (j - 0.5) * 0.36
        v = np.array([e.loc[k, f"change_{yr}"] for k, _ in rows]) / 1000
        lo = v - np.array([e.loc[k, f"ci_low_{yr}"] for k, _ in rows]) / 1000
        hi = np.array([e.loc[k, f"ci_high_{yr}"] for k, _ in rows]) / 1000 - v
        ax.barh(y, v, height=0.34, color=col, label=lab, xerr=[lo, hi], error_kw=dict(ecolor="#404040", lw=0.8, capsize=2))
        for yi, x, l_, h_ in zip(y, v, lo, hi):
            pos = x >= 0
            ax.text(x + h_ + 6 if pos else x - l_ - 6, yi, f"{'+' if pos else '−'}${abs(x):.0f}k", va="center", ha="left" if pos else "right", fontsize=7.5)
    ax.set_yticks(range(len(rows))); ax.set_yticklabels([l for _, l in rows], fontsize=8.5); ax.invert_yaxis(); ax.grid(axis="y", visible=False)
    ax.axvline(0, color="#808080", lw=0.8)
    ax.set_xlabel("Change in profit of LightGBM + optimizer when the group is removed ($ thousand, with 95% range)"); ax.set_xlim(-420, 190)
    ax.legend(frameon=False, fontsize=7.5, loc="lower left")
    ax.set_title(f"Removing price history (9 features) costs ${-ph.change_2024 / 1e6:.2f}M in 2024 and ${-ph.change_2025 / 1e6:.2f}M in 2025 (not shown)",
                 fontsize=8, loc="left", color="#404040")
    save(fig, "fig_ablation.png")


def profit_by_forecast():
    b = pd.read_csv(RES / "backtest_summary_base.csv").set_index(["forecast", "method"])["capture_%"]
    keys = ["perfect", "ensemble", "lgbm", "lasso", "xgb", "lstm", "naive"]
    opt = [b[(k, "milp")] for k in keys]; rule = [b[(k, "smart_rule")] for k in keys]
    fig, ax = plt.subplots(figsize=(6.5, 3.0))
    y = np.arange(len(keys))
    ax.barh(y - 0.2, opt, height=0.38, color=[COL[k] for k in keys], label="With the optimizer (solid)")
    ax.barh(y + 0.2, rule, height=0.38, color=[COL[k] for k in keys], alpha=0.35, hatch="////", edgecolor="white", label="With the rule of thumb (light, hatched)")
    for i, (a, r) in enumerate(zip(opt, rule)):
        ax.text(a + 0.8, i - 0.2, f"{a:.1f}%", va="center", fontsize=8.5)
        ax.text(r + 0.8, i + 0.2, f"{r:.1f}%", va="center", fontsize=8.5, color="#595959")
    ax.set_yticks(y); ax.set_yticklabels([NAME[k] for k in keys]); ax.invert_yaxis(); ax.grid(axis="y", visible=False)
    ax.set_xlim(0, 112); ax.set_xlabel("Share of the best possible 2025 profit ($3.37M), %")
    leg = ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=2, frameon=False, fontsize=8.5)
    for hnd in leg.legend_handles:
        hnd.set_facecolor("#6E6E6E")
    save(fig, "fig6_profit_by_forecast.png")


def upgrades():
    b = pd.read_csv(RES / "backtest_summary_base.csv").set_index(["forecast", "method"])["profit_total_$"] / 1e6
    # daily workflow order: forecast first (still with the rule of thumb), then the optimizer on top
    vals = [b[("naive", "smart_rule")], b[("ensemble", "smart_rule")], b[("ensemble", "milp")], b[("perfect", "milp")]]
    labs = ["Baseline:\nyesterday’s prices", "Our forecast\nmodel", "Our forecast model\n+ optimizer", "Ceiling: perfect\nhindsight + optimizer"]
    fig, ax = plt.subplots(figsize=(6.5, 2.9))
    bars = ax.bar(range(4), vals, color=["#8C8C8C", "#1F77B4", "#FF7F0E", "white"], edgecolor=["#8C8C8C", "#1F77B4", "#FF7F0E", "#222222"], width=0.55, linewidth=1.2)
    bars[3].set_hatch("///")
    for i, v in enumerate(vals):
        ax.text(i, v + 0.06, f"${v:.2f}M", ha="center", fontsize=10, fontweight="bold")
    for i, txt, c in ((0.5, f"+${(vals[1] - vals[0]) * 1000:.0f}k", "#1F77B4"), (1.5, f"+${(vals[2] - vals[1]) * 1000:.0f}k", "#FF7F0E"),
                      (2.5, f"${(vals[3] - vals[2]) * 1000:.0f}k\nout of reach", "#595959")):
        ax.text(i, (vals[int(i)] + vals[int(i) + 1]) / 2 + 0.55, txt, ha="center", fontsize=9.5, color=c, fontweight="bold")
    ax.set_xticks(range(4)); ax.set_xticklabels(labs, fontsize=9); ax.grid(axis="x", visible=False)
    ax.set_ylabel("2025 profit ($ million)"); ax.set_ylim(0, 4.3)
    save(fig, "fig7_upgrades.png")


def may7():
    sch = pd.read_csv(RES / "schedules_base.csv")
    act = sch[(sch.date == "2025-05-07") & (sch.forecast == "perfect")].sort_values("he")["actual"].values
    f = {k: pd.read_csv(RES / f"forecast_{k}.csv") for k in ("lasso", "naive")}
    las = f["lasso"][f["lasso"].date == "2025-05-07"].sort_values("he")["pred"].values
    nai = f["naive"][f["naive"].date == "2025-05-07"].sort_values("he")["pred"].values
    fig, ax = plt.subplots(figsize=(6.5, 2.5))
    ax.plot(range(24), act, color=COL["perfect"], lw=2.2, label="Actual price")
    ax.plot(range(24), las, color=COL["lasso"], lw=2, label="LASSO forecast (right hour, too low): 90% of the day’s maximum")
    ax.plot(range(24), nai, color=COL["naive"], lw=2, ls="--", label="Copy-yesterday forecast (an hour late): 73%")
    ax.set_xticks([0, 3, 6, 9, 12, 15, 18, 21]); ax.set_xticklabels(HOURS)
    ax.set_ylabel("Price ($/MWh)"); ax.set_ylim(0, 115)
    ax.legend(loc="upper left", frameon=False, fontsize=8)
    save(fig, "fig8_may7.png")


def rank_vs_error():
    d = pd.read_csv(RES / "backtest_daily_base.csv")
    pf = d[(d.method == "milp") & (d.forecast == "perfect")].set_index("date")["profit"]
    m = d[(d.method == "milp") & d.forecast.isin(["naive", "lasso", "lgbm", "xgb", "lstm", "ensemble"])].copy()
    m["pf"] = m.date.map(pf); m = m[m.pf >= 1000].copy(); m["lost"] = m.regret / m.pf * 100
    act = pd.read_csv(ROOT / "data/processed/features.csv", usecols=["date", "price", "split"])
    spread = act[act.split == "test"].groupby("date").price.agg(lambda s: s.max() - s.min())
    m["rel"] = m.mae / m.date.map(spread)
    # every panel runs from the worst tenth of forecast-days (left) to the best (right)
    panels = [("(a) Hour ranking", -m.spearman, "Blues", "Hour-ranking accuracy\n(1 = worst ranked tenth)"),
              ("(b) Error ÷ day’s price swing", m.rel, "Purples", "Error relative to the day’s\nprice swing (1 = largest)"),
              ("(c) Error in dollars (MAE)", m.mae, "Oranges", "Average error in $/MWh\n(1 = largest)")]
    fig, axes = plt.subplots(1, 3, figsize=(6.5, 2.3), sharey=True)
    for ax, (title, key, cmap, xl) in zip(axes, panels):
        v = m.groupby(pd.qcut(key, 10, labels=False)).lost.median().values[::-1]
        ax.bar(range(1, 11), v, color=plt.get_cmap(cmap)(np.linspace(0.95, 0.4, 10)), width=0.65)
        ax.set_title(title, fontsize=8.5, loc="left"); ax.set_xticks(range(1, 11)); ax.tick_params(axis="x", labelsize=7)
        ax.grid(axis="x", visible=False); ax.set_xlabel(xl, fontsize=7.5)
    axes[0].set_ylabel("Median share of the day’s\nmaximum profit lost (%)", fontsize=8)
    fig.tight_layout(w_pad=1.2)
    save(fig, "fig_rank_vs_error.png")


def capture_heatmap():
    d = pd.read_csv(RES / "backtest_daily_base.csv")
    d = d[d.method == "milp"].copy(); d["month"] = pd.to_datetime(d.date).dt.month
    t = d.pivot_table(index="month", columns="forecast", values="profit", aggfunc="sum")
    keys = ["ensemble", "lgbm", "lasso", "xgb", "lstm", "naive"]
    c = pd.DataFrame({NAME[k].replace(" (selected)", ""): t[k] / t["perfect"] * 100 for k in keys}).T
    c.columns = MONTHS
    fig, ax = plt.subplots(figsize=(6.5, 2.2))
    heat(ax, c, fmt="{:.0f}", cmap="RdYlGn", vmin=50, vmax=100, fs=7.5)
    ax.set_yticks(range(len(c))); ax.set_yticklabels(c.index, fontsize=8)
    ax.set_xticks(range(12)); ax.set_xticklabels(MONTHS, fontsize=8)
    save(fig, "fig_capture_heatmap.png")


def design_heatmap():
    st = pd.read_csv(RES / "sensitivity_table.csv")
    lab = {"Base: 2 h, RTE 90%, wear $5": "Base (2 h, 90%, $5 wear)", "RTE 85%": "Round trip 85%", "RTE 95%": "Round trip 95%",
           "Start/end at 50% charge": "Start and end half full", "Wear $0/MWh": "Wear cost $0", "Wear $10/MWh": "Wear cost $10", "Wear $20/MWh": "Wear cost $20"}
    keys = ["ensemble", "lgbm", "lasso", "xgb", "lstm", "naive"]
    t = pd.DataFrame({NAME[k].replace(" (selected)", ""): st[f"{k}_capture_%"].values for k in keys}, index=[lab.get(s, s) for s in st.scenario])
    w = pd.read_csv(ROOT / "robustness_hb_west/results/backtest_summary_base.csv")
    w = w[w.method == "milp"].set_index("forecast")["capture_%"]
    t.loc["West hub (base design)"] = [w["ensemble"], w["lgbm"], w["lasso"], np.nan, w["lstm"], w["naive"]]
    fig, ax = plt.subplots(figsize=(6.5, 3.0))
    heat(ax, t, fmt="{:.1f}", cmap="RdYlGn", vmin=60, vmax=95, fs=7.5)
    for i in range(len(t)):
        j = int(np.nanargmax(t.values[i])); ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False, edgecolor="#111111", lw=1.6))
    ax.set_yticks(range(len(t))); ax.set_yticklabels(t.index, fontsize=8)
    ax.set_xticks(range(6)); ax.set_xticklabels(t.columns, fontsize=8); ax.xaxis.tick_top()
    save(fig, "fig_design_heatmap.png")


def sensitivity_lines():
    st = pd.read_csv(RES / "sensitivity_table.csv").set_index("scenario")
    keys = [("ensemble", "-"), ("lgbm", "-"), ("lasso", "-"), ("naive", "--")]
    wear = [("Wear $0/MWh", 0), ("Base: 2 h, RTE 90%, wear $5", 5), ("Wear $10/MWh", 10), ("Wear $20/MWh", 20)]
    dur = [("1-hour battery", 1), ("Base: 2 h, RTE 90%, wear $5", 2), ("4-hour battery", 4)]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.5, 2.4))
    for k, ls in keys:
        for ax, grid in ((a1, wear), (a2, dur)):
            ax.plot([x for _, x in grid], [st.loc[s, "perfect_profit_$M"] * st.loc[s, f"{k}_capture_%"] / 100 for s, _ in grid],
                    color=COL[k], ls=ls, marker="o", ms=3.5, lw=1.6, label=NAME[k].replace(" (selected)", ""))
    for ax, grid in ((a1, wear), (a2, dur)):
        ax.plot([x for _, x in grid], [st.loc[s, "perfect_profit_$M"] for s, _ in grid], color=COL["perfect"], lw=1, ls="-.", label="Perfect hindsight")
    a1.set_xlabel("Wear cost ($ per MWh moved)"); a1.set_ylabel("2025 profit ($ million)"); a1.set_xticks([0, 5, 10, 20])
    a1.set_title("(a) Wear cost (2-hour battery)", fontsize=9, loc="left")
    a2.set_xlabel("Battery duration (hours of storage)"); a2.set_xticks([1, 2, 4])
    a2.set_title("(b) Battery duration ($5 wear)", fontsize=9, loc="left")
    a1.legend(fontsize=7, frameon=False, loc="upper right")
    fig.tight_layout(w_pad=2)
    save(fig, "fig_sensitivity.png")


if __name__ == "__main__":
    for old in ("fig2_hourly_profile.png", "fig9_monthly_capture.png"):
        (OUT / old).unlink(missing_ok=True)
    for f in (process, price_heatmap, monthly_price, price_distribution, accuracy, mae_vs_profit, error_heatmap, drivers, ablation,
              profit_by_forecast, upgrades, may7, rank_vs_error, capture_heatmap, design_heatmap, sensitivity_lines):
        f()
    print("wrote", sorted(p.name for p in OUT.glob("*.png")))
