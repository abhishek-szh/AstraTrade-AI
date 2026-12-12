# User guide

Open the [paper terminal](http://127.0.0.1:8766) and sign in. Run the demo to populate the account or replay your own licensed candles through `python -m astra paper --csv candles.csv`.

On the dashboard, choose **Run demo** or **Replay CSV** to create a fresh ₹1,000 paper ledger and watch its strategy execute. CSV replay accepts up to 5,000 ordered rows for one NSE equity. Each run keeps its own `paper-run-*.sqlite` file. After restarting the server, set `ASTRA_DB` to that file to reopen it.

**Market & equity** switches between candles and net liquidation value. For old bar data without recorded extrema, the candle body provides the displayed bounds. **Strategy & risk** shows the baseline target, available paper execution controls and the active position. **Executed trades** shows signed paper fills and fees. **Performance** shows after-cost results and measured runner latency. **Training history** displays recorded offline evaluations from the reports directory.

Use **Reconcile** to compare cash and holdings against fills. Use **Emergency stop** to clear new intent and stop fills. For a fresh ₹1,000 simulation, create a separate ledger. The market-data token, sandbox token and terminal password belong only in their respective backend process environment.

Run `python -m astra daily-report --db paper.sqlite` to export daily opening equity, closing equity, net P&L, fills and fees in integer paise.

