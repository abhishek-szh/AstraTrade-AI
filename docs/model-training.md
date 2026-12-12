# Model training

```powershell
.venv/Scripts/python.exe -m astra research --csv candles.csv --model logistic --record artifacts
.venv/Scripts/python.exe -m astra research --csv candles.csv --model lightgbm --record artifacts
.venv/Scripts/python.exe -m astra research --csv candles.csv --model xgboost --record artifacts
```

The feature buffer computes trailing returns, volatility, normalized ATR and RSI, a MACD line, moving-average spread, log volume change and traded-value proxy, regime and local time. Missing OHLC extrema and volume are explicitly flagged. The label compares the next two opens. Five expanding folds use a two-observation training gap and fit preprocessing within each fold. The fixed 0.55 threshold and fixed model parameters avoid tuning on reported folds.

Each JSON report records data fingerprint, costs, feature settings, dates, seed, probability calibration, fold Brier scores, change in the latest fold, and after-cost strategy results. Compare with cash, buy-and-hold, moving average and momentum. The reported candidate screen requires 500 holdout predictions, at least one percentage point above the best baseline and at most 10% drawdown. Keep an untouched dataset and rerun regressions before proposing simulated deployment. The registry stores reports only. It does not store or load executable model artifacts. There is no automatic promotion.

