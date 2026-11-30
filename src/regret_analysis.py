"""Where the remaining profit is lost: regret (perfect-foresight profit minus realized profit) by day, month,
season and size of the day's opportunity, for the 2025 base-case backtest.

Reads results/backtest_daily_base.csv (written by backtest.py) and writes
results/regret_summary.csv, results/regret_by_month.csv, results/regret_by_season.csv,
results/regret_by_opportunity.csv.

Run: python src/regret_analysis.py
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def main():
    d = pd.read_csv(RES / "backtest_daily_base.csv", parse_dates=["date"])
    pf = d[(d.method == "milp") & (d.forecast == "perfect")].set_index("date")["profit"]

    rows = []
    for fc, method, label in [("naive", "smart_rule", "Rule of thumb, yesterday's prices"),
                              ("naive", "milp", "Optimizer, yesterday's prices"),
                              ("lgbm", "milp", "Optimizer, LightGBM"),
                              ("lasso", "milp", "Optimizer, LASSO"),
                              ("ensemble", "milp", "Optimizer, ensemble")]:
        x = d[(d.method == method) & (d.forecast == fc)].set_index("date")
        reg = (pf - x["profit"]).sort_values(ascending=False)
        n10 = int(round(len(reg) * 0.10))
        rows.append({"setup": label, "annual_regret": reg.sum(), "median_day": reg.median(),
                     "top10pct_days_share": reg.head(n10).sum() / reg.sum(),
                     "losing_days": int((x["profit"] < 0).sum())})
    pd.DataFrame(rows).to_csv(RES / "regret_summary.csv", index=False)

    e = d[(d.method == "milp") & (d.forecast == "ensemble")].set_index("date")
    t = pd.DataFrame({"perfect": pf, "ours": e["profit"], "spike_day": e["spike_day"]})
    t["regret"] = t["perfect"] - t["ours"]
    t["month"] = t.index.month
    t["season"] = t["month"].map({12: "Winter (Dec-Feb)", 1: "Winter (Dec-Feb)", 2: "Winter (Dec-Feb)",
                                  3: "Spring (Mar-May)", 4: "Spring (Mar-May)", 5: "Spring (Mar-May)",
                                  6: "Summer (Jun-Aug)", 7: "Summer (Jun-Aug)", 8: "Summer (Jun-Aug)",
                                  9: "Autumn (Sep-Nov)", 10: "Autumn (Sep-Nov)", 11: "Autumn (Sep-Nov)"})
    agg = dict(perfect=("perfect", "sum"), ours=("ours", "sum"), regret=("regret", "sum"))
    m = t.groupby("month").agg(**agg)
    m["capture"] = m["ours"] / m["perfect"]
    m.to_csv(RES / "regret_by_month.csv")
    s = t.groupby("season", sort=False).agg(**agg)
    s["capture"] = s["ours"] / s["perfect"]
    s.to_csv(RES / "regret_by_season.csv")

    t["opportunity_fifth"] = pd.qcut(t["perfect"], 5, labels=["1 (smallest)", "2", "3", "4", "5 (largest)"])
    o = t.groupby("opportunity_fifth", observed=True).agg(days=("regret", "size"), **agg,
                                                          losing_days=("ours", lambda v: int((v < 0).sum())))
    o["capture"] = o["ours"] / o["perfect"]
    o["regret_share"] = o["regret"] / o["regret"].sum()
    o.to_csv(RES / "regret_by_opportunity.csv")

    nov_mar = m.loc[[11, 12, 1, 2, 3], "regret"].sum() / m["regret"].sum()
    spike = t[t["spike_day"]]
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    print(s.round(3).to_string())
    print(o.round(3).to_string())
    print(f"Nov-Mar share of regret: {nov_mar:.1%}; spike days: {len(spike)}, "
          f"capture on spike days {spike['ours'].sum() / spike['perfect'].sum():.1%}, "
          f"share of perfect profit {spike['perfect'].sum() / t['perfect'].sum():.1%}")


if __name__ == "__main__":
    main()
