"""Combine several forecasts into one, with weights learned on 2024 only, for the MILP.

Each model's 2024 forecasts come from the same recipe trained on 2022-2023
(results/valpred_<model>.csv, written by the forecast scripts). Weights are estimated on
those 2024 forecasts and then applied to the 2025 forecasts of the models refit on
2022-2024, so 2025 stays untouched.

Caveat: each model's settings (LASSO penalty, tree grid point and count, LSTM epochs) were
chosen on 2024, so these 2024 forecasts look slightly better than truly unseen ones, most of
all for the most-tuned models, and the weights lean toward them. combination_robustness.py
re-learns the weights from forecasts whose settings were chosen on 2023 instead. The 2024
columns of the fitted combinations (stack_*) in combination_weights.csv are in-sample, and
stack_profit's weights are tuned for the base battery only.

Why combine forecasts rather than feed several of them to the MILP as scenarios? For a
risk-neutral battery the two are the same: a schedule's profit is linear in prices, so
maximizing its average profit over equally likely forecast scenarios is exactly maximizing
profit on the average forecast. What matters is the weight each forecast gets.

Four combinations, all written as results/forecast_<name>.csv so backtest.py picks them up:
  avg4          equal weights on LASSO, LightGBM, XGBoost and LSTM
  stack_ols     OLS of asinh(price) on the asinh of all five forecasts (naive included), with
                an intercept and Newey-West standard errors; its summary table shows which
                forecasts carry information the others do not
  stack_mae     non-negative weights summing to one that minimize 2024 mean absolute error,
                found with a linear program
  stack_profit  non-negative weights summing to one, on a 0.25 grid over the four machine
                learning models, that maximize the battery's 2024 profit (MILP schedule on
                the combined forecast, settled at actual 2024 prices)

Usage: python -P src/combine_forecasts.py <project_root>
Writes results/forecast_{avg4,stack_ols,stack_mae,stack_profit}.csv,
       results/combination_weights.csv, results/combination_ols_summary.txt,
       figures/combination_ols_summary.png
"""

import itertools
import os
import sys
import time

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.optimize import linprog
from scipy.sparse import csr_matrix, hstack, identity, vstack

sys.path.insert(0, os.path.dirname(__file__))
from battery import Battery, profit, solve_milp  # noqa: E402
from summary_figure import render_summary  # noqa: E402

CANDIDATES = ["naive", "lasso", "lgbm", "xgb", "lstm"]
ML = ["lasso", "lgbm", "xgb", "lstm"]
LABEL = {"naive": "Naive", "lasso": "LASSO", "lgbm": "LightGBM", "xgb": "XGBoost", "lstm": "LSTM"}
GRID_STEP = 0.25
HAC_LAGS = 168


def load(root, prefix, split):
    feats = pd.read_csv(os.path.join(root, "data", "processed", "features.csv"))
    out = feats[feats["split"] == split][["date", "he", "price"]].copy()
    for m in CANDIDATES:
        f = pd.read_csv(os.path.join(root, "results", f"{prefix}_{m}.csv")).rename(columns={"pred": m})
        out = out.merge(f, on=["date", "he"], how="left")
    if out[CANDIDATES].isna().any().any():
        raise RuntimeError(f"missing {prefix} forecasts; run the forecast scripts first")
    out = out.sort_values(["date", "he"]).reset_index(drop=True)
    assert len(out) % 24 == 0
    return out


def year_profit(frame, pred, bat):
    """Total profit of daily MILP schedules built on `pred`, settled at actual prices."""
    total = 0.0
    for a, f in zip(frame["price"].to_numpy().reshape(-1, 24), np.asarray(pred).reshape(-1, 24)):
        c, d, _ = solve_milp(f, bat)
        total += profit(a, c, d, bat)
    return total


def mae_weights(F, y):
    """Weights >= 0 summing to 1 that minimize mean |y - F w|, as a linear program."""
    n, k = F.shape
    eye = identity(n, format="csr")
    A = vstack([hstack([csr_matrix(F), eye, -eye], format="csr"),
                csr_matrix(np.r_[np.ones(k), np.zeros(2 * n)])], format="csr")
    res = linprog(np.r_[np.zeros(k), np.ones(2 * n) / n], A_eq=A, b_eq=np.r_[y, 1.0],
                  bounds=(0, None), method="highs")
    if not res.success:
        raise RuntimeError(res.message)
    return res.x[:k]


def mae(a, b):
    return float(np.mean(np.abs(np.asarray(a) - np.asarray(b))))


