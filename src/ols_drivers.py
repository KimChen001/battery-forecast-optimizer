"""Which inputs move the day-ahead price? An OLS view of the linear model.

OLS of asinh(price) on LASSO's standardized inputs (price inputs on the asinh scale), fit on
2022-2024, the rows LASSO's final model is fit on. One input is left out: cooling degrees minus
heating degrees equals the temperature forecast minus 18.3 C exactly, so OLS cannot separate the
three; we keep the two degree terms and drop temp_fc (26 inputs). LASSO's tuned penalty
(0.0001) is so small that the two models are nearly identical; OLS adds what LASSO does not
report: standard errors and p-values. Neighbouring hours and days are correlated, so the
standard errors are Newey-West (HAC) with a one-week window (168 hourly lags). Variance
inflation factors (VIF) flag inputs so correlated with others that their coefficients should
be read as a group rather than one by one.

Usage: python -P src/ols_drivers.py <project_root>
Writes results/ols_drivers_summary.txt, results/ols_drivers_table.csv,
       results/ols_drivers_effects.csv (plain-language scenarios with HAC standard errors),
       figures/ols_drivers_summary.png
"""

import os
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.preprocessing import StandardScaler
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.outliers_influence import variance_inflation_factor

sys.path.insert(0, os.path.dirname(__file__))
from pca_analysis import FEATURES as LASSO_FEATURES, PRICE_COLS  # noqa: E402
from summary_figure import render_summary  # noqa: E402

# cooling_deg - heating_deg = temp_fc - 18.3 exactly, so temp_fc is dropped for OLS
FEATURES = [f for f in LASSO_FEATURES if f != "temp_fc"]

HAC_LAGS = 168


def design(df):
    X = df[FEATURES].copy()
    X[PRICE_COLS] = np.arcsinh(X[PRICE_COLS])
    return X


