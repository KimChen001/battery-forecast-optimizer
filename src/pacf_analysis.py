"""Autocorrelation (ACF) and partial autocorrelation (PACF) of hourly HB_NORTH prices, 2022-2024.

Checks which past prices carry information about the price now, to support the lag features
(same hour one, two and seven days earlier). Uses the asinh price, as the models do, and only the
training and tuning years, so 2025 stays untouched.
Writes results/pacf.csv and figures/report/app_acf_pacf.png. Run: python src/pacf_analysis.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import acf, pacf

ROOT = Path(__file__).resolve().parents[1]
NLAGS = 192  # eight days of hours


def main():
    f = pd.read_csv(ROOT / "data/processed/features.csv", usecols=["date", "he", "price", "split"])
    y = np.arcsinh(f[f.split != "test"].sort_values(["date", "he"])["price"].to_numpy())
    n = len(y)
    a = acf(y, nlags=NLAGS, fft=True)
    p = pacf(y, nlags=NLAGS, method="ywm")
    band = 1.96 / np.sqrt(n)
    out = pd.DataFrame({"lag_hours": np.arange(NLAGS + 1), "acf": a, "pacf": p})
    out.to_csv(ROOT / "results/pacf.csv", index=False)

    plt.rcParams.update({"font.family": ["Calibri", "Arial", "DejaVu Sans"], "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(2, 1, figsize=(6.5, 3.6), sharex=True)
    for ax, vals, title in ((axes[0], a, "(a) Autocorrelation (ACF)"), (axes[1], p, "(b) Partial autocorrelation (PACF)")):
        lags = np.arange(1, NLAGS + 1)
        ax.vlines(lags, 0, vals[1:], color="#1F77B4", lw=0.9)
        ax.axhspan(-band, band, color="#D9D9D9", alpha=0.7, lw=0)
        ax.axhline(0, color="#808080", lw=0.6)
        for k in (24, 48, 168):
            ax.axvline(k, color="#D62728", lw=0.7, ls="--")
        ax.set_title(title, fontsize=9, loc="left")
        ax.set_ylabel("Correlation")
    for k, lab in ((24, "1 day"), (48, "2 days"), (168, "1 week")):
        axes[0].text(k + 1.5, 0.93, lab, color="#D62728", fontsize=7.5, va="top")
    axes[0].set_ylim(-0.1, 1.0)
    axes[1].set_ylim(-0.25, 1.0)
    axes[1].set_xlabel("Lag (hours)")
    axes[1].set_xticks([0, 24, 48, 72, 96, 120, 144, 168, 192])
    fig.tight_layout()
    fig.savefig(ROOT / "figures/report/app_acf_pacf.png", dpi=220, facecolor="white", bbox_inches="tight")
    key = out[out.lag_hours.isin([1, 2, 23, 24, 25, 48, 72, 167, 168, 169])]
    print(f"n = {n}, 95% band = ±{band:.3f}")
    print(key.round(3).to_string(index=False))
    sig = out[(out.lag_hours > 0) & (out.pacf.abs() > band)]
    print("largest PACF lags:", sig.reindex(sig.pacf.abs().sort_values(ascending=False).index).head(12)[["lag_hours", "pacf"]].round(3).values.tolist())


if __name__ == "__main__":
    main()