def main(root):
    t0 = time.time()
    bat = Battery()
    V, T = load(root, "valpred", "val"), load(root, "forecast", "test")
    res_dir, fig_dir = os.path.join(root, "results"), os.path.join(root, "figures")

    # ---- OLS combination regression (the table) ----
    Xv = sm.add_constant(np.arcsinh(V[CANDIDATES]).rename(columns=LABEL), has_constant="add")
    yv = np.arcsinh(V["price"]).rename("asinh_price")
    ols = sm.OLS(yv, Xv).fit(cov_type="HAC", cov_kwds={"maxlags": HAC_LAGS})
    Xt = sm.add_constant(np.arcsinh(T[CANDIDATES]).rename(columns=LABEL), has_constant="add")
    text = ols.summary(title="OLS combination: asinh(2024 price) on the five models' 2024 forecasts").as_text()
    with open(os.path.join(res_dir, "combination_ols_summary.txt"), "w") as fh:
        fh.write(text + f"\nNewey-West standard errors, {HAC_LAGS} hourly lags; "
                        f"forecasts are 2024 predictions of models trained on 2022-2023.\n")
    render_summary(text, os.path.join(fig_dir, "combination_ols_summary.png"))

    # ---- MAE-optimal weights (linear program) ----
    w_mae = mae_weights(V[CANDIDATES].to_numpy(), V["price"].to_numpy())

    # ---- profit-tuned weights: grid over the simplex of the four ML models ----
    grid = [np.array(w) for w in itertools.product(np.arange(0, 1 + 1e-9, GRID_STEP), repeat=len(ML))
            if abs(sum(w) - 1) < 1e-9]
    best_2024 = year_profit(V, V["price"], bat)
    grid_profit = [year_profit(V, V[ML].to_numpy() @ w, bat) for w in grid]
    w_profit = grid[int(np.argmax(grid_profit))]
    print(f"profit grid: {len(grid)} weightings x {len(V) // 24} days of 2024 ({time.time() - t0:.0f}s)")

    # ---- 2025 forecasts ----
    combos = {
        "avg4": T[ML].mean(axis=1),
        "stack_ols": np.sinh(ols.predict(Xt)),
        "stack_mae": T[CANDIDATES].to_numpy() @ w_mae,
        "stack_profit": T[ML].to_numpy() @ w_profit,
    }
    for name, pred in combos.items():
        pd.DataFrame({"date": T["date"], "he": T["he"], "pred": np.asarray(pred)}).to_csv(
            os.path.join(res_dir, f"forecast_{name}.csv"), index=False)

    # ---- weights table with 2024 (fitting year) and 2025 accuracy ----
    def row(name, weights, intercept, val_pred, test_pred, note):
        r = {"method": name, "intercept": intercept, **{f"w_{m}": weights.get(m, 0.0) for m in CANDIDATES},
             "mae_2024": mae(V["price"], val_pred), "capture_2024_%": 100 * year_profit(V, val_pred, bat) / best_2024,
             "mae_2025": mae(T["price"], test_pred), "how_weights_were_set": note}
        return r

    ens_w = {"lgbm": 0.5, "lstm": 0.5}
    rows = [
        row("ensemble", ens_w, np.nan, V[["lgbm", "lstm"]].mean(axis=1), T[["lgbm", "lstm"]].mean(axis=1),
            "fixed: half LightGBM, half LSTM"),
        row("avg4", dict.fromkeys(ML, 0.25), np.nan, V[ML].mean(axis=1), combos["avg4"],
            "fixed: equal weights on the four ML models"),
        row("stack_ols", {m: ols.params[LABEL[m]] for m in CANDIDATES}, ols.params["const"],
            np.sinh(ols.fittedvalues), combos["stack_ols"],
            "OLS on 2024, asinh scale, with intercept (coefficients, not shares)"),
        row("stack_mae", dict(zip(CANDIDATES, w_mae)), np.nan, V[CANDIDATES].to_numpy() @ w_mae,
            combos["stack_mae"], "linear program: lowest 2024 MAE, weights >= 0 summing to 1"),
        row("stack_profit", dict(zip(ML, w_profit)), np.nan, V[ML].to_numpy() @ w_profit,
            combos["stack_profit"], f"grid search ({GRID_STEP} steps): highest 2024 battery profit"),
    ]
    for m in CANDIDATES:
        rows.append(row(m, {m: 1.0}, np.nan, V[m], T[m], "single model"))
    table = pd.DataFrame(rows)
    table["2024_columns_in_sample"] = table["method"].str.startswith("stack_")  # weights were fit on 2024
    table.to_csv(os.path.join(res_dir, "combination_weights.csv"), index=False)

    pd.set_option("display.width", 200)
    print(f"OLS combination R-squared {ols.rsquared:.3f}")
    print(table.drop(columns="how_weights_were_set").round(3).to_string(index=False))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
