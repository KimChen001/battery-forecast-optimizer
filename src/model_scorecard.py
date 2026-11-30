"""Model scorecard: every forecast's own R-squared, accuracy and profit on 2025.

For each forecast f of the 2025 hourly price y (8,760 hours):
  R2 ($)        1 - SSE/SST on prices in $/MWh: the share of hour-to-hour price variation the
                forecast explains (spike hours weigh heavily)
  R2 (asinh)    the same on the asinh scale the models are trained on (spikes weigh less)
  rMAE          MAE divided by the naive forecast's MAE: below 1 = better than "same hour yesterday";
                unit-free, so comparable across years and hubs with different price levels
  sMAPE, MAPE   percentage errors; plain MAPE is infinite here because some 2025 hours clear at
                exactly $0, so we report symmetric MAPE and MAPE on hours priced at $10 or more
  wMAPE         weighted MAPE: total absolute error / total actual price, i.e. the average miss as a
                share of the average price; well defined at $0 prices
  MAE, RMSE     $/MWh
  hour ranking  mean daily Spearman correlation between forecast and actual hours
  capture       2025 profit of the MILP schedule as % of perfect foresight (from backtest.py)

Each model also gets its own Mincer-Zarnowitz regression, asinh(y) = a + b * asinh(f) + e,
with Newey-West standard errors, shown side by side (one column per model). A forecast is well
calibrated when the intercept is 0 and the slope is 1 together (the joint Wald test reported as
'Calibration p'); b below 1 means the forecast over-reacts, b above 1 that it is too flat. The
R-squared of that regression is the squared correlation between forecast and actual (asinh scale);
R2_dollars instead is 1 - SSE/SST around the 2025 mean, which can be negative.

Usage: python -P src/model_scorecard.py <project_root>   (after backtest.py)
Writes results/model_scorecard.csv, results/model_regressions.txt, figures/model_regressions.png
"""

import os
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import spearmanr
from statsmodels.iolib.summary2 import summary_col

sys.path.insert(0, os.path.dirname(__file__))
from summary_figure import render_summary  # noqa: E402

MODELS = ["naive", "lasso", "lgbm", "xgb", "lstm", "ensemble", "avg4", "stack_mae", "stack_profit", "stack_ols"]
NAME = {"naive": "Naive", "lasso": "LASSO", "lgbm": "LightGBM", "xgb": "XGBoost", "lstm": "LSTM",
        "ensemble": "Ensemble", "avg4": "Avg of 4", "stack_mae": "Stack MAE",
        "stack_profit": "Stack profit", "stack_ols": "Stack OLS"}
HAC_LAGS = 168


def r2(y, f):
    y, f = np.asarray(y), np.asarray(f)
    return 1 - np.sum((y - f) ** 2) / np.sum((y - y.mean()) ** 2)


def main(root):
    feats = pd.read_csv(os.path.join(root, "data", "processed", "features.csv"))
    fc = feats[feats["split"] == "test"][["date", "he", "price"]].sort_values(["date", "he"])
    models = [m for m in MODELS if os.path.exists(os.path.join(root, "results", f"forecast_{m}.csv"))]
    for m in models:
        f = pd.read_csv(os.path.join(root, "results", f"forecast_{m}.csv")).rename(columns={"pred": m})
        fc = fc.merge(f, on=["date", "he"], how="left")
    summ_path = os.path.join(root, "results", "backtest_summary_base.csv")
    summ = None
    if os.path.exists(summ_path):
        summ = pd.read_csv(summ_path)
        summ = summ[summ["method"] == "milp"].set_index("forecast")

    rows, regs = [], []
    y = fc["price"].to_numpy()
    naive_mae = float(np.mean(np.abs(fc["naive"].to_numpy() - y)))
    normal, ge10 = y < 100, y >= 10
    daily_y = fc.groupby("date")["price"].mean().to_numpy()
    for m in models:
        f = fc[m].to_numpy()
        daily_f = fc.assign(f=f).groupby("date")["f"].mean().to_numpy()
        days = fc.assign(f=f).groupby("date")[["price", "f"]]
        rank = days.apply(lambda g: spearmanr(g["f"], g["price"]).statistic).mean()
        X = pd.DataFrame({"Intercept (a)": np.ones(len(f)), "Slope (b)": np.arcsinh(f)})
        mz = sm.OLS(np.arcsinh(y), X).fit(cov_type="HAC", cov_kwds={"maxlags": HAC_LAGS})
        # calibration needs intercept 0 AND slope 1 together: joint Wald test with the HAC covariance
        mz.calib_p = float(mz.wald_test((np.eye(2), np.array([0.0, 1.0])), scalar=True).pvalue)
        regs.append(mz)
        rows.append({"model": m, "name": NAME[m],
                     "R2_dollars": r2(y, f), "R2_asinh": r2(np.arcsinh(y), np.arcsinh(f)),
                     "MAE": float(np.mean(np.abs(f - y))), "RMSE": float(np.sqrt(np.mean((f - y) ** 2))),
                     "rMAE_vs_naive": float(np.mean(np.abs(f - y))) / naive_mae,
                     # plain MAPE is infinite in 2025 (some hours clear at exactly $0), so two safe variants
                     "sMAPE_%": 100 * float(np.mean(2 * np.abs(f - y) / (np.abs(f) + np.abs(y)))),
                     "MAPE_hours_ge_10_%": 100 * float(np.mean(np.abs(f - y)[ge10] / y[ge10])),
                     # weighted MAPE: total absolute error / total actual price (= MAE / mean price)
                     "wMAPE_%": 100 * float(np.sum(np.abs(f - y)) / np.sum(np.abs(y))),
                     "R2_hours_below_100": r2(y[normal], f[normal]),
                     "R2_daily_average": r2(daily_y, daily_f),
                     "hour_ranking": rank,
                     "mz_intercept": mz.params["Intercept (a)"], "mz_slope": mz.params["Slope (b)"],
                     "mz_R2": mz.rsquared, "mz_calibration_p": mz.calib_p,
                     "capture_%": summ.loc[m, "capture_%"] if summ is not None and m in summ.index else np.nan,
                     "profit_$": summ.loc[m, "profit_total_$"] if summ is not None and m in summ.index else np.nan})
    card = pd.DataFrame(rows)
    res_dir = os.path.join(root, "results")
    card.to_csv(os.path.join(res_dir, "model_scorecard.csv"), index=False)

    table = summary_col(regs, model_names=[NAME[m] for m in models], stars=True, float_format="%0.3f",
                        regressor_order=["Intercept (a)", "Slope (b)"],
                        info_dict={"Calibration p": lambda r: f"{r.calib_p:.3f}",
                                   "No. hours": lambda r: f"{int(r.nobs):,}"})
    text = table.as_text()
    header =("Mincer-Zarnowitz regressions, 2025: asinh(actual price) on asinh(each model's forecast)\n"
              "One column per model. Newey-West standard errors in parentheses; * p<.1, ** p<.05, *** p<.01\n"
              "Calibration p: joint test of intercept 0 and slope 1; a well-calibrated forecast passes (p > 0.05)\n")
    with open(os.path.join(res_dir, "model_regressions.txt"), "w") as fh:
        fh.write(header + text + "\n")
    render_summary(header + text, os.path.join(root, "figures", "model_regressions.png"), pcol=None,
                   row_labels=("R-squared",))

    pd.set_option("display.width", 220)
    show = card.drop(columns=["model"]).set_index("name")
    print(show.round(3).to_string())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
