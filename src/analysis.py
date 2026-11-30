"""Sensitivity table, statistical tests, and the forecast-error vs profit analysis.

Reads the backtest outputs in results/ and writes:
  results/sensitivity_table.csv   capture % by forecast for each battery scenario
  results/stat_tests.csv          Diebold-Mariano (forecast error) and block-bootstrap
                                  (annual profit) comparisons between model pairs
  results/error_vs_profit.csv     how well MAE vs rank accuracy explain daily regret

Usage: python -P src/analysis.py <project_root>
"""

import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm, spearmanr

SCENARIOS = [("base", "Base: 2 h, RTE 90%, wear $5"), ("dur1h", "1-hour battery"),
             ("dur4h", "4-hour battery"), ("rte85", "RTE 85%"), ("rte95", "RTE 95%"),
             ("kappa0", "Wear $0/MWh"), ("kappa10", "Wear $10/MWh"), ("kappa20", "Wear $20/MWh"),
             ("soc50", "Start/end at 50% charge")]
MODELS = ["ensemble", "lgbm", "lasso", "xgb", "lstm", "naive"]
COMBOS = ["avg4", "stack_ols", "stack_mae", "stack_profit"]   # from combine_forecasts.py
PAIRS = [("lasso", "naive"), ("lgbm", "naive"), ("lgbm", "lasso"), ("xgb", "lgbm"),
         ("lstm", "lgbm"), ("ensemble", "lgbm"),
         ("avg4", "ensemble"), ("stack_ols", "ensemble"), ("stack_mae", "ensemble"),
         ("stack_profit", "ensemble"),
         # LightGBM is the single model 2024 validation would pick (best 2024 MAE and capture);
         # the ensemble is the 2025 winner, so the combinations are compared with both
         ("avg4", "lgbm"), ("stack_ols", "lgbm"), ("stack_mae", "lgbm"), ("stack_profit", "lgbm")]


def dm_test(loss_a, loss_b, lag=7):
    """Diebold-Mariano test on daily losses with a Newey-West variance (weekly lag)."""
    d = np.asarray(loss_a) - np.asarray(loss_b)
    n, dbar = len(d), d.mean()
    dc = d - dbar
    lrv = dc @ dc / n
    for k in range(1, lag + 1):
        lrv += 2 * (1 - k / (lag + 1)) * (dc[k:] @ dc[:-k]) / n
    stat = dbar / np.sqrt(lrv / n)
    return stat, 2 * (1 - norm.cdf(abs(stat)))


def block_bootstrap_sum(diff, block=7, reps=5000, seed=0):
    """Moving-block bootstrap of the annual total of a daily difference."""
    rng = np.random.default_rng(seed)
    diff = np.asarray(diff)
    n = len(diff)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=(reps, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)).reshape(reps, -1)[:, :n]
    return diff[idx].sum(axis=1)


