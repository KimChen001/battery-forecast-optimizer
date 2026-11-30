# Battery Forecast Optimizer

15.774 / 15.780 AI for Operations · Final project, Group 6 · December 2026

<p align="center">
  <a href="Group6_Final_Presentation_22slides.pdf"><img src="docs/slide-summary.png" width="49%" alt="Slide 2: executive summary and 2025 profit of one battery by setup"></a>
  <a href="Group6_Final_Presentation_22slides.pdf"><img src="docs/slide-value-bridge.png" width="49%" alt="Slide 12: from the rule-of-thumb benchmark to daily perfect foresight"></a>
</p>

We forecast next-day hourly electricity prices at ERCOT's North hub and turn each forecast into a charge and discharge plan for a 100 MW / 200 MWh battery with an optimization model. Replayed on every day of 2025, the system earns $3.05M, 90.5% of what a daily plan with perfect knowledge of prices could earn, and $591k–$674k (25–28%) more than a simple rule of thumb on yesterday's prices. A better forecast adds $330k and planning with the optimizer adds another $344k.

Contents · [Task and data](#task-and-data) · [Models and results](#models-and-results) · [Forecast first, then optimize](#forecast-first-then-optimize) · [Run the code](#run-the-code) · [Repository map](#repository-map) · [Limitations](#limitations)

Documents · [Final report (PDF)](Group6_Final_Report.pdf) · [Slides (PDF)](Group6_Final_Presentation_22slides.pdf) · [Short explainer](Group6_Project_Explained.pdf) · [All results](RESULTS.md) · [Data and features](docs/data.md) · [Release v1.0](https://github.com/KimChen001/battery-forecast-optimizer/releases/tag/v1.0)

## Task and data

| | |
|---|---|
| Decision | Each morning by 10:00, how much the battery charges and discharges in each hour of the next day (ERCOT day-ahead market, HB_NORTH) |
| Data | ERCOT hourly day-ahead prices and load, Open-Meteo weather and temperature forecasts, January 2022 – December 2025 (35,064 hours) |
| Split | Train 2022–2023 · tune 2024 · test 2025 (365 daily decisions); every input is known at 10:00 the day before |
| Pipeline | 29 inputs → five forecasting methods and a 50/50 LightGBM + LSTM blend → mixed-integer optimization (open-source HiGHS solver) → settle at actual prices |
| Benchmarks | Floor: yesterday's prices with a simple rule of thumb · ceiling: daily perfect hindsight |
| Metrics | MAE and wMAPE for the forecasts; profit and share of the perfect-hindsight profit for the decisions |

## Models and results

Every forecast on all 8,760 hours of 2025, each feeding the same optimizer.

| Forecast | MAE ($/MWh) | wMAPE | Hour ranking | Profit | Share of best |
|---|---:|---:|---:|---:|---:|
| Copy yesterday | 11.61 | 35.3% | 0.72 | $2.76M | 82.0% |
| LASSO | 9.37 | 28.4% | 0.78 | $2.97M | 88.0% |
| LightGBM | 9.02 | 27.4% | 0.81 | $2.97M | 88.1% |
| XGBoost | 8.98 | 27.3% | 0.80 | $2.91M | 86.3% |
| LSTM | 10.14 | 30.8% | 0.75 | $2.91M | 86.2% |
| Ensemble (LightGBM + LSTM) | 8.89 | 27.0% | 0.81 | $3.05M | 90.5% |
| Perfect hindsight | – | – | – | $3.37M | 100% |

<p align="center"><img src="figures/report/fig5_mae_vs_profit.png" width="80%" alt="Forecast error against profit share for ten forecasts in 2025"></p>

Forecasts that cannot be told apart on accuracy still earn different amounts: LightGBM earned $61k more than XGBoost, and the ensemble $83k more than LightGBM. What matters is whether a forecast puts the cheap and expensive hours in the right order, not how small its average error is. Equal-weight combinations were the best forecast or within 1.6 points of it in nine battery designs and at a second hub, while LASSO alone fell below copying yesterday at the windier West hub.

## Forecast first, then optimize

The value of each part is measured by changing one thing at a time, in the order of the daily workflow.

<p align="center"><img src="figures/report/fig7_upgrades.png" width="70%" alt="2025 profit: baseline, our forecast model, our forecast model with the optimizer, and the perfect-hindsight ceiling"></p>

| Step | Price forecast | Plan | 2025 profit |
|---|---|---|---:|
| Baseline | Yesterday's prices | Rule of thumb | $2.38M |
| Our forecast model | Ensemble | Rule of thumb | $2.71M (+$330k) |
| Our forecast model + optimizer | Ensemble | Optimizer | $3.05M (+$344k) |
| Ceiling | Actual prices, known only afterwards | Optimizer | $3.37M |

In the other order the optimizer adds $385k and the forecast $290k. In every check (2024, the West hub and nine battery designs) the optimizer adds at least as much as the forecast. The main cost of putting this in place is building and maintaining the forecasting models and setting up the optimizer for the battery and its bidding process; the report does not price it. Bootstrap ranges, statistical tests and the sensitivity analysis are in the [report](Group6_Final_Report.pdf) and [RESULTS.md](RESULTS.md).

## Run the code

Tested with Python 3.13. The raw ERCOT and Open-Meteo files are included in `data/raw/`.

```bash
git clone https://github.com/KimChen001/battery-forecast-optimizer.git
cd battery-forecast-optimizer
python -m pip install -r requirements.txt
python -P run_all.py --skip-download
```

This rebuilds the features, trains every model, runs the 2025 backtests and writes `results/` and `figures/`. It takes about 10–15 minutes on a laptop CPU and needs no GPU or commercial solver. Without `--skip-download` it first fetches any missing raw files. The LSTM can vary slightly across machines. `src/report_figures.py` and `src/appendix_figures.py` redraw every figure in the report.

## Repository map

| Path | Contents |
|---|---|
| `run_all.py` | One command to rebuild everything |
| `src/download_data.py` · `build_dataset.py` · `features.py` | Raw data, one hourly table, 29 inputs known at bid time |
| `src/forecast_*.py` · `combine_forecasts.py` | Copy yesterday, LASSO, LightGBM, XGBoost, LSTM and their combinations |
| `src/battery.py` · `backtest.py` | Optimizer and rule of thumb; plan every 2025 day and settle at actual prices |
| `src/analysis.py` · `review_checks.py` · `ablation_check.py` · `pacf_analysis.py` | Tests, sensitivity, risk, input ablation, autocorrelation |
| `src/report_figures.py` · `appendix_figures.py` | Every figure in the report |
| `results/` · `figures/` | Forecasts, backtests and test statistics; all charts |
| [`RESULTS.md`](RESULTS.md) | Every number in the report, with the file it comes from |
| [`docs/data.md`](docs/data.md) | Data columns, leakage rule, features and data checks |
| `ERCOT_Battery_Arbitrage.ipynb` | Notebook that rebuilds and checks the main results |
| `robustness_hb_west/` | The same pipeline at the West hub |

## Limitations

- One test year (2025), calmer than 2022–2023. The 2024 check reuses the tuning year, and the rule-of-thumb benchmark was set after a first look at 2025.
- Idealized trading: day-ahead energy only, settled at the hub price, every bid filled and no effect on market prices.
- The $5/MWh wear cost is an assumption; the plan runs about 454 full cycles a year, which may exceed a battery warranty.
- The models are trained once and not updated during 2025, and they lack ERCOT's own load, wind and solar forecasts and gas prices.

Team · Zhixin Chen, Howard Chuang, Achille Jacheet, Michelle Lin, Joshua Yang
