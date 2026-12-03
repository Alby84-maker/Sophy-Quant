# Real historical option-price replay

Upstox's expired-option contracts and expired historical candle endpoints are restricted to **Upstox Plus** (the broker plan, not ChatGPT Plus). See:
- https://upstox.com/developer/api-documentation/get-expired-option-contracts/
- https://upstox.com/developer/api-documentation/get-expired-historical-candle-data/

For each historical expiry, obtain the actual expired option contracts and three-minute OHLCV data with your own authenticated Upstox API account. Do not paste access tokens into chat or commit them to GitHub.

Prepare a `contracts.csv` with columns:
`instrument_key,symbol,underlying,expiry,strike,type,lot_size,csv_path`

Each option CSV must contain `time,open,high,low,close,volume`, with timestamps matching the underlying 3-minute bars. Paths can be absolute or relative to the working directory.

Example:
`python options_replay.py --index SENSEX --index-csv data/sensex_3m.csv --contracts data/contracts.csv --wallet 5000 --risk-fraction 0.01`

This deliberately uses **actual option OHLC data only** and rejects unaffordable contracts. A 1% maximum premium-at-risk budget on ₹5,000 is ₹50, so it is entirely possible for no index-option trades to qualify. Never relax this automatically just to produce a trade.

Note: The simulator does not yet model bid/ask spread, exchange charges, STT, taxes, liquidity, or fill probability. A zero-trade outcome is not a software failure.