def main(root):
    res = os.path.join(root, "results")

    # ---- sensitivity ----
    rows = []
    for tag, label in SCENARIOS:
        s = pd.read_csv(os.path.join(res, f"backtest_summary_{tag}.csv"))
        s = s[s["method"] == "milp"].set_index("forecast")
        row = {"scenario": label, "perfect_profit_$M": s.loc["perfect", "profit_total_$"] / 1e6}
        row.update({f"{m}_capture_%": s.loc[m, "capture_%"] for m in MODELS + [c for c in COMBOS if c in s.index]})
        best = max(MODELS, key=lambda m: s.loc[m, "capture_%"])  # best of the six original forecasts
        row["best_model"] = best
        allm = MODELS + [c for c in COMBOS if c in s.index]
        row["best_incl_combinations"] = max(allm, key=lambda m: s.loc[m, "capture_%"])
        rows.append(row)
    sens = pd.DataFrame(rows)
    sens.to_csv(os.path.join(res, "sensitivity_table.csv"), index=False)
    print("Sensitivity (MILP capture % of perfect foresight):")
    print(sens.round(1).to_string(index=False))

    # ---- statistical tests (base scenario) ----
    daily = pd.read_csv(os.path.join(res, "backtest_daily_base.csv"), parse_dates=["date"])
    milp = daily[daily["method"] == "milp"]
    mae = milp.pivot(index="date", columns="forecast", values="mae")
    prof = milp.pivot(index="date", columns="forecast", values="profit")
    tests = []
    for a, b in [p for p in PAIRS if p[0] in mae.columns and p[1] in mae.columns]:
        stat, p = dm_test(mae[a], mae[b])
        boot = block_bootstrap_sum(prof[a] - prof[b])
        tests.append({"model_A": a, "model_B": b,
                      "MAE_A": mae[a].mean(), "MAE_B": mae[b].mean(),
                      "DM_stat (neg = A more accurate)": stat, "DM_p": p,
                      "profit_A_minus_B_$": (prof[a] - prof[b]).sum(),
                      "CI95_low_$": np.percentile(boot, 2.5),
                      "CI95_high_$": np.percentile(boot, 97.5),
                      "share_boot_<=0": (boot <= 0).mean()})
    tests = pd.DataFrame(tests)
    tests.to_csv(os.path.join(res, "stat_tests.csv"), index=False)
    print("\nModel comparisons (2025):")
    print(tests.round(3).to_string(index=False))

    # ---- does accuracy or ranking explain profit? ----
    pf = prof["perfect"]
    d = milp[milp["forecast"].isin(MODELS)].copy()  # the six forecasts; combinations are derived from them
    d["pf"] = d["date"].map(pf)
    d = d[d["pf"] >= 1000]  # skip near-flat days where regret % is unstable
    d["regret_pct"] = 100 * d["regret"] / d["pf"]
    # daily MAPE on hours priced at $10 or more: plain MAPE is infinite at the 2025 hours that
    # clear at exactly $0 and is dominated by the few hours just above $0
    feats = pd.read_csv(os.path.join(root, "data", "processed", "features.csv"), parse_dates=["date"])
    act = feats.loc[feats["split"] == "test", ["date", "he", "price"]]
    mape_days = []
    for m in MODELS:
        f = act.merge(pd.read_csv(os.path.join(res, f"forecast_{m}.csv"), parse_dates=["date"]),
                      on=["date", "he"])
        f = f[f["price"] >= 10]
        ape = ((f["pred"] - f["price"]).abs() / f["price"]).groupby(f["date"]).mean()
        g = act.merge(pd.read_csv(os.path.join(res, f"forecast_{m}.csv"), parse_dates=["date"]),
                      on=["date", "he"]).groupby("date")
        wmape = g.apply(lambda x: (x["pred"] - x["price"]).abs().sum() / x["price"].abs().sum())
        mape_days.append(pd.DataFrame({"date": ape.index, "forecast": m, "mape_ge10": ape.values,
                                       "wmape": wmape.reindex(ape.index).values}))
    d = d.merge(pd.concat(mape_days), on=["date", "forecast"], how="left")
    rho_mae = spearmanr(d["mae"], d["regret_pct"]).statistic
    rho_mape = spearmanr(d["mape_ge10"], d["regret_pct"], nan_policy="omit").statistic
    rho_wmape = spearmanr(d["wmape"], d["regret_pct"], nan_policy="omit").statistic
    rho_rank = spearmanr(d["spearman"], d["regret_pct"]).statistic
    rho_peak = spearmanr(d["peak_hit"] + d["trough_hit"], d["regret_pct"]).statistic
    summ = pd.read_csv(os.path.join(res, "backtest_summary_base.csv"))
    summ = summ[(summ["method"] == "milp") & (summ["forecast"].isin(MODELS))]
    model_rho_mae = spearmanr(summ["MAE"], summ["capture_%"]).statistic
    model_rho_rank = spearmanr(summ["spearman"], summ["capture_%"]).statistic
    evp = pd.DataFrame([
        {"level": "day (all models pooled)", "metric": "daily MAE", "rank_corr_with_regret_%": rho_mae},
        {"level": "day (all models pooled)", "metric": "daily Spearman (hour ranking)", "rank_corr_with_regret_%": rho_rank},
        {"level": "day (all models pooled)", "metric": "peak + trough hits", "rank_corr_with_regret_%": rho_peak},
        {"level": "model (6 forecasts)", "metric": "MAE vs capture %", "rank_corr_with_regret_%": model_rho_mae},
        {"level": "model (6 forecasts)", "metric": "Spearman vs capture %", "rank_corr_with_regret_%": model_rho_rank},
        {"level": "day (all models pooled)", "metric": "daily MAPE (hours >= $10)", "rank_corr_with_regret_%": rho_mape},
        {"level": "day (all models pooled)", "metric": "daily wMAPE (error / that day's price)", "rank_corr_with_regret_%": rho_wmape},
    ])
    evp.to_csv(os.path.join(res, "error_vs_profit.csv"), index=False)

    # ---- ERCOT's RTC+B market redesign went live on 2025-12-05: does it move the results? ----
    cut = pd.Timestamp("2025-12-05")
    before, after = prof.index < cut, prof.index >= cut
    rt = pd.DataFrame([{
        "forecast": m,
        "capture_all_%": 100 * prof[m].sum() / pf.sum(),
        "capture_before_2025-12-05_%": 100 * prof.loc[before, m].sum() / pf[before].sum(),
        "capture_from_2025-12-05_%": 100 * prof.loc[after, m].sum() / pf[after].sum(),
    } for m in MODELS + [c for c in COMBOS if c in prof.columns]])
    rt.to_csv(os.path.join(res, "rtcb_check.csv"), index=False)
    print("\nRTC+B check (" + str(int(after.sum())) + " test days on or after 2025-12-05):")
    print(rt.round(1).to_string(index=False))
    print("\nError vs profit (rank correlations; regret should RISE with MAE and FALL with ranking skill):")
    print(evp.round(3).to_string(index=False))

    # ---- what is the optimizer worth, and what is a better forecast worth? ----
    allp = daily.pivot_table(index="date", columns=["forecast", "method"], values="profit")
    if ("naive", "smart_rule") in allp.columns:
        def edge(name, diff):
            boot = block_bootstrap_sum(diff)
            return {"comparison": name, "gain_$": diff.sum(), "CI95_low_$": np.percentile(boot, 2.5),
                    "CI95_high_$": np.percentile(boot, 97.5), "share_boot_<=0": (boot <= 0).mean()}
        P = lambda f, m: allp[(f, m)]
        opt_naive = P("naive", "milp") - P("naive", "smart_rule")
        fc_milp = P("ensemble", "milp") - P("naive", "milp")
        dv = pd.DataFrame([
            edge("optimizer on the naive forecast: MILP minus rule of thumb", opt_naive),
            edge("optimizer on the ensemble forecast: MILP minus rule of thumb",
                 P("ensemble", "milp") - P("ensemble", "smart_rule")),
            edge("optimizer on the naive forecast: MILP minus simple 2-hour rule",
                 P("naive", "milp") - P("naive", "heuristic")),
            edge("better forecast with the MILP: ensemble minus naive", fc_milp),
            edge("better forecast with the rule of thumb: ensemble minus naive",
                 P("ensemble", "smart_rule") - P("naive", "smart_rule")),
            edge("both: ensemble + MILP minus naive + rule of thumb",
                 P("ensemble", "milp") - P("naive", "smart_rule")),
            edge("optimizer gain minus forecast gain (is one bigger?)", opt_naive - fc_milp),
            edge("perfect prices + rule of thumb minus naive + MILP",
                 P("perfect", "smart_rule") - P("naive", "milp")),
        ])
        dv.to_csv(os.path.join(res, "decision_vs_forecast.csv"), index=False)
        print("\nOptimizer vs forecast (7-day block bootstrap, 95% intervals):")
        print(dv.round(0).to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
