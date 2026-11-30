"""Feature-group ablation with intervals, on the tuning year (2024) and the test year (2025).

For each variant, LightGBM (settings from results/lgbm_params.json) is trained
  - on 2022-2023 and scored on 2024 (the year a feature decision would be made), and
  - on 2022-2024 and scored on 2025 (as in experiments.py),
with the MILP schedule settled at actual prices. The change in profit against the full
feature set gets a paired week-block bootstrap range (5,000 draws).
Writes results/ablation_check.csv. Run: python src/ablation_check.py
"""
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analysis import block_bootstrap_sum  # noqa: E402
from battery import Battery, profit, solve_milp  # noqa: E402
from forecast_lgbm import FEATURES  # noqa: E402

GROUPS = {"price history": FEATURES[0:9], "load": FEATURES[9:13], "temperature forecast": FEATURES[13:18],
          "observed weather": FEATURES[18:21], "calendar": FEATURES[21:29]}
BASE = dict(learning_rate=0.03, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=0)
BAT = Battery()


def daily_profit(frame, pred):
    a = frame["price"].to_numpy().reshape(-1, 24)
    f = np.asarray(pred).reshape(-1, 24)
    out = []
    for x, y in zip(a, f):
        c, d, _ = solve_milp(y, BAT)
        out.append(profit(x, c, d, BAT))
    return np.array(out)


def main():
    params = {**BASE, **json.loads((ROOT / "results/lgbm_params.json").read_text())}
    df = pd.read_csv(ROOT / "data/processed/features.csv").sort_values(["date", "he"]).reset_index(drop=True)
    tr, va, te = df[df.split == "train"], df[df.split == "val"], df[df.split == "test"]
    trva = df[df.split != "test"]
    best = {"2024": daily_profit(va, va["price"]), "2025": daily_profit(te, te["price"])}
    variants = {"All 29 features": FEATURES}
    for g, cols in GROUPS.items():
        variants[f"Without {g}"] = [c for c in FEATURES if c not in cols]
    prof = {}
    for name, cols in variants.items():
        for yr, fit, ev in (("2024", tr, va), ("2025", trva, te)):
            m = lgb.LGBMRegressor(**params).fit(fit[cols], fit["price_asinh"])
            pred = np.sinh(m.predict(ev[cols]))
            prof[(name, yr)] = daily_profit(ev, pred)
            print(f"{name:32s} {yr}: profit ${prof[(name, yr)].sum():,.0f}  share {100 * prof[(name, yr)].sum() / best[yr].sum():.1f}%  "
                  f"MAE {np.abs(pred - ev['price'].to_numpy()).mean():.2f}", flush=True)
    rows = []
    for name in variants:
        r = {"variant": name}
        for yr in ("2024", "2025"):
            diff = prof[(name, yr)] - prof[("All 29 features", yr)]
            b = block_bootstrap_sum(diff)
            r.update({f"profit_{yr}": prof[(name, yr)].sum(), f"share_{yr}_%": 100 * prof[(name, yr)].sum() / best[yr].sum(),
                      f"change_{yr}": diff.sum(), f"ci_low_{yr}": np.percentile(b, 2.5), f"ci_high_{yr}": np.percentile(b, 97.5)})
        rows.append(r)
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "results/ablation_check.csv", index=False)
    print(out.round(0).to_string(index=False))


if __name__ == "__main__":
    main()
