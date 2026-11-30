"""Two dynamic variants of the daily MILP, tested on 2025 with the base battery.

1. Rolling 48-hour plan: each day, plan 48 hours from the current state of charge with no end condition,
   commit the first 24 hours, settle them at actual prices, and carry the charge into the next day.
   - perfect foresight: actual prices for both days (an upper bound on the value of carrying charge)
   - ensemble: our forecast for day D; day D+1 is not forecast at bid time, so D's forecast is repeated
2. Planning margin: plan with a higher wear cost than the true $5/MWh (7.5, 10, 15) but settle at $5.

Reads results/schedules_base.csv and results/forecast_ensemble.csv; writes results/dynamic_tests.csv.
Run: python src/dynamic_tests.py   (about a minute)
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from battery import Battery, profit, solve_milp

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
BAT = Battery()


def solve_free_end(prices, s_init, bat=BAT):
    """Daily MILP without the end condition, starting from s_init (same constraints as battery.solve_milp)."""
    p = np.asarray(prices, dtype=float)
    T = len(p)
    ic, id_, is_, iu = 0, T, 2 * T, 3 * T
    cost = np.zeros(4 * T)
    cost[ic:ic + T] = p + bat.kappa
    cost[id_:id_ + T] = bat.kappa - p
    A = lil_matrix((3 * T, 4 * T))
    lo, hi, row = [], [], 0
    for t in range(T):
        A[row, is_ + t] = 1.0
        if t > 0:
            A[row, is_ + t - 1] = -1.0
        A[row, ic + t] = -bat.eta
        A[row, id_ + t] = 1.0 / bat.eta
        rhs = s_init if t == 0 else 0.0
        lo.append(rhs); hi.append(rhs); row += 1
    for t in range(T):
        A[row, ic + t] = 1.0; A[row, iu + t] = -bat.p_max
        lo.append(-np.inf); hi.append(0.0); row += 1
    for t in range(T):
        A[row, id_ + t] = 1.0; A[row, iu + t] = bat.p_max
        lo.append(-np.inf); hi.append(bat.p_max); row += 1
    ub = np.concatenate([np.full(T, bat.p_max), np.full(T, bat.p_max), np.full(T, bat.e_max), np.ones(T)])
    integrality = np.concatenate([np.zeros(3 * T), np.ones(T)])
    res = milp(cost, constraints=LinearConstraint(A.tocsr(), lo, hi),
               bounds=Bounds(np.zeros(4 * T), ub), integrality=integrality)
    if not res.success:
        raise RuntimeError(res.message)
    x = res.x
    return x[ic:ic + T], x[id_:id_ + T], x[is_:is_ + T]


def main():
    sch = pd.read_csv(RES / "schedules_base.csv")
    act = sch[sch.forecast == "perfect"].pivot(index="date", columns="he", values="actual").sort_index()
    fc = pd.read_csv(RES / "forecast_ensemble.csv").pivot(index="date", columns="he", values="pred").reindex(act.index)
    days = list(act.index)
    rows = []

    for name in ("perfect", "ensemble"):
        s, roll, reset, losing = 0.0, 0.0, 0.0, 0
        for i, day in enumerate(days):
            a = act.loc[day].values
            f = a if name == "perfect" else fc.loc[day].values
            if name == "perfect":
                nxt = act.loc[days[i + 1]].values if i + 1 < len(days) else a
            else:
                nxt = f
            c, d, soc = solve_free_end(np.concatenate([f, nxt]), s)
            pr = profit(a, c[:24], d[:24], BAT)
            roll += pr; losing += pr < 0
            s = float(soc[23])
            c0, d0, _ = solve_milp(f, BAT)
            reset += profit(a, c0, d0, BAT)
        rows.append({"test": f"rolling 48h, {name}", "profit": roll, "baseline_daily_reset": reset,
                     "difference": roll - reset, "losing_days": losing})

    for kp in (5.0, 7.5, 10.0, 15.0):
        plan_bat = Battery(kappa=kp)
        tot, losing, mwh = 0.0, 0, 0.0
        for day in days:
            c, d, _ = solve_milp(fc.loc[day].values, plan_bat)
            pr = profit(act.loc[day].values, c, d, BAT)
            tot += pr; losing += pr < 0; mwh += d.sum()
        rows.append({"test": f"plan with wear ${kp:g}, settle at $5 (ensemble)", "profit": tot,
                     "baseline_daily_reset": np.nan, "difference": np.nan, "losing_days": losing, "mwh_sold": mwh})

    out = pd.DataFrame(rows)
    base = out.loc[out.test.str.startswith("plan with wear $5,"), "profit"].iloc[0]
    out.loc[out.test.str.startswith("plan with"), "difference"] = out.loc[out.test.str.startswith("plan with"), "profit"] - base
    out.to_csv(RES / "dynamic_tests.csv", index=False)
    print(out.round(0).to_string(index=False))


if __name__ == "__main__":
    main()
