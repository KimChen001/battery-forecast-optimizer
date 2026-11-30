# Results — Battery Storage Arbitrage at ERCOT HB_NORTH (Group 6)

All numbers are for the 2025 test year (365 days), produced by the scripts in `src/`
(`python -P run_all.py` rebuilds everything). Models were trained on 2022–2023, tuned on
2024, then refit on 2022–2024 before forecasting 2025. Every input is available before
day-ahead bids close on the morning of D-1 (see the availability table in `README.md`).

**Battery (base case):** 100 MW / 200 MWh (two hours), 90% round-trip efficiency
(√0.9 ≈ 94.9% each way), wear cost $5 per MWh charged and $5 per MWh discharged, starts and
ends each day empty. We evaluate an idealized, price-taking day-ahead energy arbitrage
strategy, assuming perfect execution of the battery schedule at realized day-ahead prices.

## 1. Forecast accuracy (Phase A)

| Model | MAE ($/MWh) | RMSE ($/MWh) | Hour-ranking (Spearman) | Peak hour hit | Cheapest hour hit |
| --- | --- | --- | --- | --- | --- |
| Ensemble (LightGBM + LSTM) | 8.89 | 21.2 | 0.81 | 50.4% | 41.1% |
| XGBoost | 8.98 | 20.9 | 0.80 | 53.7% | 39.5% |
| LightGBM | 9.02 | 21.9 | 0.81 | 53.2% | 44.4% |
| LASSO | 9.37 | 22.7 | 0.78 | 55.1% | 35.3% |
| LSTM | 10.14 | 22.1 | 0.75 | 39.2% | 29.9% |
| Naive | 11.61 | 28.5 | 0.72 | 51.0% | 34.2% |

Naive = same hour yesterday (persistence). The weekly variant common in the literature
(same hour last week on Mondays and weekends) is weaker in ERCOT on every weekday and
reaches 81.2% of perfect foresight vs. 82.0%. Tuned settings: LightGBM 63 leaves, at least
100 samples per leaf, 271 trees in the final model (180 at the 2024 early stop), learning rate 0.03; XGBoost depth 8, 222 trees in the final model (148 at the early stop); LASSO penalty 0.0001
(close to ordinary linear regression); LSTM 15 epochs. MAPE is not reported because prices
can be near zero.

## 2. Decisions and profit (Phases B and C)

Each forecast feeds the same MILP; the schedule is settled at actual prices.

| Forecast | Decision | 2025 profit | Mean / median per day | % of perfect foresight | % excl. 19 spike days | Loss days |
| --- | --- | --- | --- | --- | --- | --- |
| Perfect foresight | MILP | $3,372,141 | $9,239 / $6,754 | 100% | 100% | 0 |
| Ensemble | MILP | $3,053,099 | $8,365 / $6,062 | **90.5%** | 87.7% | 18 |
| LightGBM | MILP | $2,970,092 | $8,137 / $5,950 | 88.1% | 86.0% | 21 |
| LASSO | MILP | $2,967,140 | $8,129 / $5,794 | 88.0% | 84.5% | 19 |
| XGBoost | MILP | $2,909,571 | $7,971 / $5,845 | 86.3% | 84.1% | 24 |
| LSTM | MILP | $2,907,216 | $7,965 / $5,795 | 86.2% | 83.4% | 21 |
| Naive | MILP | $2,763,572 | $7,571 / $5,498 | 82.0% | 79.3% | 27 |
| Perfect foresight | Rule of thumb | $2,999,895 | $8,219 / $6,045 | 89.0% | 88.2% | 0 |
| Ensemble | Rule of thumb | $2,709,130 | $7,422 / $4,992 | 80.3% | 76.9% | 18 |
| LightGBM | Rule of thumb | $2,668,836 | $7,312 / $5,227 | 79.1% | 76.6% | 22 |
| Naive | Rule of thumb | $2,378,935 | $6,518 / $4,883 | 70.5% | 72.4% | 29 |
| Perfect foresight | Simple rule | $2,521,206 | $6,907 / $5,626 | 74.8% | 76.3% | 40 |
| LightGBM | Simple rule | $2,351,893 | — | 69.7% | 71.0% | 45 |
| Naive | Simple rule | $2,081,663 | — | 61.7% | 61.5% | 67 |

Two rules of thumb benchmark the MILP. **Rule of thumb** (the main benchmark, `smart_rule` in
`src/battery.py`): one full cycle a day; for every split hour, charge at full power in the 2
cheapest forecast hours before it and sell the stored energy evenly over the 2 dearest
forecast hours after it; keep the best split, and skip the day when even that does not cover
efficiency losses and wear. **Simple rule** (`heuristic`): always charge in the 2 cheapest and
sell in the 2 dearest forecast hours, every day, whatever their order or spread. Spike days =
top 5% of 2025 days by actual max–min price spread. Capture rates use annual totals, so days
with zero perfect-foresight profit cause no division problem.

### 2b. What is the optimizer worth, and what is a better forecast worth? (`results/decision_vs_forecast.csv`)

Paired 7-day moving-block bootstrap of the daily differences (5,000 draws).

