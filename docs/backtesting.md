# Backtesting

```powershell
.venv/Scripts/python.exe -m astra backtest --csv candles.csv
.venv/Scripts/python.exe -m astra backtest --csv candles.csv --fee-bps 50 --slip-bps 30
```

Use ordered, timezone-aware closed bars for one equity. The CSV schema is `timestamp,instrument,open,close` with optional `high,low,volume`. A decision at close can fill at the next bar open. Forward paper instead fills a prior intent at a later observed closed price, with an age check on the incoming candle and expiry across gaps. No model sees the filling bar when generating the prior intent.

Return and maximum drawdown use estimated net liquidation value. The report includes daily-equity Sharpe and Sortino using a 252-session annualization and zero risk-free rate, turnover, exposure by bar, round-trip win rate, and CAGR for at least a year. A seeded five-session block bootstrap provides a descriptive return interval when at least 30 daily observations exist. The interval is sensitive to the sample, cost and block assumptions.

Costs model combined proportional fees, a floor and adverse slippage. Broker-specific charges, liquidation feasibility, partial fills, bid-ask queueing, price bands and settlement holds require additional evidence and implementation. Run higher-cost scenarios to measure sensitivity. For empirical comparisons, use permitted data, account for splits/dividends, document missing bars, and select instruments point-in-time. A single hand-picked surviving equity is insufficient to establish an edge.

