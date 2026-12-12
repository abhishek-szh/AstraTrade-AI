# Risk controls

The paper ledger starts at ₹1,000, compounds sale proceeds net of simulated fees and accepts only one NSE equity per session. It reserves price plus fees before permitting a buy and permits sells only against owned shares. Use these environment variables when creating a ledger:

| Setting | Default |
|---|---:|
| ASTRA_EXPOSURE_BPS | 10000 |
| ASTRA_DAILY_LOSS_BPS | 10000 |
| ASTRA_DRAWDOWN_BPS | 10000 |
| ASTRA_ORDERS_PER_MINUTE | 10 |

One basis point is 0.01%. Daily loss uses the preceding session's ending liquidation value and NSE local date. Drawdown uses the historical equity peak and the starting allocation. Risk-limit breaches persist a halt and clear pending intent. Emergency stop and reconciliation use the same transaction boundary. Holdings remain marked, and exit execution after a stop is outside the current paper policy. Separate sessions use separate files. A ledger is software isolation and does not constrain what a real broker account can borrow or spend.

