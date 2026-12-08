"""Data for the live demo in docs/play/ (phone game and presenter screen).

Writes docs/play/data_game.js (three hand-picked 2025 days, small, loaded on phones)
and docs/play/data_year.js (every 2025 day, loaded only by the presenter screen).
Every plan and profit comes from the same backtest files as the report:
  baseline      = yesterday's prices + rule of thumb   (naive, smart_rule)
  fc_rule       = our forecast + rule of thumb          (ensemble, smart_rule)
  fc_opt        = our forecast + optimizer              (ensemble, milp)
  ceiling       = actual prices + optimizer             (perfect, milp)

Usage: python -P src/demo_data.py [project_root]
"""

import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from battery import Battery, profit, smart_rule

GAME_DAYS = [
    ("2025-12-15", "Two peaks",
     "A winter Monday. Prices rise twice: before work and again in the evening."),
    ("2025-03-21", "Solar noon",
     "A sunny spring Friday. Solar power floods the grid in the middle of the day."),
    ("2025-02-20", "Cold snap",
     "A freezing Thursday morning. Heating demand pushes prices far above normal."),
]


def main(root="."):
    bat = Battery()
    res = os.path.join(root, "results")
    out = os.path.join(root, "docs", "play")
    os.makedirs(out, exist_ok=True)

    s = pd.read_csv(os.path.join(res, "schedules_base.csv"))
    d = pd.read_csv(os.path.join(res, "backtest_daily_base.csv"))
    prof = d.pivot_table(index="date", columns=["forecast", "method"], values="profit")

    def mat(fc, col):
        return s[s.forecast == fc].pivot(index="date", columns="he", values=col).sort_index()

    actual = mat("perfect", "actual")
    ens, naive = mat("ensemble", "price_used"), mat("naive", "price_used")
    net = {k: mat(k, "discharge") - mat(k, "charge") for k in ("ensemble", "perfect")}
    days = list(actual.index)

    def r1(a):
        return [round(float(x), 1) for x in a]

    def rule_plan(prices):
        c, d_, _ = smart_rule(prices, bat)
        return c, d_

    # ---- game days -------------------------------------------------------------
    game = []
    for day, title, blurb in GAME_DAYS:
        a = actual.loc[day].to_numpy()
        plans = {}
        for key, fc in (("baseline", naive), ("fc_rule", ens)):
            c, d_ = rule_plan(fc.loc[day].to_numpy())
            plans[key] = r1(d_ - c)
            check = profit(a, c, d_, bat)
            ref = prof.loc[day, ("naive" if key == "baseline" else "ensemble", "smart_rule")]
            assert abs(check - ref) < 1, (day, key, check, ref)
        plans["fc_opt"] = r1(net["ensemble"].loc[day])
        plans["ceiling"] = r1(net["perfect"].loc[day])
        profits = {
            "baseline": prof.loc[day, ("naive", "smart_rule")],
            "fc_rule": prof.loc[day, ("ensemble", "smart_rule")],
            "fc_opt": prof.loc[day, ("ensemble", "milp")],
            "ceiling": prof.loc[day, ("perfect", "milp")],
        }
        dt = pd.Timestamp(day)
        game.append({
            "date": day,
            "label": dt.strftime("%A, %B %-d, %Y") if os.name != "nt" else dt.strftime("%A, %B %d, %Y").replace(" 0", " "),
            "yesterday": (dt - pd.Timedelta(days=1)).strftime("%A"),
            "title": title, "blurb": blurb,
            "actual": r1(a), "forecast": r1(ens.loc[day]), "yday": r1(naive.loc[day]),
            "plans": plans, "profits": {k: round(float(v)) for k, v in profits.items()},
        })

    meta = {
        "p_max": bat.p_max, "e_max": bat.e_max, "rte": bat.rte, "kappa": bat.kappa,
        "year": {k: round(float(prof[(f, m)].sum())) for k, (f, m) in {
            "baseline": ("naive", "smart_rule"), "fc_rule": ("ensemble", "smart_rule"),
            "fc_opt": ("ensemble", "milp"), "ceiling": ("perfect", "milp")}.items()},
    }
    with open(os.path.join(out, "data_game.js"), "w", encoding="utf-8") as f:
        f.write("window.META = " + json.dumps(meta) + ";\n")
        f.write("window.GAME = " + json.dumps(game, separators=(",", ":")) + ";\n")

    # ---- every 2025 day, for the presenter screen ---------------------------------
    year = {
        "dates": days,
        "actual": [r1(actual.loc[x]) for x in days],
        "forecast": [r1(ens.loc[x]) for x in days],
        "yday": [r1(naive.loc[x]) for x in days],
        "opt": [r1(net["ensemble"].loc[x]) for x in days],
        "best": [r1(net["perfect"].loc[x]) for x in days],
        "profits": {k: [round(float(prof.loc[x, (f, m)])) for x in days] for k, (f, m) in {
            "baseline": ("naive", "smart_rule"), "fc_rule": ("ensemble", "smart_rule"),
            "fc_opt": ("ensemble", "milp"), "ceiling": ("perfect", "milp")}.items()},
    }
    with open(os.path.join(out, "data_year.js"), "w", encoding="utf-8") as f:
        f.write("window.YEAR = " + json.dumps(year, separators=(",", ":")) + ";\n")

    print("game days:", [(g["date"], g["profits"]) for g in game])
    print("year totals:", meta["year"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
