"""Extra checks added after the review of the final report. Writes results/review_checks.json.

 1. Cycles, energy sold, gross margin and wear of the main policies (2025)
 2. Daily risk by policy: worst day, 5th-percentile day, CVaR(5%) = mean of the worst 5% of days
 3. December before and after ERCOT's RTC+B launch (Dec 1-4 vs Dec 5-31), profit share by forecast
 4. A second year: the same decomposition on 2024, with the models trained on 2022-2023
 5. 2024 vs 2025 profit share of every candidate, and what 2024-based selection rules pick
 6. Week-block bootstrap range of the remaining regret
 7. Plan-wear x settle-wear matrix, from the wear scenarios already run
 8. Accuracy tests: ensemble vs XGBoost, and Holm-adjusted p-values for the pairwise tests
 9. Error correlations (LightGBM vs LSTM and vs XGBoost) in 2024 and 2025
10. Mean bias of each forecast
11. Day-level lost profit against a scale-free daily error (MAE / that day's price spread)

Run: python src/review_checks.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analysis import block_bootstrap_sum, dm_test  # noqa: E402
from battery import Battery, profit, smart_rule, solve_milp  # noqa: E402

RES = ROOT / "results"
BAT = Battery()
FULL_DISCHARGE = BAT.e_max * BAT.eta  # MWh delivered to the grid by one full discharge (189.7)
SINGLE = ["naive", "lasso", "lgbm", "xgb", "lstm"]


def prices(split):
    f = pd.read_csv(ROOT / "data/processed/features.csv", usecols=["date", "he", "price", "split"])
    return f[f.split == split].sort_values(["date", "he"]).reset_index(drop=True)[["date", "he", "price"]]


def forecasts(prefix, actual, models):
    out = actual.copy()
    for m in models:
        out = out.merge(pd.read_csv(RES / f"{prefix}_{m}.csv").rename(columns={"pred": m}), on=["date", "he"], how="left")
    assert not out[models].isna().any().any()
    return out


def run(frame, col, method):
    """Daily results of one policy: profit, gross margin, wear, MWh charged and sold."""
    rows = []
    for day, g in frame.groupby("date", sort=True):
        a = g["price"].to_numpy()
        f = a if col == "perfect" else g[col].to_numpy()
        c, d, _ = (solve_milp if method == "milp" else smart_rule)(f, BAT)
        gross = float(np.sum(a * (d - c)))
        rows.append({"date": day, "profit": profit(a, c, d, BAT), "gross": gross, "wear": BAT.kappa * float(np.sum(c + d)),
                     "mwh_in": float(c.sum()), "mwh_out": float(d.sum())})
    return pd.DataFrame(rows).set_index("date")


def risk(daily):
    p = np.sort(daily.to_numpy())
    k = max(1, int(round(0.05 * len(p))))
    return {"worst_day": float(p[0]), "p5_day": float(np.percentile(p, 5)), "cvar5": float(p[:k].mean()),
            "losing_days": int((p < 0).sum()), "median_day": float(np.median(p))}


def ci(diff):
    b = block_bootstrap_sum(np.asarray(diff))
    return [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))]


def main():
    out = {}
    act25 = prices("test")
    f25 = forecasts("forecast", act25, ["naive", "ensemble", "lgbm", "lasso", "xgb", "lstm"])

    # ---- 1-2. policies in 2025 ----
    pol = {"perfect_milp": ("perfect", "milp"), "perfect_rule": ("perfect", "rule"), "naive_rule": ("naive", "rule"),
           "naive_milp": ("naive", "milp"), "ensemble_rule": ("ensemble", "rule"), "ensemble_milp": ("ensemble", "milp"),
           "lgbm_milp": ("lgbm", "milp")}
    D = {k: run(f25, c, m) for k, (c, m) in pol.items()}
    ref = pd.read_csv(RES / "backtest_daily_base.csv")
    for k, (c, m) in pol.items():  # must match the backtest
        r = ref[(ref.forecast == c) & (ref.method == ("milp" if m == "milp" else "smart_rule"))].profit.sum()
        assert abs(r - D[k].profit.sum()) < 1, (k, r, D[k].profit.sum())
    kw = BAT.p_max * 1000
    out["policies_2025"] = {k: {"profit": v.profit.sum(), "gross": v.gross.sum(), "wear": v.wear.sum(),
                                "gross_per_kw": v.gross.sum() / kw, "profit_per_kw": v.profit.sum() / kw,
                                "mwh_sold": v.mwh_out.sum(), "cycles": v.mwh_out.sum() / FULL_DISCHARGE,
                                "trading_days": int((v.mwh_out > 0).sum()), **risk(v.profit)} for k, v in D.items()}

    # ---- 3. December split around RTC+B (Dec 5, 2025) ----
    milp = ref[ref.method == "milp"].copy()
    milp["date"] = pd.to_datetime(milp["date"])
    prof = milp.pivot(index="date", columns="forecast", values="profit")
    pre = prof.loc["2025-12-01":"2025-12-04"]; post = prof.loc["2025-12-05":"2025-12-31"]; nov = prof.loc["2025-11-01":"2025-11-30"]
    out["december"] = {m: {"nov": 100 * nov[m].sum() / nov["perfect"].sum(), "dec1_4": 100 * pre[m].sum() / pre["perfect"].sum(),
                           "dec5_31": 100 * post[m].sum() / post["perfect"].sum()}
                       for m in ["ensemble", "lgbm", "lasso", "xgb", "lstm", "naive", "avg4"]}
    out["december_perfect"] = {"dec1_4": pre["perfect"].sum(), "dec5_31": post["perfect"].sum(), "nov": nov["perfect"].sum()}

    # ---- 4. 2024 decomposition with models trained on 2022-2023 ----
    act24 = prices("val")
    f24 = forecasts("valpred", act24, SINGLE + ["ensemble"])
    f24["avg4"] = f24[["lasso", "lgbm", "xgb", "lstm"]].mean(axis=1)
    pol24 = {"perfect_milp": ("perfect", "milp"), "naive_rule": ("naive", "rule"), "naive_milp": ("naive", "milp"),
             "ensemble_rule": ("ensemble", "rule"), "ensemble_milp": ("ensemble", "milp"), "lgbm_milp": ("lgbm", "milp"),
             "lgbm_rule": ("lgbm", "rule"), "avg4_milp": ("avg4", "milp")}
    E = {k: run(f24, c, m) for k, (c, m) in pol24.items()}
    best24 = E["perfect_milp"].profit.sum()
    y24 = {k: {"profit": v.profit.sum(), "share": 100 * v.profit.sum() / best24, "losing_days": int((v.profit < 0).sum())} for k, v in E.items()}
    comp = {"optimizer_on_naive": ("naive_milp", "naive_rule"), "forecast_with_milp": ("ensemble_milp", "naive_milp"),
            "both": ("ensemble_milp", "naive_rule"), "optimizer_on_ensemble": ("ensemble_milp", "ensemble_rule"),
            "forecast_lgbm_with_milp": ("lgbm_milp", "naive_milp"), "both_lgbm": ("lgbm_milp", "naive_rule")}
    out["year_2024"] = {"policies": y24, "gains": {k: {"gain": E[a].profit.sum() - E[b].profit.sum(), "ci": ci(E[a].profit - E[b].profit)}
                                                   for k, (a, b) in comp.items()},
                        "regret": best24 - E["ensemble_milp"].profit.sum()}

    # ---- 5. 2024 vs 2025 profit share of every candidate ----
    w = pd.read_csv(RES / "combination_weights.csv").set_index("method")
    s25 = pd.read_csv(RES / "backtest_summary_base.csv")
    s25 = s25[s25.method == "milp"].set_index("forecast")
    cands = ["naive", "lasso", "lgbm", "xgb", "lstm", "ensemble", "avg4", "stack_ols", "stack_mae", "stack_profit"]
    tab = pd.DataFrame({"share_2024": w.loc[cands, "capture_2024_%"], "mae_2024": w.loc[cands, "mae_2024"],
                        "share_2025": s25.loc[cands, "capture_%"], "mae_2025": s25.loc[cands, "MAE"],
                        "fit_on_2024": w.loc[cands, "2024_columns_in_sample"]})
    fixed = tab[~tab.fit_on_2024]
    ml = [c for c in cands if c != "naive"]
    out["selection"] = {
        "table": tab.round(3).reset_index(names="forecast").to_dict(orient="records"),
        "rank_corr_all": spearmanr(tab.share_2024, tab.share_2025).statistic,
        "rank_corr_ml_only": spearmanr(tab.loc[ml, "share_2024"], tab.loc[ml, "share_2025"]).statistic,
        "rank_corr_single_ml": spearmanr(tab.loc[SINGLE[1:], "share_2024"], tab.loc[SINGLE[1:], "share_2025"]).statistic,
        "pick_single_by_profit": tab.loc[SINGLE].share_2024.idxmax(), "pick_single_by_mae": tab.loc[SINGLE].mae_2024.idxmin(),
        "pick_fixed_by_profit": fixed.share_2024.idxmax(), "pick_fixed_by_mae": fixed.mae_2024.idxmin(),
        "pick_all_by_profit": tab.share_2024.idxmax(), "pick_all_by_mae": tab.mae_2024.idxmin()}
    for k in [k for k in out["selection"] if k.startswith("pick_")]:
        m = out["selection"][k]
        out["selection"][k] = {"forecast": m, "share_2024": tab.loc[m, "share_2024"], "share_2025": tab.loc[m, "share_2025"],
                               "profit_2025": s25.loc[m, "profit_total_$"]}

    # ---- 6. regret range ----
    reg = D["perfect_milp"].profit - D["ensemble_milp"].profit
    out["regret_2025"] = {"total": reg.sum(), "ci": ci(reg)}

    # ---- 7. plan wear x settle wear (ensemble and perfect hindsight) ----
    mat = {}
    for tag, k_plan in (("kappa0", 0), ("base", 5), ("kappa10", 10), ("kappa20", 20)):
        s = pd.read_csv(RES / f"schedules_{tag}.csv")
        for fc in ("ensemble", "perfect"):
            g = s[s.forecast == fc]
            gross, moved = float((g.actual * (g.discharge - g.charge)).sum()), float((g.charge + g.discharge).sum())
            mat[f"{fc}_plan{k_plan}"] = {f"settle{k}": gross - k * moved for k in (0, 5, 10, 20)}
            mat[f"{fc}_plan{k_plan}"]["cycles"] = float(g.discharge.sum()) / FULL_DISCHARGE
    out["wear_matrix"] = mat

    # ---- 8. tests ----
    mae = milp.pivot(index="date", columns="forecast", values="mae")
    st, p = dm_test(mae["ensemble"], mae["xgb"])
    out["dm_ensemble_vs_xgb"] = {"stat": st, "p": p, "mae_ens": mae["ensemble"].mean(), "mae_xgb": mae["xgb"].mean()}
    t = pd.read_csv(RES / "stat_tests.csv")
    dvf = pd.read_csv(RES / "decision_vs_forecast.csv")
    rows = [("optimizer on yesterday's prices", dvf.iloc[0]["share_boot_<=0"]), ("ensemble vs yesterday's prices", dvf.iloc[3]["share_boot_<=0"]),
            ("optimizer gain minus forecast gain", dvf.iloc[6]["share_boot_<=0"])]
    for a, b in (("lgbm", "naive"), ("lasso", "naive"), ("lgbm", "lasso"), ("xgb", "lgbm"), ("ensemble", "lgbm")):
        rows.append((f"{a} vs {b}", float(t[(t.model_A == a) & (t.model_B == b)]["share_boot_<=0"].iloc[0])))
    pv = np.array([max(2 * min(s_, 1 - s_), 1 / 5000) for _, s_ in rows])
    order = np.argsort(pv); m_ = len(pv); adj = np.empty(m_); run_max = 0
    for rank, i in enumerate(order):
        run_max = max(run_max, min(1, pv[i] * (m_ - rank))); adj[i] = run_max
    out["holm_profit"] = [{"row": r, "p_boot": float(p_), "p_holm": float(a_)} for (r, _), p_, a_ in zip(rows, pv, adj)]
    dmp = {f"{r.model_A} vs {r.model_B}": r.DM_p for r in t.itertuples() if (r.model_A, r.model_B) in
           (("lgbm", "naive"), ("lasso", "naive"), ("lgbm", "lasso"), ("xgb", "lgbm"), ("ensemble", "lgbm"))}
    dmp["ensemble vs xgb"] = p
    keys = list(dmp); pv = np.array([dmp[k] for k in keys]); order = np.argsort(pv); adj = np.empty(len(pv)); run_max = 0
    for rank, i in enumerate(order):
        run_max = max(run_max, min(1, pv[i] * (len(pv) - rank))); adj[i] = run_max
    out["holm_dm"] = {k: {"p": float(pv[i]), "p_holm": float(adj[i])} for i, k in enumerate(keys)}

    # ---- 9. error correlations ----
    corr = {}
    for yr, fr in (("2024", f24), ("2025", f25)):
        e = {m: fr[m] - fr["price"] for m in ("lgbm", "lstm", "xgb")}
        corr[yr] = {"lgbm_lstm": float(np.corrcoef(e["lgbm"], e["lstm"])[0, 1]), "lgbm_xgb": float(np.corrcoef(e["lgbm"], e["xgb"])[0, 1])}
    out["error_corr"] = corr

    # ---- 10. mean bias ----
    f25["avg4"] = pd.read_csv(RES / "forecast_avg4.csv").pred.to_numpy()
    eve = f25.he.between(18, 22)
    out["bias_2025"] = {m: {"all": float((f25[m] - f25.price).mean()), "evening": float((f25[m] - f25.price)[eve].mean()),
                            "evening_actual": float(f25.price[eve].mean())}
                        for m in ("naive", "lasso", "lgbm", "xgb", "lstm", "ensemble", "avg4")}

    # ---- 11. lost profit vs a scale-free daily error ----
    spread = act25.groupby("date").price.agg(lambda s_: s_.max() - s_.min())
    pf = prof["perfect"]; pf.index = pf.index.strftime("%Y-%m-%d")
    d6 = ref[(ref.method == "milp") & ref.forecast.isin(["naive", "lasso", "lgbm", "xgb", "lstm", "ensemble"])].copy()
    d6["pf"] = d6.date.map(pf); d6 = d6[d6.pf >= 1000].copy()
    d6["lost"] = 100 * d6.regret / d6.pf; d6["rel_err"] = d6.mae / d6.date.map(spread)
    per = {m: {"rank": spearmanr(g.spearman, g.lost).statistic, "mae": spearmanr(g.mae, g.lost).statistic,
               "rel_err": spearmanr(g.rel_err, g.lost).statistic} for m, g in d6.groupby("forecast")}
    out["day_level"] = {"n": int(len(d6)), "days": int(d6.date.nunique()),
                        "rho_rank": spearmanr(d6.spearman, d6.lost).statistic, "rho_mae": spearmanr(d6.mae, d6.lost).statistic,
                        "rho_rel_err": spearmanr(d6.rel_err, d6.lost).statistic,
                        "rho_rank_vs_rel_err": spearmanr(d6.spearman, d6.rel_err).statistic, "per_model": per,
                        "rel_err_deciles": d6.groupby(pd.qcut(d6.rel_err, 10, labels=False)).lost.median().round(2).tolist(),
                        "rank_deciles": d6.groupby(pd.qcut(d6.spearman, 10, labels=False)).lost.median().round(2).tolist()}

    def clean(o):
        if isinstance(o, dict):
            return {str(k): clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        if isinstance(o, (np.floating, float)):
            return round(float(o), 4)
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, np.bool_):
            return bool(o)
        return o
    (RES / "review_checks.json").write_text(json.dumps(clean(out), indent=1), encoding="utf-8")
    print(json.dumps(clean(out), indent=1)[:6000])


if __name__ == "__main__":
    main()
