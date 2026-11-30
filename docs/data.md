# Data, features and data quality

Details behind the [README](../README.md): where each column comes from, the leakage rule, the 29 features and the data checks.

## Data

`data/processed/ercot_hb_north_hourly.csv` — one row per delivery hour, 2022-01-01 to
2025-12-31, 35,064 rows.

| Column | Meaning | Source |
| --- | --- | --- |
| `ts_utc` | Hour start in UTC (join key) | derived |
| `ts_local`, `date_local`, `he`, `repeated` | Central time hour start, operating day, ERCOT hour ending (1–24), repeated fall-back hour flag | ERCOT |
| `price` | HB_NORTH day-ahead settlement point price, $/MWh (target) | [ERCOT NP4-180-ER](https://www.ercot.com/mp/data-products/data-product-details?id=NP4-180-ER) |
| `load_ercot`, `load_ncent` | Actual hourly load, MW: ERCOT total and North Central zone (Dallas–Fort Worth) | [ERCOT native load archive](https://www.ercot.com/gridinfo/load/load_hist) |
| `temp_fc_d1` | Dallas temperature forecast issued 24 h before (GFS), °C. Late hours of day D are issued after the bid deadline, so `features.py` uses the 48 h forecast instead | [Open-Meteo Previous Runs API](https://open-meteo.com/en/docs/previous-runs-api) |
| `wind_fc_d1`, `solar_fc_d1` | Day-before wind and solar forecasts; only from 2024-01-19 | Open-Meteo Previous Runs API |
| `temp_obs`, `rh_obs`, `wind_obs`, `solar_obs`, `cloud_obs` | Near-observed weather (stitched first forecast hours); not known at bid time, used only lagged | [Open-Meteo Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api) |

Weather points: Dallas 32.78 N, 96.80 W (HB_NORTH); Midland 31.99 N, 102.08 W (HB_WEST);
West Texas wind belt 32.47 N, 100.41 W (48 h wind/solar forecasts, 2024–2025 only).

**Leakage rule.** Forecasts for day D are made on the morning of D-1, before day-ahead bids
for D close at 10:00. Every input must be available by then:

| Input | Value used for day D | When it becomes available | Known before the bid? |
| --- | --- | --- | --- |
| Day-ahead prices | Through D-1 | D-1's prices clear on the afternoon of D-2 | Yes |
| ERCOT load | Through D-2 | After each operating day; we skip D-1 entirely for a full day of margin | Yes |
| Temperature forecast | Issued 48 h before each hour of D (GFS) | GFS runs every 6 h; a 48 h-ahead run for any hour of D is out by early D-1 | Yes |
| Observed wind, solar, temperature | Same hour of D-2 | Once the hour has passed | Yes |
| Gap filling for the temperature forecast | Observed temperature, same hour of D-2 | Once the hour has passed | Yes |
| Calendar (hour, weekday, holiday, season) | Day D | Always | Yes |

## Features (`data/processed/features.csv`)

One row per operating day × hour ending (24 per day; daylight-saving days normalized),
34,896 rows, split train 2022–2023 / tune 2024 / test 2025. Target `price` (models are
fit on `price_asinh`).

| Group | Features |
| --- | --- |
| Price history (through D-1) | `price_lag1d`, `price_lag2d`, `price_lag7d`, `price_samehour_7d_mean`, `price_d1_mean`, `price_d1_max`, `price_d1_min`, `price_d1_spread`, `price_7d_std` |
| Load (through D-2) | `load_lag2d`, `load_lag7d`, `load_d2_mean`, `load_d2_max` |
| Temperature forecast for D (48 h ahead) | `temp_fc`, `cooling_deg`, `heating_deg`, `temp_fc_daymax`, `temp_fc_daymin` |
| Observed weather (D-2) | `wind_obs_lag2d`, `solar_obs_lag2d`, `solar_obs_d2_mean` |
| Calendar | `hour_sin`, `hour_cos`, `dow`, `is_weekend`, `is_holiday`, `month`, `doy_sin`, `doy_cos` |

`temp_fc_filled` = 1 for the 523 hours where the forecast archive gap was filled with the
observed temperature at the same hour two days earlier. PCA and LASSO use the 27 continuous features (no raw `dow`, `month`).

## Data quality (`data/processed/qa_report.txt`)

- No missing or duplicate hours; daylight-saving days have 23 hours (4 days) or 25 hours (4 days).
- The 48 h temperature forecast is missing for 2023-12-29 to early 2024-01-20 and the last hours
  of 2025; filled with the observed temperature at the same hour of D-2 (known at bid
  time) and flagged.
- Prices: median $26/MWh, max $4,200 (Aug 2023), 92 hours above $1,000, 6 negative hours.
- Spikes dominate: the top 5% of days hold 47% of all daily max–min spread; the largest
  cluster is the August 2023 heat wave (24 of those 74 days), so results are reported with and without spike days.