| Comparison | 2025 gain | 95% interval |
| --- | --- | --- |
| Optimizer on the naive forecast: MILP minus rule of thumb | +$385k | +$167k to +$781k |
| Optimizer on the ensemble forecast: MILP minus rule of thumb | +$344k | +$238k to +$477k |
| Better forecast with the MILP: ensemble minus naive | +$290k | +$180k to +$398k |
| Better forecast with the rule of thumb: ensemble minus naive | +$330k | +$116k to +$678k |
| Both: ensemble + MILP minus naive + rule of thumb | +$674k | +$391k to +$1,120k |
| Optimizer gain minus forecast gain | +$95k | −$145k to +$497k (not significant) |
| Perfect prices + rule of thumb minus naive + MILP | +$236k | +$100k to +$364k |
| Optimizer on the naive forecast: MILP minus simple rule | +$682k | +$363k to +$1,196k |

The optimizer and a better forecast each add a significant $0.3–0.4M, and the difference
between the two gains is not significant: a battery needs both. Against the cruder simple rule
the optimizer looks twice as valuable as the forecast ($682k against $290k), but that rule
loses money on 40 days even with perfect prices, so we use the stronger rule of thumb as the
benchmark. A perfect forecast with the rule of thumb (89.0%) would beat the naive forecast
with the MILP (82.0%); no real forecast comes close to perfect.

## 3. Decision-oriented forecast metrics

A two-hour battery cares about the 2 cheapest and 2 dearest hours of each day, and much of
the profit comes from price spikes (160 hours above $100/MWh in 2025).

| Model | Top-2 dearest hours matched | Top-2 cheapest hours matched | MAE in hours above $100 |
| --- | --- | --- | --- |
| Ensemble | **79.0%** | 51.2% | 85.7 |
| LightGBM | 77.7% | **53.7%** | 89.1 |
| LSTM | 76.3% | 40.0% | **84.1** |
| LASSO | 75.9% | 49.6% | 95.4 |
| XGBoost | 75.6% | **53.7%** | 87.3 |
| Naive | 71.6% | 47.0% | 107.2 |

The ensemble best identifies the expensive hours, which is where it earns its lead.
Errors in spike hours are an order of magnitude larger than average errors; the LSTM is
the most accurate there even though its overall MAE is the worst of the ML models.

## 4. Are the differences real? (`results/stat_tests.csv`)

Diebold–Mariano test on daily MAE (Newey–West, 7-day lag); 95% intervals for the annual
profit difference from a 7-day moving-block bootstrap (5,000 draws).

| A vs B | More accurate? (DM p-value) | Extra 2025 profit of A | 95% interval |
| --- | --- | --- | --- |
| LASSO vs Naive | Yes, A (p < 0.001) | +$204k | +$113k to +$302k |
| LightGBM vs Naive | Yes, A (p < 0.001) | +$207k | +$136k to +$281k |
| LightGBM vs LASSO | No difference (p = 0.13) | +$3k | −$78k to +$63k (not significant) |
| XGBoost vs LightGBM | No difference (p = 0.77) | −$61k | −$104k to −$21k |
| LSTM vs LightGBM | No, B (p = 0.004) | −$63k | −$159k to +$30k (not significant) |
| Ensemble vs LightGBM | No difference (p = 0.44) | +$83k | +$17k to +$164k |

## 5. Does lower error mean more profit? (`results/error_vs_profit.csv`)

Rank correlations with daily regret (% of the perfect-foresight profit left on the table),
pooled over the six forecasts, days with perfect-foresight profit ≥ $1,000:

