"""Robustness check for the forecast combinations: are the 2024-learned weights flattered?

combine_forecasts.py learns its weights from each model's 2024 forecasts. Those forecasts come
from models fit on 2022-2023, but each model's settings (LASSO penalty, LightGBM and XGBoost
grid point and tree count, LSTM epochs) were themselves chosen on 2024, so the 2024 forecasts
look slightly better than truly unseen ones would, most of all for the most-tuned models.

Here every choice is instead made on an inner split (fit on 2022, validate on 2023), the model
is refit on 2022-2023 with the same scaling rule the project uses for its final refit, and it
forecasts 2024: forecasts that never saw 2024. The combination weights are then re-learned
from these and applied to the same 2025 forecasts. 2025 is only used to report the outcome.
(Adapted from the script an independent reviewer wrote while auditing the analysis.)

Usage: python -P src/combination_robustness.py <project_root>   (after combine_forecasts.py)
Writes results/valpred_inner_<model>.csv (lasso, lgbm, xgb, lstm) and
       results/combination_robustness.csv
"""

import itertools
import os
import sys
import time

import lightgbm as lgb
import numpy as np
import pandas as pd
import statsmodels.api as sm
import xgboost as xgb
from sklearn.linear_model import Lasso
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(__file__))
import forecast_lstm as FL  # noqa: E402
from battery import Battery  # noqa: E402
from combine_forecasts import CANDIDATES, GRID_STEP, ML, load, mae, mae_weights, year_profit  # noqa: E402
from forecast_baselines import design  # noqa: E402
from forecast_lgbm import FEATURES  # noqa: E402


def inner_forecasts(root):
    """2024 forecasts with every setting chosen on 2023 (fit 2022), refit on 2022-2023."""
    df = pd.read_csv(os.path.join(root, "data", "processed", "features.csv"))
    tr, va = df[df["split"] == "train"], df[df["split"] == "val"]
    yr = pd.to_datetime(tr["date"]).dt.year
    t22, t23 = tr[yr == 2022], tr[yr == 2023]
    out = {}

    grid = np.logspace(-4, -0.5, 15)                      # LASSO
    inner = [mae(t23["price"], np.sinh(make_pipeline(StandardScaler(), Lasso(alpha=a, max_iter=20000))
                                       .fit(design(t22), t22["price_asinh"]).predict(design(t23)))) for a in grid]
    a = grid[int(np.argmin(inner))]
    m = make_pipeline(StandardScaler(), Lasso(alpha=a, max_iter=20000)).fit(design(tr), tr["price_asinh"])
    out["lasso"] = (np.sinh(m.predict(design(va))), f"penalty {a:.5f}")

    base = dict(objective="regression", learning_rate=0.03, subsample=0.8, subsample_freq=1,
                colsample_bytree=0.8, n_estimators=4000, verbose=-1, random_state=0)
    best = None                                           # LightGBM
    for leaves, mc in itertools.product([15, 31, 63], [20, 100]):
        m = lgb.LGBMRegressor(num_leaves=leaves, min_child_samples=mc, **base)
        m.fit(t22[FEATURES], t22["price_asinh"], eval_set=[(t23[FEATURES], t23["price_asinh"])],
              callbacks=[lgb.early_stopping(200, verbose=False)])
        s = mae(t23["price"], np.sinh(m.predict(t23[FEATURES])))
        if best is None or s < best[0]:
            best = (s, leaves, mc, m.best_iteration_)
    _, leaves, mc, n_in = best
    n = int(n_in * len(tr) / len(t22))
    m = lgb.LGBMRegressor(num_leaves=leaves, min_child_samples=mc, **{**base, "n_estimators": n})
    out["lgbm"] = (np.sinh(m.fit(tr[FEATURES], tr["price_asinh"]).predict(va[FEATURES])),
                   f"{leaves} leaves, min child {mc}, {n} trees")

    xb = dict(learning_rate=0.03, subsample=0.8, colsample_bytree=0.8, tree_method="hist",
              random_state=0, n_jobs=-1)
    best = None                                           # XGBoost
    for depth, mcw in itertools.product([4, 6, 8], [1, 10]):
        m = xgb.XGBRegressor(max_depth=depth, min_child_weight=mcw, n_estimators=4000,
                             early_stopping_rounds=200, **xb)
        m.fit(t22[FEATURES], t22["price_asinh"], eval_set=[(t23[FEATURES], t23["price_asinh"])], verbose=False)
        s = mae(t23["price"], np.sinh(m.predict(t23[FEATURES])))
        if best is None or s < best[0]:
            best = (s, depth, mcw, m.best_iteration + 1)
    _, depth, mcw, n_in = best
    n = int(n_in * len(tr) / len(t22))
    m = xgb.XGBRegressor(max_depth=depth, min_child_weight=mcw, n_estimators=n, **xb)
    out["xgb"] = (np.sinh(m.fit(tr[FEATURES], tr["price_asinh"], verbose=False).predict(va[FEATURES])),
                  f"depth {depth}, min child weight {mcw}, {n} trees")

    days, seq, static, y, split = FL.build_samples(root)  # LSTM
    yrs = pd.to_datetime(days).year
    m22, m23, trm, vam = yrs == 2022, yrs == 2023, split == "train", split == "val"
    sc = lambda mask: (FL.Scaler().fit(seq[mask], axis=(0, 1)), FL.Scaler().fit(static[mask], axis=0),
                       FL.Scaler().fit(y[mask], axis=0))
    s_seq, s_st, s_y = sc(m22)
    act23 = np.sinh(y[m23])
    val23 = lambda model: float(np.mean(np.abs(np.sinh(s_y.mu + s_y.sd * FL.predict(
        model, s_seq(seq[m23]), s_st(static[m23]))) - act23)))
    eps = [FL.train(s_seq(seq[m22]), s_st(static[m22]), s_y(y[m22]), seed, 400, val=val23)[1] for seed in FL.SEEDS]
    n_ep = int(np.mean(eps))
    s_seq, s_st, s_y = sc(trm)
    preds = [s_y.mu + s_y.sd * FL.predict(FL.train(s_seq(seq[trm]), s_st(static[trm]), s_y(y[trm]), seed, n_ep)[0],
                                          s_seq(seq[vam]), s_st(static[vam])) for seed in FL.SEEDS]
    lstm = pd.DataFrame({"date": np.repeat(pd.to_datetime(days[vam]).strftime("%Y-%m-%d"), 24),
                         "he": np.tile(np.arange(1, 25), vam.sum()), "pred": np.sinh(np.mean(preds, axis=0)).ravel()})
    lstm = va[["date", "he"]].merge(lstm, on=["date", "he"], how="left")
    out["lstm"] = (lstm["pred"].to_numpy(), f"{n_ep} epochs")

    for name, (pred, setting) in out.items():
        pd.DataFrame({"date": va["date"], "he": va["he"], "pred": pred}).to_csv(
            os.path.join(root, "results", f"valpred_inner_{name}.csv"), index=False)
        print(f"  {name}: settings chosen on 2023 -> {setting}; 2024 MAE {mae(va['price'], pred):.3f}")