def main(root):
    df = pd.read_csv(os.path.join(root, "data", "processed", "features.csv"))
    fit_rows = df[df["split"].isin(["train", "val"])].sort_values(["date", "he"])
    test = df[df["split"] == "test"]

    scaler = StandardScaler().fit(design(fit_rows))
    X = sm.add_constant(pd.DataFrame(scaler.transform(design(fit_rows)), columns=FEATURES,
                                     index=fit_rows.index), has_constant="add")
    y = fit_rows["price_asinh"].rename("asinh_price")
    ols = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": HAC_LAGS})

    Xt = sm.add_constant(pd.DataFrame(scaler.transform(design(test)), columns=FEATURES,
                                      index=test.index), has_constant="add")
    pred = np.sinh(ols.predict(Xt))
    test_mae = float(np.mean(np.abs(pred - test["price"])))

    vif = [variance_inflation_factor(X.to_numpy(), i) for i in range(1, X.shape[1])]
    ci = ols.conf_int()
    table = pd.DataFrame({"feature": FEATURES, "coef_per_sd": ols.params[FEATURES].to_numpy(),
                          "std_err_hac": ols.bse[FEATURES].to_numpy(), "z": ols.tvalues[FEATURES].to_numpy(),
                          "p_value": ols.pvalues[FEATURES].to_numpy(),
                          "ci95_low": ci.loc[FEATURES, 0].to_numpy(), "ci95_high": ci.loc[FEATURES, 1].to_numpy(),
                          "vif": vif})
    table["significant_5pct"] = table["p_value"] < 0.05
    table["significant_holm"] = multipletests(table["p_value"], alpha=0.05, method="holm")[0]
    table = table.reindex(table["z"].abs().sort_values(ascending=False).index)
    res_dir, fig_dir = os.path.join(root, "results"), os.path.join(root, "figures")
    table.to_csv(os.path.join(res_dir, "ols_drivers_table.csv"), index=False)

    text = ols.summary(title=f"OLS: asinh(day-ahead price) on {len(FEATURES)} standardized inputs, 2022-2024").as_text()
    note = (f"\nOut-of-sample check on 2025: MAE {test_mae:.2f} $/MWh "
            f"(rows fit: {len(fit_rows):,}; Newey-West standard errors, {HAC_LAGS} hourly lags)\n")
    with open(os.path.join(res_dir, "ols_drivers_summary.txt"), "w") as fh:
        fh.write(text + note)
    render_summary(text, os.path.join(fig_dir, "ols_drivers_summary.png"))

    # ---- what the coefficients mean in plain terms: scenarios as linear combinations ----
    # A raw change dx in input k moves asinh(price) by b_k * dx / sd_k. Price inputs are on the asinh
    # scale, where +10% in price is about +0.0953 (exact above roughly $5/MWh, i.e. 99% of hours).
    sd = pd.Series(scaler.scale_, index=FEATURES)
    up10 = np.log(1.1)
    level_inputs = ["price_lag1d", "price_lag2d", "price_lag7d", "price_samehour_7d_mean",
                    "price_d1_mean", "price_d1_max", "price_d1_min", "price_d1_spread"]
    scenarios = {
        "same hour yesterday 10% dearer": {"price_lag1d": up10},
        "all recent price levels 10% higher": dict.fromkeys(level_inputs, up10),
        "a warm day 1 C hotter (above 18.3 C)": {"cooling_deg": 1, "temp_fc_daymax": 1, "temp_fc_daymin": 1},
        "a cool day 1 C colder (below 18.3 C)": {"heating_deg": 1, "temp_fc_daymax": -1, "temp_fc_daymin": -1},
        "weekend day vs weekday": {"is_weekend": 1},
        "federal holiday vs ordinary day": {"is_holiday": 1},
        "1,000 MW more load two and seven days earlier": dict.fromkeys(
            ["load_lag2d", "load_lag7d", "load_d2_mean", "load_d2_max"], 1000.0),
    }
    rows = []
    for name, change in scenarios.items():
        r = np.zeros(len(ols.params))
        for k, dx in change.items():
            r[list(ols.params.index).index(k)] = dx / sd[k]
        t = ols.t_test(r)
        eff, se = float(np.squeeze(t.effect)), float(np.squeeze(t.sd))
        rows.append({"scenario": name, "effect_asinh": eff, "std_err_hac": se, "p_value": float(np.squeeze(t.pvalue)),
                     "price_change_%": 100 * np.expm1(eff), "ci95_low_%": 100 * np.expm1(eff - 1.96 * se),
                     "ci95_high_%": 100 * np.expm1(eff + 1.96 * se)})
    effects = pd.DataFrame(rows)
    effects.to_csv(os.path.join(res_dir, "ols_drivers_effects.csv"), index=False)

    # in-sample fit is pooled over 2022-2024, whose price levels differ; report within-year and 2025 fit too
    fitted = ols.fittedvalues
    def r2(yv, fv):
        yv, fv = np.asarray(yv), np.asarray(fv)
        return 1 - np.sum((yv - fv) ** 2) / np.sum((yv - yv.mean()) ** 2)
    yrs = pd.to_datetime(fit_rows["date"]).dt.year
    within = {int(yr): r2(y[yrs == yr], fitted[yrs == yr]) for yr in sorted(yrs.unique())}
    r2_2025 = r2(test["price_asinh"], ols.predict(Xt))
    with open(os.path.join(res_dir, "ols_drivers_summary.txt"), "a") as fh:
        fh.write("\nR-squared within each year (in-sample): "
                 + ", ".join(f"{k} {v:.3f}" for k, v in within.items())
                 + f"; on 2025 (out of sample, asinh scale): {r2_2025:.3f}\n"
                 + f"Significant at 5%: {int(table['significant_5pct'].sum())} of {len(table)}; "
                 + f"after Holm correction for {len(table)} tests: {int(table['significant_holm'].sum())}\n\n"
                 + "Scenarios (HAC standard errors):\n" + effects.round(4).to_string(index=False) + "\n")

    print(f"R-squared {ols.rsquared:.3f} (adjusted {ols.rsquared_adj:.3f}) on {len(fit_rows):,} rows; "
          f"2025 MAE {test_mae:.2f}")
    print(f"significant at 5%: {int(table['significant_5pct'].sum())} of {len(table)}; "
          f"inputs with VIF above 10: {int((table['vif'] > 10).sum())}")
    print(table.head(10).round(3).to_string(index=False))
    print("within-year R-squared:", {k: round(v, 3) for k, v in within.items()}, f"2025 asinh R-squared {r2_2025:.3f}")
    print(f"significant after Holm: {int(table['significant_holm'].sum())}")
    print(effects.round(3).to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