| Daily metric | Rank correlation with regret |
| --- | --- |
| Hour-ranking accuracy (Spearman) | **−0.67** |
| Peak + cheapest hour hits | −0.55 |
| MAPE (hours ≥ $10) | +0.41 |
| wMAPE (error ÷ that day's price) | +0.37 |
| MAE | +0.29 |

MAPE tracks lost profit a little more closely than MAE because it scales out each day's price
level, but hour ranking still matters far more. Across the six models, MAE and capture rate are
related (−0.83; MAPE gives the same −0.83), but pairs of models break
the pattern in both directions: XGBoost is as accurate as LightGBM yet earns $61k less
(significant), and the ensemble is no more accurate than LightGBM yet earns $83k more
(significant).

## 6. Sensitivity (`results/sensitivity_table.csv`, MILP, % of perfect foresight)

| Scenario | Perfect-foresight profit | Ensemble | LightGBM | LASSO | XGBoost | LSTM | Naive |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Base (2 h, 90%, $5 wear, empty start/end) | $3.4M | 90.5 | 88.1 | 88.0 | 86.3 | 86.2 | 82.0 |
| 1-hour battery | $1.9M | 86.7 | 85.7 | 85.5 | 84.5 | 81.3 | 78.4 |
| 4-hour battery | $4.9M | 85.0 | 86.6 | 85.3 | 85.2 | 75.5 | 78.9 |
| RTE 85% | $3.2M | 89.8 | 87.1 | 87.3 | 85.3 | 85.0 | 80.7 |
| RTE 95% | $3.6M | 91.4 | 89.0 | 88.9 | 87.2 | 87.7 | 83.0 |
| Wear $0/MWh | $4.4M | 93.2 | 91.3 | 90.9 | 90.0 | 90.8 | 85.9 |
| Wear $10/MWh | $2.6M | 84.9 | 82.4 | 83.4 | 80.7 | 78.1 | 72.9 |
| Wear $20/MWh | $1.4M | 57.3 | 58.8 | 41.9 | 57.0 | 46.4 | 34.4 |
| Start and end each day at 50% charge | $3.1M | 88.7 | 85.6 | 85.4 | 83.3 | 84.8 | 77.6 |

Naive trails LASSO, LightGBM and the ensemble in all nine scenarios. Starting and ending
each day half full lowers the perfect-foresight profit ($3.1M vs. $3.4M): the battery must
hold 100 MWh overnight, so it can discharge at most 100 MWh into the evening peak instead
of 200. Letting energy carry over freely between days needs a multi-day model with a value
for stored energy, which we leave to future work.

## 7. ERCOT's RTC+B market redesign (`results/rtcb_check.csv`)

ERCOT moved to Real-Time Co-optimization plus Batteries at midnight on 2025-12-05
([ERCOT](https://www.ercot.com/news/release/12052025-ercot-goes-live)). The last 27 test days
fall after it.

| Forecast | All 2025 | Before 2025-12-05 | From 2025-12-05 |
| --- | --- | --- | --- |
| Ensemble | 90.5% | 91.2% | 73.2% |
| LightGBM | 88.1% | 89.2% | 59.4% |
| LASSO | 88.0% | 89.2% | 56.9% |
| XGBoost | 86.3% | 87.2% | 61.6% |
| LSTM | 86.2% | 86.8% | 70.8% |
| Naive | 82.0% | 83.8% | 32.4% |

Every model captures much less after the redesign, but December was already the hardest
month to forecast, so the drop cannot be attributed to RTC+B alone. Excluding the 27 days
raises every model by 0.6 to 1.9 points (naive the most) and leaves the ranking unchanged,
except that LASSO edges past LightGBM by $53.

## 8. What each data source is worth (`results/experiment_ablation.csv`, fig7)

LightGBM refit without one group of variables at a time (same settings), then MILP on 2025.

| Variant | MAE ($/MWh) | % of perfect foresight | Profit vs. all features |
| --- | --- | --- | --- |
| All 29 features | 9.02 | 88.1% | – |
| Without price history | 13.51 | 71.8% | −$550k |
| Without calendar | 9.16 | 85.5% | −$86k |
| Without temperature forecast | 9.79 | 88.3% | +$8k |
| Without load | 9.22 | 89.9% | +$60k |
| Without observed weather | 9.01 | 88.3% | +$6k |
| Price history only | 10.09 | 85.8% | −$78k |
| Price history + calendar | 9.83 | 86.3% | −$60k |

Recent prices are essential and the calendar (hour-of-day shape) comes second. The
temperature forecast lowers MAE (9.79 without it vs. 9.02) but adds no measurable profit,
and load and observed weather add nothing once recent prices are known. Dropping load even
raised profit by $60k (paired block bootstrap: +$1k to +$140k), which is not significant once
the seven ablation runs are corrected for; the other changes are within the bootstrap noise.

## 9. PCA as a forecasting input (`results/experiment_pcr.csv`)

Linear regression on the first 10 principal components (90% of feature variance) reaches
MAE 10.23 and 85.6% of perfect foresight, vs. 9.37 and 88.0% for LASSO on all 27 features
(−$79k). Compressing the features discards price-relevant detail, so PCA is used for
understanding the data, not as a model input.

## 10. Renewable forecasts (`results/experiment_renewables.csv`)

Day-before (48 h) wind and solar forecasts for the West Texas wind belt (32.47 N, 100.41 W)
exist only from 2024, so both models here are trained on 2024 alone and tested on 2025.

| LightGBM trained on 2024 only | MAE | Hour-ranking | % of perfect foresight |
| --- | --- | --- | --- |
| Base 29 features | 9.61 | 0.81 | 89.0% |
| + wind and solar forecasts (4 features) | 8.82 | 0.84 | 89.9% (+$30k) |

Renewable forecasts give the lowest MAE of any single model in this study (only the
four-model average, 8.70, and the profit-tuned stack, 8.81, are lower) and lift profit by
0.9 points. A longer archive of renewable forecasts is the most promising data improvement.

## 11. Robustness: the West hub (`robustness_hb_west/`)

Same pipeline at HB_WEST (wind-driven, 1,375 negative-price hours in 2022–2025, 341 in
2025), with Midland weather (31.99 N, 102.08 W). No XGBoost run here.

| Forecast | Decision | MAE ($/MWh) | 2025 profit | % of perfect foresight |
| --- | --- | --- | --- | --- |
| Perfect foresight | MILP | – | $3,808,362 | 100% |
| Ensemble (LightGBM + LSTM) | MILP | 12.41 | $3,312,624 | **87.0%** |
| LSTM | MILP | 12.54 | $3,288,646 | 86.4% |
| LightGBM | MILP | 13.55 | $3,152,170 | 82.8% |
| Naive | MILP | 15.92 | $2,966,911 | 77.9% |
| LASSO | MILP | 15.81 | $2,868,975 | 75.3% |
| Perfect foresight | Simple rule | – | $2,837,592 | 74.5% |

The main findings hold: the ensemble is best, the non-linear models beat naive, and the
simple rule with perfect prices still earns less than naive + MILP. Two things differ from
the North hub. The LSTM beats LightGBM by 3.6 points, so the best single model depends on
the market. And LASSO falls below naive: in a wind-driven market with frequent negative
prices, the penalty chosen on 2024 (0.32) does not carry over to 2025, and a linear model
cannot follow the price dynamics.

## 12. Why a validation year? (`results/experiment_no_validation.csv`)

Plan A trains on 2022–2024 with untuned settings (library defaults, or a guessed number
of LSTM epochs) and goes straight to the 2025 test. Plan B, ours, first holds out 2024 to
choose the settings, then refits on 2022–2024. Both final models are trained on 2022–2024
and tested on 2025, so the only difference is where the settings come from.

| Model | Plan | Settings | MAE ($/MWh) | % of perfect foresight |
| --- | --- | --- | --- | --- |
| LASSO | A: no validation | Library default penalty (1.0) | 13.37 | 0.0% |
| LASSO | B: tuned on 2024 | Penalty 0.0001 | 9.37 | 88.0% |
| LightGBM | A: no validation | Library defaults (31 leaves, 100 trees) | 9.03 | 87.4% |
| LightGBM | B: tuned on 2024 | 63 leaves, 271 trees | 9.02 | 88.1% |
| LSTM | A: no validation | Guessed 100 epochs | 12.18 | 87.1% |
| LSTM | B: tuned on 2024 | 15 epochs (early stopping on 2024) | 10.14 | 86.2% |

Without a validation year, LASSO's default penalty shrinks every coefficient to zero: it
forecasts the same price for every hour, the MILP sees no spread and never trades. The
LSTM trained for a guessed 100 epochs overfits (MAE 12.18 vs. 10.14). LightGBM's defaults
happen to work, but that can only be discovered by looking at the test year, which would
then no longer be an honest test. Because settings were tuned for MAE rather than profit,
plan A sometimes earns a little more (the LSTM), another sign that error and profit
diverge; tuning directly on backtested profit is future work.

Point-in-time correctness matters for tuning too. An earlier version filled a three-week
gap in the temperature-forecast archive (late December 2023 to mid-January 2024, inside
the validation year and during a cold snap) with same-day observed temperature. That
leaked information made validation look better and led LightGBM to pick 486 trees and
89.6% of perfect foresight. Filling the gap with temperature from two days earlier, which
is known at bid time, gives 271 trees and 88.1%.

## 13. Each model's own scorecard (`results/model_scorecard.csv`, `results/model_regressions.txt`)

Every forecast scored on its own over the 8,760 hours of 2025. rMAE = a model's MAE divided by
the naive forecast's (below 1 = better than "same hour yesterday"; unit-free, so comparable
across years and hubs). Plain MAPE is infinite because 5 hours of 2025 clear at exactly $0, and
dropping only those leaves it dominated by the 36 hours below $1 (61–84% for every model, with a
meaningless ranking), so we report wMAPE (total absolute error ÷ total actual price, i.e. MAE ÷
mean price; the percentage measure used in the report), symmetric MAPE, and MAPE on the 96.2% of hours priced at $10
or more. R² ($) = 1 − SSE/SST around
the 2025 mean price. Calibration: a Mincer–Zarnowitz regression of asinh(actual) on
asinh(forecast) for each model, with Newey–West errors; a well-calibrated forecast has slope 1
and intercept 0 together (joint test p > 0.05).

| Forecast | MAE | RMSE | rMAE | wMAPE | sMAPE | MAPE (≥ $10) | R² ($) | R² (asinh) | Slope | Calibration p | Capture |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Naive | 11.61 | 28.5 | 1.00 | 35.3% | 33.1% | 31.1% | −0.03 | 0.13 | 0.56 | < 0.001 | 82.0% |
| LASSO | 9.37 | 22.7 | 0.81 | 28.4% | 28.7% | 23.6% | 0.35 | 0.48 | 0.99 | < 0.001 | 88.0% |
| LightGBM | 9.02 | 21.9 | 0.78 | 27.4% | 26.4% | 23.1% | 0.39 | 0.51 | 0.99 | 0.97 | 88.1% |
| XGBoost | 8.98 | **20.9** | 0.77 | 27.3% | 26.6% | 23.1% | **0.45** | 0.51 | 1.00 | 0.91 | 86.3% |
| LSTM | 10.14 | 22.1 | 0.87 | 30.8% | 29.6% | 26.7% | 0.38 | 0.45 | 0.88 | 0.015 | 86.2% |
| Ensemble | 8.89 | 21.2 | 0.77 | 27.0% | 26.0% | 22.7% | 0.43 | 0.52 | 1.01 | 0.95 | **90.5%** |
| Average of the 4 ML models | **8.70** | 21.1 | **0.75** | **26.4%** | **25.8%** | **21.9%** | 0.44 | **0.53** | 1.05 | 0.09 | 90.3% |
| Stack: OLS weights | 9.60 | 21.8 | 0.83 | 29.1% | 29.9% | 24.1% | 0.40 | 0.48 | 0.99 | < 0.001 | **90.5%** |
| Stack: lowest-error weights | 8.84 | 21.6 | 0.76 | 26.8% | 26.4% | 22.2% | 0.41 | 0.52 | 1.04 | 0.004 | 89.4% |
| Stack: profit-tuned weights | 8.81 | 21.3 | 0.76 | 26.7% | 26.3% | 22.1% | 0.42 | 0.53 | 1.06 | 0.002 | 90.2% |

- **Why R² looks low.** The 160 hours above $100 (1.8% of 2025) hold 68% of the squared dollar
  deviations of 2025 prices from their mean and 63–76% of each model's squared error, so dollar
  R² and RMSE mostly measure how a forecast handles a few spike hours. On hours below $100 the
  ensemble's dollar R² is 0.50; over all hours on the asinh scale it is 0.52.
- **Naive's negative R²** compares it with a flat line at 2025's average price, which could only
  be drawn after the fact. By MAE, naive beats that line ($11.61 against $14.39).
- **Calibration.** LightGBM, XGBoost, the ensemble and the four-model average (p = 0.09)
  pass the joint test. LASSO and the
  OLS-weighted combination have slopes near 1 but run slightly low. Naive's slope of 0.56 means
  only about half of a day-to-day price change carries over to the next day, so copying
  yesterday one for one over-reacts.
- **"Most accurate" depends on the metric.** XGBoost is best on RMSE and dollar R²; the
  average of the four ML models on MAE, sMAPE and asinh R²; the ensemble earns the most.

## 14. Which inputs move the price: OLS with robust standard errors (`results/ols_drivers_*`, `figures/ols_drivers_summary.png`)

OLS of asinh(price) on 26 standardized inputs over 2022–2024 (26,136 hours), with Newey–West
standard errors (168 hourly lags; neighbouring hours are strongly correlated, Durbin–Watson
0.19). LASSO's tuned penalty (0.0001) is so small that this is essentially the LASSO model
with standard errors added: its 2025 MAE is 9.38 against LASSO's 9.37. One input is dropped:
cooling degrees minus heating degrees equals the temperature forecast minus 18.3 °C exactly.
The coefficients are associations with the other inputs held fixed, not causal effects, and
they describe the linear model, not the tree models or the LSTM.

The pooled R² of 0.745 is in-sample and partly reflects the fall in price levels from 2022 to
2024: within each year it is 0.73 (2022), 0.75 (2023) and 0.51 (2024), and on unseen 2025 data
the same model explains 0.48 of the variation in asinh price. Twenty of the 26 inputs are
significant at 5%; 14 remain after a Holm correction for testing 26 inputs.

| What changes (others held fixed) | Price change | 95% interval |
| --- | --- | --- |
| Same hour yesterday 10% dearer | +3.4% | +2.7% to +4.1% |
| All recent price levels 10% higher (7-day volatility held fixed) | +9.1% | +8.7% to +9.5% |
| A warm day 1 °C hotter (above 18.3 °C) | +3.5% | +2.7% to +4.3% |
| A cool day 1 °C colder (below 18.3 °C) | +3.2% | +2.4% to +4.1% |
| Weekend day vs. weekday | −7.5% | −10.9% to −4.0% |
| Federal holiday vs. ordinary day | −0.4% (not significant) | −12.5% to +13.4% |
| 1,000 MW more load two and seven days earlier | −2.1% | −2.6% to −1.6% |

Price levels persist almost one for one. Heat and cold raise prices by about the same amount
per degree, a V-shape a linear model can follow only through the hand-built degree terms.
Weekends are cheaper; the 32 holiday days are too few to detect an effect. Ten inputs have a
VIF above 10 and should be read in groups. Read together, the load terms have a small negative
net coefficient: recent prices and the temperature forecast already carry the demand signal,
and on its own higher load goes with higher prices (correlation 0.27).

## 15. Combining the models (`results/combination_weights.csv`, `results/combination_robustness.csv`)

An exploratory second look at 2025, added after the main results were known. Weights are
learned on 2024 only, from each model's 2024 forecasts made by the version trained on
2022–2023, and applied to the 2025 forecasts. For a risk-neutral battery, giving the MILP
several forecasts as equally likely scenarios yields the same schedule as giving it their
average, because profit is linear in prices; the question is only the weights.

| Combination | How the weights are set (2024) | Weights: naive / LASSO / LightGBM / XGBoost / LSTM | 2025 MAE | 2025 capture | vs. ensemble | vs. LightGBM |
| --- | --- | --- | --- | --- | --- | --- |
| Ensemble | fixed | 0 / 0 / 0.50 / 0 / 0.50 | 8.89 | 90.5% | – | +$83k (+$17k to +$164k) |
| Average of the 4 ML models | fixed | 0 / 0.25 / 0.25 / 0.25 / 0.25 | 8.70 | 90.3% | −$7k (−$24k to +$16k) | +$76k (+$18k to +$158k) |
| Stack: OLS weights | OLS, asinh scale, with intercept | 0.02 / 0.21 / 0.05 / 0.28 / 0.49 | 9.60 | 90.5% | +$0.3k (−$16k to +$17k) | +$83k (+$17k to +$165k) |
| Stack: lowest-error weights | linear program, lowest MAE | 0 / 0.48 / 0.32 / 0.17 / 0.04 | 8.84 | 89.4% | −$38k (−$70k to −$3k) | +$45k (−$4k to +$122k) |
| Stack: profit-tuned weights | grid search, highest battery profit | 0 / 0.50 / 0 / 0.25 / 0.25 | 8.81 | 90.2% | −$11k (−$30k to +$15k) | +$72k (+$12k to +$155k) |

Intervals: paired 7-day block bootstrap of the 2025 profit difference.

1. **Combining pays against the model 2024 would have chosen.** LightGBM had the best 2024
   error and battery profit of the single models, so it is the honest benchmark. Three of the
   four combinations earn significantly more than LightGBM in 2025 (+$72k to +$83k), and they
   stay significant after a Holm correction for the four comparisons (adjusted p ≤ 0.024).
2. **None beats the LightGBM + LSTM ensemble.** The intervals rule out a gain of more than about
   $17k (0.5% of profit) for any of them. The ensemble's own lead is a 2025 finding: on 2024 it
   ranked below LightGBM (92.0% against 92.4%).
3. **Equal accuracy, different money, again.** The OLS-weighted combination is less accurate
   than LightGBM (MAE 9.60 against 9.02, Diebold–Mariano p = 0.014) yet earns $83k more. The
   weights chosen for the lowest 2024 error earn the least of the four: $38k less than the
   ensemble, nominally significant (p = 0.03) but not after adjusting for four comparisons
   (Holm p = 0.12), with longer bootstrap blocks, or without the winter and post-RTC+B days
   where the gap sits. Treat it as a warning that lower error need not mean more profit, not
   as a firm ranking.
4. **What the OLS weights say.** The LSTM gets the largest weight (0.49, p < 0.001): its
   forecasts are the least like the others (correlation with LightGBM 0.79) and carry
   information the others miss. LightGBM and XGBoost move almost in lockstep (correlation
   0.97), so the split between them is close to arbitrary. Treat the weights as descriptive.
5. **The 2024 forecasts are slightly flattered.** Each model's settings were chosen on 2024,
   so its 2024 forecasts look a little better than unseen ones, and the weights lean toward the
   most-tuned models. Re-learning the weights from 2024 forecasts whose settings were chosen
   on 2023 instead (`src/combination_robustness.py`) moves weight from XGBoost to LightGBM
   (OLS weights 0.01 and 0.29; the two are near-duplicates), leaves the LSTM's weight at 0.49,
   and changes the 2025 capture of the three fitted combinations by at most 0.24 points
   (90.35%, 89.18% and 90.25%).
6. The 2024 columns of the fitted combinations in `combination_weights.csv` are in-sample, and
   the profit-tuned weights were tuned for the base battery only; the grid winner beats nearby
   weightings by less than 0.1 point of 2024 capture.

## 16. Key findings

1. **Better forecasts earn more, significantly.** LightGBM + MILP earns $207k (+7%) more
   than the naive forecast in 2025 and the ensemble $290k (+10%; 95% interval $180k to
   $398k), capturing 88.1% and 90.5% of the perfect-foresight profit.
2. **The optimizer and a better forecast are worth about the same; a battery needs both.**
   Against a sensible rule of thumb (one cycle a day, charge before selling, trade only when
   the forecast spread covers losses and wear), the MILP adds $385k on the naive forecast
   (95% interval $167k to $781k), and switching to the ensemble adds $290k. The difference
   between the two gains is not significant; together they add $674k (+28%). Against the
   cruder simple rule the optimizer looked twice as valuable ($682k), but that rule loses
   money on 40 days even with perfect prices (section 2b).
3. **Ranking the hours beats minimizing error.** Daily regret tracks hour-ranking accuracy
   (−0.67) far more than MAE (+0.29). On 2025-05-07 LASSO under-forecast the evening peak
   by 36% but placed it in the right hour and earned 90% of the perfect-foresight profit;
   naive matched the peak price but one hour late and earned 73%.
4. **Equal accuracy, different money.** LightGBM and XGBoost are statistically equally
   accurate, but LightGBM earns $61k more; the ensemble is no more accurate than LightGBM
   but earns $83k more. Both gaps are significant. Among the combinations, the OLS-weighted
   one is less accurate than LightGBM yet earns $83k more (section 15).
5. **Price level matters once trading has a cost.** With high wear cost ($20/MWh) the
   predicted spread must clear the cost before the MILP trades, so a model that compresses
   peaks (LASSO) falls to 42% while LightGBM keeps 59%.
6. **Combining forecasts is the robust choice.** Three of four combinations with weights set
   on 2024 earn significantly more than LightGBM, the single model 2024 would have chosen
   (+$72k to +$83k), and none beats the LightGBM + LSTM ensemble. The ensemble is best or
   within 1.6 points of the best single model in all nine battery scenarios, and the top earner
   of the five forecasts run at HB_WEST, while the
   best single model changes: LightGBM and LASSO tie at HB_NORTH, the LSTM leads at HB_WEST.
   Combining more models improves accuracy (lowest MAE: the four-model average, 8.70) more
   than it improves profit.
7. **Linear models are fragile in volatile markets.** LASSO matches LightGBM at HB_NORTH
   but falls below naive at the wind-driven West hub.
8. **Recent prices are the key data source.** Removing price history costs $550k and the
   calendar is worth $86k; weather and load add no measurable profit once recent prices
   are known. Renewable forecasts are the most promising addition (+0.9 points).
9. **Point-in-time data and a validation year both matter.** A three-week weather leak in
   the validation year overstated LightGBM by 1.5 points; skipping validation makes
   default LASSO earn nothing and the LSTM overfit.

## 17. Figures (`figures/`)

| File | What it shows |
| --- | --- |
| `fig0_price_timeseries.png` | Daily mean and maximum price 2022–2025 with the train / tune / test periods |
| `fig0b_price_distribution.png` | Distribution of hourly prices (log scale): median $26, 99th percentile $320 |
| `fig1_hockey_stick.png` | Price vs. ERCOT load: flat until load nears the peak, then spikes (why a non-linear model helps) |
| `fig2_capture_by_model.png` | % of perfect-foresight profit by forecast, MILP vs. the rule of thumb |
| `fig3_error_vs_profit.png` | Daily regret vs. hour-ranking accuracy and vs. MAE |
| `fig4_example_day.png` | 2025-05-07: prices and MILP schedules for perfect foresight, LASSO and naive |
| `fig5_monthly_profit.png` | Monthly 2025 profit, perfect foresight vs. ensemble |
| `fig6_sensitivity.png` | Capture rate across battery duration, efficiency, wear-cost and starting-charge scenarios |
| `fig7_ablation.png` | Profit when each group of variables is removed |
| `fig8_profit_bridge.png` | Profit bridge: rule of thumb on yesterday's prices, + MILP, + better forecast (ensemble), up to perfect foresight |
| `fig9_error_heatmap.png` | Ensemble mean absolute error by month and hour of day, 2025 |
| `fig10_pipeline.png` | The six-stage pipeline: data, inputs, forecasts, decide, settle, evaluate, with the tools used |
| `shap_importance.png` | LightGBM feature importance (SHAP) |
| `pca_scree.png`, `pca_loadings.png` | PCA of the 27 continuous features |
| `milp_formula.png` | The battery MILP |
| `ols_drivers_summary.png` | OLS of price on 26 inputs, statsmodels table with R² and p-values highlighted |
| `combination_ols_summary.png` | OLS combination weights of the five forecasts (2024) |
| `model_regressions.png` | Each model's own Mincer–Zarnowitz regression and R², side by side |
| `robustness_hb_west/figures/` | SHAP chart for the HB_WEST LightGBM |

## 18. Caveats

Idealized day-ahead energy arbitrage at one hub (no real-time or ancillary-service revenue,
no grid fees, no degradation over time, perfect execution, price taker); assumed battery
parameters, covered by the sensitivity runs; each day starts and ends at a fixed charge
level rather than carrying energy between days; 2025 was calmer than the training years
(mean price $33 vs. $55–65), so absolute profits are year-specific while the model
comparison is like-for-like; the last 27 test days follow ERCOT's RTC+B redesign; day-before
wind and solar forecasts are unavailable before 2024, so the main models use the 48-hour
temperature forecast plus observed weather from two days earlier. The combinations,
scorecard, OLS drivers and the rule-of-thumb benchmark were added after the main 2025
results were known: they are an exploratory second look at the test year, and no model was
selected on 2025. The MILP is solved to HiGHS's default 0.01% optimality gap; solving exactly
changes XGBoost's 2025 profit by $522 (0.02 points; its gap to LightGBM becomes $60k instead
of $61k) and no other reported number or ranking.

## 19. Where the remaining profit is lost, and two dynamic variants (`results/regret_*.csv`, `results/dynamic_tests.csv`)

Added for the final report (`src/regret_analysis.py`, `src/dynamic_tests.py`; figures from `src/report_figures.py`
in `figures/report/`). Regret = perfect-foresight MILP profit minus realized profit, per day, 2025.

| Setup | Annual regret | Median day | Worst 10% of days | Losing days |
|---|---|---|---|---|
| Rule of thumb, naive | $993,207 | $1,131 | 54.0% | 29 |
| MILP, naive | $608,569 | $650 | 50.1% | 27 |
| MILP, LightGBM | $402,049 | $416 | 52.7% | 21 |
| MILP, ensemble | $319,043 | $379 | 44.5% | 18 |

Ensemble + MILP by season: winter (Dec–Feb) 83.9% capture, $110,887 regret; spring 89.1%, $111,194; summer 97.7%,
$21,266; autumn 89.6%, $75,695. November–March holds 62.8% of all regret; December captures 72%, January 80%,
June–September 95–99%. The 19 spike days (top 5% by spread) hold 25.3% of perfect-foresight profit and are captured at
98.8%. By size of the day's opportunity (fifths of days by perfect-foresight profit), the smallest fifth captures 54.0%,
holds 20.6% of regret and all 18 losing days.

Dynamic variants (ensemble unless stated): a rolling 48-hour plan that carries charge across midnight earns $3,029,274
(−$23,825 vs the daily reset; D+1 = D's forecast repeated); with perfect foresight it earns $3,410,628 (+$38,486 vs
$3,372,141), the upper bound on carrying charge. Planning with a higher wear cost but settling at $5: $7.5 → $3,022,493
(17 losing days), $10 → $2,878,622 (9), $15 → $2,423,019 (4), against $3,053,099 (18) at $5. These analyses were added
after the main 2025 results; no model setting changed.

Appendix tables of the final report (yearly price statistics, regret by month, weekday and top-10 days, the two example
days, the tornado values and the full sensitivity table) are written by `src/appendix_figures.py` to
`results/appendix_tables.json`; appendix figures are in `figures/report/app_*.png`.

## 20. Checks added after the 30-grader review (`results/review_checks.json`, `results/ablation_check.csv`)

Written by `src/review_checks.py` and `src/ablation_check.py`; all reuse saved forecasts except the ablation, which retrains LightGBM.

- **Selection range.** The 2024 rule (best 2024 profit or MAE among single models) picks LightGBM: forecast gain +$207k, total +$591k (+25%) vs +$290k / +$674k (+28%) with the ensemble. Among fixed combinations both rules pick the four-model average (90.3% in 2025). Rank correlation of profit shares 2024 vs 2025: 0.68 (ten forecasts); single ML models keep their order.
- **Second year (2024, models trained on 2022-23; in-sample for settings).** Optimizer on naive +$529k ($257k to $1,012k), ensemble forecast with MILP +$146k ($56k to $248k), both +$675k; ensemble 92.0% of $4.59M; regret $367k.
- **Cycles and gross margin (2025).** MILP ~449-454 full cycles a year (MWh sold / 189.7), rule of thumb ~342-346. Ensemble + MILP: gross $3.96M ($39.6/kW) before $0.91M wear.
- **Daily risk.** Worst day / CVaR(5%, mean of worst 18 days): naive + rule -$13,306 / -$2,801; naive + MILP -$4,973 / -$2,050; ensemble + MILP -$2,346 / -$808.
- **December.** Ensemble capture Nov 83.2%, Dec 1-4 67.0%, Dec 5-31 73.2%: December was weak before RTC+B too.
- **Regret range.** $319,043 (week-block 95% range $251k to $392k).
- **Wear matrix (ensemble, plan x settle at $0/5/10/20).** Diagonal best in every column; plan $5 when true $20 loses $0.50M; plan $10 when true $5 loses $0.17M. Cycles: 676 / 454 / 352 / 158 for plan $0 / 5 / 10 / 20.
- **Tests.** Ensemble vs XGBoost DM p = 0.58, profit +$144k ($57k to $236k). Holm over nine profit comparisons: all significant ones stay significant (adjusted p <= 0.022).
- **Error correlation with LightGBM.** LSTM 0.97 (2024) / 0.85 (2025); XGBoost 0.99 / 0.98.
- **Bias (2025).** ML forecasts run $2.2-2.8/MWh low on average (LASSO $4.7), $3.6-5.6 low at HE18-22 (LASSO $9.6).
- **Day level (2,082 forecast-days).** Spearman with share lost: hour ranking -0.67, MAE / day's spread +0.56, MAE +0.29.
- **No-trade threshold.** Skipping days with forecast profit < $1,500 skips 8 days, losing days 18 -> 14, costs $7k.
- **Ablation with ranges.** 2024: price history -$1.14M, calendar -$130k, temperature forecast -$99k ($7k to $259k), load +$21k (n.s.), observed weather +$9k (n.s.). 2025: price history -$550k, calendar -$86k, load +$60k (+$1k to +$140k), temperature +$8k, weather +$6k.
- **Autocorrelation (`results/pacf.csv`, `src/pacf_analysis.py`, report Appendix L).** Hourly asinh price 2022-2024 (n = 26,136): ACF 0.94 at 1 h, 0.81 at 24 h, 0.70 at 168 h; PACF spikes around lags 23-25 (+0.25, -0.19, -0.50) and 47-49 (-0.21 at 49), smaller at later daily lags. Supports the same-hour D-1, D-2 and D-7 price lags.
- **Principal component regression (`results/experiment_pcr.csv`).** 10 PCs (90% of variance of 27 standardized inputs): 85.6% capture, $79k below LASSO; reported in Appendix L as tested, not adopted.