def main(root):
    t0 = time.time()
    inner_forecasts(root)
    print(f"inner-split forecasts built ({time.time() - t0:.0f}s)")
    bat = Battery()
    T = load(root, "forecast", "test")
    best_2025 = year_profit(T, T["price"], bat)
    versions = {"settings chosen on 2024 (as in combine_forecasts.py)": load(root, "valpred", "val")}
    Vi = load(root, "valpred", "val")
    for m in ML:
        Vi[m] = pd.read_csv(os.path.join(root, "results", f"valpred_inner_{m}.csv"))["pred"].to_numpy()
    versions["settings chosen on 2023 (never saw 2024)"] = Vi

    grid = [np.array(w) for w in itertools.product(np.arange(0, 1 + 1e-9, GRID_STEP), repeat=len(ML))
            if abs(sum(w) - 1) < 1e-9]
    rows = []
    for tag, V in versions.items():
        ols = sm.OLS(np.arcsinh(V["price"]), sm.add_constant(np.arcsinh(V[CANDIDATES]), has_constant="add")).fit()
        w_mae = mae_weights(V[CANDIDATES].to_numpy(), V["price"].to_numpy())
        w_pr = grid[int(np.argmax([year_profit(V, V[ML].to_numpy() @ w, bat) for w in grid]))]
        preds = {"stack_ols": np.sinh(sm.add_constant(np.arcsinh(T[CANDIDATES]), has_constant="add") @ ols.params),
                 "stack_mae": T[CANDIDATES].to_numpy() @ w_mae,
                 "stack_profit": T[ML].to_numpy() @ w_pr}
        weights = {"stack_ols": dict(zip(CANDIDATES, ols.params[CANDIDATES])),
                   "stack_mae": dict(zip(CANDIDATES, w_mae)), "stack_profit": dict(zip(ML, w_pr))}
        for name, p in preds.items():
            rows.append({"2024_forecasts": tag, "combination": name,
                         **{f"w_{m}": weights[name].get(m, 0.0) for m in CANDIDATES},
                         "mae_2025": mae(T["price"], p), "capture_2025_%": 100 * year_profit(T, p, bat) / best_2025})
        rows.append({"2024_forecasts": tag, "combination": "(2024 MAE of single models)",
                     **{f"w_{m}": mae(V["price"], V[m]) for m in CANDIDATES}})
    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(root, "results", "combination_robustness.csv"), index=False)
    pd.set_option("display.width", 220)
    print(table.round(3).to_string(index=False))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
