"""Appendix figures and tables for the final report (figures/report/app_*.png, results/appendix_tables.json).

Run after report_figures.py:  python src/appendix_figures.py
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from report_figures import COL, NAME, MONTHS, HOURS, RED, heat, save, hourly

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
FCS = ["ensemble", "lgbm", "lasso", "xgb", "lstm", "naive"]


def actual_2025():
    sch = pd.read_csv(RES / "schedules_base.csv")
    return sch[sch.forecast == "perfect"][["date", "he", "actual"]]


def price_heatmaps_by_year(tables):
    h = hourly(); h["year"] = h.date_local.str[:4]; h["month"] = pd.to_datetime(h.date_local).dt.month
    fig, axes = plt.subplots(2, 2, figsize=(6.5, 4.4), sharex=True, sharey=True)
    for ax, yr in zip(axes.ravel(), ["2022", "2023", "2024", "2025"]):
        t = h[h.year == yr].pivot_table(index="month", columns="he", values="price", aggfunc="mean")
        im = heat(ax, t.clip(upper=150), cmap="YlOrRd", vmin=0, vmax=150)
        ax.set_title(f"{yr} (average ${h[h.year == yr].price.mean():.0f}/MWh)", fontsize=9, loc="left")
        ax.set_yticks(range(0, 12, 2)); ax.set_yticklabels(MONTHS[::2], fontsize=7)
        ax.set_xticks([0, 6, 12, 18]); ax.set_xticklabels(["12am", "6am", "12pm", "6pm"], fontsize=7)
    cb = fig.colorbar(im, ax=axes, fraction=0.025, pad=0.02); cb.set_label("Average price ($/MWh, capped at 150)", fontsize=8); cb.ax.tick_params(labelsize=7)
    save(fig, "app_price_heatmaps_by_year.png")
    rows = []
    for yr, g in h.groupby("year"):
        p = g.price
        rows.append([yr, f"{p.mean():.1f}", f"{p.median():.1f}", f"{p.std():.1f}", f"{p.quantile(.95):.0f}", f"{p.quantile(.99):.0f}",
                     f"{p.max():,.0f}", f"{int((p > 100).sum())}", f"{int((p > 1000).sum())}", f"{int((p < 0).sum())}"])
    tables["annual_stats"] = rows


def profiles_weekday():
    h = hourly(); h = h[h.date_local.str[:4] == "2025"].copy()
    d = pd.to_datetime(h.date_local); h["month"] = d.dt.month; h["wk"] = d.dt.dayofweek >= 5
    fig, axes = plt.subplots(1, 2, figsize=(6.5, 2.3), sharey=True)
    for ax, (lab, months) in zip(axes, (("(a) Summer (June–August)", [6, 7, 8]), ("(b) Winter (December–February)", [12, 1, 2]))):
        g = h[h.month.isin(months)]
        for wk, col, nm in ((False, "#1F77B4", "Weekday"), (True, "#FF7F0E", "Weekend")):
            p = g[g.wk == wk].groupby("he").price.mean()
            ax.plot(range(24), p.values, color=col, lw=1.8, label=nm)
        ax.set_title(lab, fontsize=9, loc="left"); ax.set_xticks([0, 6, 12, 18]); ax.set_xticklabels(["12am", "6am", "12pm", "6pm"])
    axes[0].set_ylabel("Average price, 2025 ($/MWh)"); axes[0].legend(frameon=False, fontsize=8)
    fig.tight_layout(w_pad=1.5)
    save(fig, "app_profiles_weekday.png")


def price_vs_temp_load():
    h = hourly().dropna(subset=["temp_obs", "load_ercot"])
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.5, 2.4), sharey=True)
    for ax, col, edges, xl, c in ((a1, "temp_obs", np.arange(-8, 44, 2), "Observed Dallas temperature (°C)", RED),
                                  (a2, "load_ercot", np.arange(30000, 86000, 3000), "ERCOT load (GW)", "#1F77B4")):
        b = pd.cut(h[col], edges)
        g = h.groupby(b, observed=True).price
        mid = np.array([iv.mid for iv in g.median().index])
        if col == "load_ercot":
            mid = mid / 1000
        q1, q2, q3 = g.quantile(.25).values, g.median().values, g.quantile(.75).values
        ax.fill_between(mid, q1, q3, color=c, alpha=0.2, lw=0)
        ax.plot(mid, q2, color=c, lw=1.8, marker="o", ms=2.5)
        ax.set_xlabel(xl)
    a1.set_ylabel("Hourly price ($/MWh)\nmedian and middle 50%"); a1.set_ylim(0, 160)
    a1.set_title("(a) Price vs temperature, 2022–2025", fontsize=9, loc="left"); a2.set_title("(b) Price vs grid load, 2022–2025", fontsize=9, loc="left")
    fig.tight_layout(w_pad=1.5)
    save(fig, "app_price_vs_temp_load.png")


def model_error_detail(tables):
    a = actual_2025()
    frames = []
    for k in FCS:
        f = pd.read_csv(RES / f"forecast_{k}.csv").merge(a, on=["date", "he"])
        f["err"] = (f.pred - f.actual).abs(); f["month"] = pd.to_datetime(f.date).dt.month; f["fc"] = k
        frames.append(f)
    m = pd.concat(frames)
    t = m.pivot_table(index="fc", columns="month", values="err", aggfunc="mean").loc[FCS]
    t.index = [NAME[k].replace(" (selected)", "") for k in FCS]; t.columns = MONTHS
    fig, ax = plt.subplots(figsize=(6.5, 2.2))
    heat(ax, t, fmt="{:.1f}", cmap="magma_r", vmin=0, vmax=25, fs=7.5)
    ax.set_yticks(range(6)); ax.set_yticklabels(t.index, fontsize=8); ax.set_xticks(range(12)); ax.set_xticklabels(MONTHS, fontsize=8)
    save(fig, "app_monthly_mae_models.png")
    fig, ax = plt.subplots(figsize=(6.5, 2.4))
    for k in FCS:
        p = m[m.fc == k].groupby("he").err.mean()
        ax.plot(range(24), p.values, color=COL[k], lw=1.7 if k == "ensemble" else 1.2, ls="--" if k == "naive" else "-", label=NAME[k].replace(" (selected)", ""))
    ax.set_xticks([0, 3, 6, 9, 12, 15, 18, 21]); ax.set_xticklabels(HOURS); ax.set_ylabel("Average error, 2025 ($/MWh)")
    ax.legend(frameon=False, fontsize=7.5, ncol=3, loc="upper left")
    save(fig, "app_hourly_mae_models.png")


def example_days(tables):
    d = pd.read_csv(RES / "backtest_daily_base.csv")
    pf = d[(d.method == "milp") & (d.forecast == "perfect")].set_index("date")["profit"]
    mo = pd.to_datetime(pf.index).month
    def median_day(months):
        s = pf[np.isin(mo, months)].sort_values()
        return s.index[len(s) // 2]
    days = [("(a) Typical summer day", median_day([7, 8])), ("(b) Typical winter day", median_day([1, 2]))]
    sch = pd.read_csv(RES / "schedules_base.csv")
    fig, axes = plt.subplots(2, 2, figsize=(6.5, 3.6), sharex=True, gridspec_kw={"height_ratios": [1.3, 1]})
    info = []
    for j, (lab, day) in enumerate(days):
        e = sch[(sch.date == day) & (sch.forecast == "ensemble")].sort_values("he")
        p = sch[(sch.date == day) & (sch.forecast == "perfect")].sort_values("he")
        ax = axes[0, j]
        ax.plot(range(24), e.actual.values, color=COL["perfect"], lw=1.8, label="Actual price")
        ax.plot(range(24), e.price_used.values, color=COL["ensemble"], lw=1.6, label="Ensemble forecast")
        ax.set_title(f"{lab}: {pd.Timestamp(day):%B %-d, %Y}" if False else f"{lab}: {pd.Timestamp(day).strftime('%b')} {pd.Timestamp(day).day}, 2025", fontsize=9, loc="left")
        ax2 = axes[1, j]
        net_e = (e.discharge - e.charge).values; net_p = (p.discharge - p.charge).values
        ax2.bar(np.arange(24) - 0.2, net_e, width=0.4, color=COL["ensemble"], label="Plan from forecast")
        ax2.bar(np.arange(24) + 0.2, net_p, width=0.4, color="#BDBDBD", label="Best possible plan")
        ax2.axhline(0, color="#606060", lw=0.7); ax2.set_xticks([0, 6, 12, 18]); ax2.set_xticklabels(["12am", "6am", "12pm", "6pm"])
        de = d[(d.date == day) & (d.method == "milp")].set_index("forecast")["profit"]
        info.append([lab.split(") ")[1], day, f"${de['ensemble']:,.0f}", f"${de['perfect']:,.0f}", f"{de['ensemble'] / de['perfect']:.0%}"])
    axes[0, 0].set_ylabel("Price ($/MWh)"); axes[1, 0].set_ylabel("MW (+ sell, − buy)")
    axes[0, 0].legend(frameon=False, fontsize=7.5); axes[1, 0].legend(frameon=False, fontsize=7.5, loc="lower left")
    fig.tight_layout(h_pad=0.8, w_pad=1.5)
    save(fig, "app_example_days.png")
    tables["example_days"] = info


def tornado(tables):
    st = pd.read_csv(RES / "sensitivity_table.csv").set_index("scenario")
    prof = lambda s: st.loc[s, "perfect_profit_$M"] * st.loc[s, "ensemble_capture_%"] / 100
    base = prof("Base: 2 h, RTE 90%, wear $5")
    items = [("Battery duration: 1 h / 4 h (base 2 h)", "1-hour battery", "4-hour battery"),
             ("Wear cost: $10 / $0 per MWh (base $5)", "Wear $10/MWh", "Wear $0/MWh"),
             ("Round-trip efficiency: 85% / 95% (base 90%)", "RTE 85%", "RTE 95%"),
             ("Start and end the day half full (base empty)", "Start/end at 50% charge", None)]
    fig, ax = plt.subplots(figsize=(6.5, 2.2))
    rows = []
    for i, (lab, lo, hi) in enumerate(items):
        dl = prof(lo) - base
        ax.barh(i, dl, color=RED, height=0.55)
        ax.text(dl - 0.03, i, f"{dl:+.2f}", ha="right", va="center", fontsize=8)
        dh = None
        if hi:
            dh = prof(hi) - base
            ax.barh(i, dh, color="#2CA02C", height=0.55)
            ax.text(dh + 0.03, i, f"{dh:+.2f}", ha="left", va="center", fontsize=8)
        rows.append([lab, f"${prof(lo):.2f}M", f"${prof(hi):.2f}M" if hi else "–"])
    ax.axvline(0, color="#404040", lw=1)
    ax.set_yticks(range(len(items))); ax.set_yticklabels([x[0] for x in items], fontsize=8); ax.invert_yaxis(); ax.grid(axis="y", visible=False)
    ax.set_xlim(-1.75, 1.45); ax.set_xlabel(f"Change in 2025 profit of our system vs the base case (${base:.2f}M), $ million")
    save(fig, "app_tornado.png")
    tables["tornado"] = rows


def cumulative_profit():
    d = pd.read_csv(RES / "backtest_daily_base.csv", parse_dates=["date"]).sort_values("date")
    fig, ax = plt.subplots(figsize=(6.5, 2.5))
    for fc, meth, lab, col, ls in (("perfect", "milp", "Perfect hindsight", COL["perfect"], "-"), ("ensemble", "milp", "Ensemble + optimizer", COL["ensemble"], "-"),
                                   ("naive", "milp", "Copy yesterday + optimizer", COL["naive"], "-"), ("naive", "smart_rule", "Copy yesterday + rule of thumb", COL["naive"], "--")):
        g = d[(d.forecast == fc) & (d.method == meth)]
        ax.plot(g.date, g.profit.cumsum() / 1e6, color=col, lw=1.7, ls=ls, label=lab)
    ax.set_ylabel("Cumulative 2025 profit ($ million)"); ax.legend(frameon=False, fontsize=8)
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b"))
    save(fig, "app_cumulative_profit.png")


def regret_tables(tables):
    d = pd.read_csv(RES / "backtest_daily_base.csv", parse_dates=["date"])
    pf = d[(d.method == "milp") & (d.forecast == "perfect")].set_index("date")["profit"]
    e = d[(d.method == "milp") & (d.forecast == "ensemble")].set_index("date")
    t = pd.DataFrame({"pf": pf, "ours": e["profit"], "mae": e["mae"], "rank": e["spearman"]}); t["regret"] = t.pf - t.ours
    m = pd.read_csv(RES / "regret_by_month.csv")
    tables["regret_month"] = [[MONTHS[int(r.month) - 1], f"${r.perfect:,.0f}", f"${r.ours:,.0f}", f"${r.regret:,.0f}", f"{r.capture:.1%}"] for r in m.itertuples()]
    wd = t.groupby(t.index.dayofweek).agg(days=("regret", "size"), pf=("pf", "sum"), ours=("ours", "sum"), regret=("regret", "sum"))
    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    tables["regret_weekday"] = [[names[i], f"{int(r.days)}", f"${r.regret:,.0f}", f"{r.ours / r.pf:.1%}"] for i, r in wd.iterrows()]
    top = t.sort_values("regret", ascending=False).head(10)
    tables["regret_top"] = [[i.strftime("%a %b %d"), f"${r.pf:,.0f}", (f"${r.ours:,.0f}" if r.ours >= 0 else f"−${-r.ours:,.0f}"), f"${r.regret:,.0f}", f"{r.mae:.1f}", f"{r['rank']:.2f}"] for i, r in top.iterrows()]
    tables["regret_top_share"] = f"{top.regret.sum() / t.regret.sum():.1%}"


def sensitivity_table(tables):
    st = pd.read_csv(RES / "sensitivity_table.csv")
    rows = []
    for _, rr in st.iterrows():
        rows.append([rr["scenario"].replace("Base: 2 h, RTE 90%, wear $5", "Base (2 h, 90%, $5 wear)").replace("RTE", "Round trip"),
                     f"{rr['perfect_profit_$M']:.2f}"] + [f"{rr[k]:.1f}" for k in ["ensemble_capture_%", "lgbm_capture_%", "lasso_capture_%", "xgb_capture_%", "lstm_capture_%", "naive_capture_%", "avg4_capture_%", "stack_ols_capture_%"]])
    tables["sensitivity"] = rows


if __name__ == "__main__":
    tables = {}
    price_heatmaps_by_year(tables); profiles_weekday(); price_vs_temp_load(); model_error_detail(tables)
    example_days(tables); tornado(tables); cumulative_profit(); regret_tables(tables); sensitivity_table(tables)
    (RES / "appendix_tables.json").write_text(json.dumps(tables, indent=1), encoding="utf-8")
    print(json.dumps(tables, indent=0)[:3000])
