# Sophy Quant v0.1: paper-first systematic options engine

**Status:** Runnable research/paper execution prototype, NOT production-ready live trading. Live order submission is intentionally disabled. No credentials included.

## Setup
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
python main.py --demo
```

For authenticated market data, obtain an Upstox access token from your own developer app, put it in `.env`, and run `python main.py --live-data`. Never paste the token into chat or commit `.env`. The engine polls 1-minute intraday candles via Upstox V3 and aggregates them into 3-minute bars. For robust continuous streaming, upgrade to the official MarketDataStreamerV3 SDK and portfolio order stream.

## Strategy (illustrative, not validated)
* Uses completed 3-minute bars only.
* Breakout: close above prior 20-bar high, EMA9 > EMA21, close above EMA9, volume > 1.2x previous 20-bar mean (when volume exists).
* Breakdown: symmetric short signal (translated to long PE).
* Stop: previous 5-bar low/high. Target: 2R underlying move.
* Signal includes timestamp, stop, target, invalidation, and cancellation reason.
* Paper executor simulates buying a contract only when you supply a valid option instrument key and option quote; **index points are never mistaken for option rupees**.
* Position sizing uses contract premium, lot size, and a conservative 100%-premium-loss worst case; if account cannot afford a whole lot within risk cap, **no trade**.
* Fills, exits and P&L are paper estimates. No claims of backtested profitability.

## Safety
Paper only. No auto-trading real funds. Paper stop and target are checked on each polling iteration; real fills can slip, gaps and disconnects can cause much worse losses. A production system requires order state reconciliation, broker-side protective orders when supported, static-IP/SEBI/exchange compliance, correct instruments and lot sizes, time synchronization, holidays, tick feeds, alert delivery, logging, restart recovery, and independent testing.

## Files
`main.py` demo, candle ingestion and signals; `engine.py` strategy and risk checks; `tests.py` unit tests. `logs/` contains locally generated signals. Run `python tests.py`.


## AI Market Observer (v0.2)

This version adds a **read-only** observer that logs a feature snapshot for every newly completed 3-minute candle to `logs/observations.jsonl`. It tracks trend (EMA alignment), volatility expansion, breakouts, returns, candle position and volume anomalies. It is *not* a predictive model until you train one. Candle-based polling is **not tick-by-tick WebSocket monitoring**.

To train an experimental random-forest classifier using your own historical 3-minute OHLCV CSV (`time,open,high,low,close,volume`):

```bash
python main.py --train-ai historical_3min.csv
```

This uses a chronological 80/20 split and purges overlapping training labels at the boundary. It prints accuracy and the majority-class baseline. It does **not** establish a trading edge or measure trading profitability. Obtain a sufficiently large, legally accessible multi-session dataset before training.

To load the resulting local model for **read-only** observations, set `AI_MODEL_PATH=models/market_model.joblib` in `.env` and run `python main.py --live-data`. Never load untrusted joblib files. If the model isn't set, the observer still records rule-based market-state features.

**Safety:** This project never submits broker orders. AI scores are never permission to trade. A future execution module must require independent validation, broker reconciliation, exchange-compliant API setup, and a hard risk gate.

## Three-month historical data pipeline (v0.3)
Upstox Historical Candle V3 supports 3-minute candles with at most one month per request. The downloader requests 25-day chunks, merges, deduplicates, sorts, checks OHLC integrity, and saves one CSV per index. Missing/short sessions are reported, not invented. Exchange holidays and non-standard sessions require manual review.

Set `UPSTOX_ACCESS_TOKEN` in your local `.env` and supply **verified** index instrument keys from Upstox's instrument master (do not guess):

```bash
python history_pipeline.py --sensex-key 'YOUR_VERIFIED_BSE_INDEX_KEY' --nifty-key 'YOUR_VERIFIED_NSE_INDEX_KEY' --start 2026-07-15 --end 2026-10-15 --train
```

This saves CSV files in `data/` and independent research-only Random Forest models in `models/`. It **does not** place trades or imply profitable performance. Model metrics use a single chronological holdout and need proper walk-forward testing, realistic fills, fees, and out-of-sample verification before any live use. Do not commit `.env` or downloaded licensed market data.

## Candle-by-candle simulation (v0.4)

Run against real Upstox historical CSVs downloaded with `history_pipeline.py`:

```bash
python simulate.py --sensex data/sensex_3min_2026-07-15_2026-10-15.csv --nifty data/nifty_3min_2026-07-15_2026-10-15.csv
python simulate.py --sensex data/sensex_3min_2026-07-15_2026-10-15.csv --nifty data/nifty_3min_2026-07-15_2026-10-15.csv --ai
```

Signals use only completed bars. Entry is at the following candle's open; exits use structural stop, 2R target, time limit or session boundary. When both stop and target occur within a candle, stop is assumed first. The AI mode trains only on the earlier 65% of candles, then filters signals in the remaining 35%. Results are **underlying-index points**, not tradeable option P&L. A credible option backtest needs historical strike-specific bid/ask, lot sizes, contract availability, fees, slippage, and expiry handling. The simulation never places broker orders.

## v0.5 Interactive Replay Console

Run `streamlit run dashboard.py` and open the displayed local URL. Select **Simulation**, upload a 3-minute OHLCV CSV, and use Play, Pause, Step, Reset, Seek and playback speed. Only candles up to the replay cursor are shown, and rules signals are evaluated on those revealed candles. Switching to **Real market (read-only)** shows a deliberately disconnected monitoring placeholder: **no brokerage orders are possible from this dashboard**. The replay UI is not an execution backtest; use `simulate.py` for point-based backtests.

## v0.6 Interactive candlestick and portfolio replay

Launch with `streamlit run dashboard.py`. Upload at least 300 three-minute candles. Select Rules-only or AI-filtered, then play, pause, step, reset, or seek through the chronological test segment. The candlestick chart shows only revealed candles and marks simulated entries/exits. The AI panel reports market state and, when selected, probabilities from a model trained only on the preceding historical segment. The portfolio panel displays realized index-point results, an indicative open-position mark, drawdown, win rate, equity curve, and trade ledger. Seeking backward reconstructs past state, rather than rerunning training on future data.

**Limitations:** This is an underlying-index point replay, NOT historical option pricing or executable rupee returns. The strategy is unvalidated; no real orders, WebSocket streaming, or true option P&L are implemented. The first 65% of uploaded candles is reserved for model training and warmup, and replay controls operate on the remaining segment.

## Institutional-style desk interface (v0.7)

Launch with `streamlit run desk.py`. This is a research workstation with dark terminal styling, historical candle playback, chart markers, AI surveillance, risk-status panel, trade blotter, equity curve and diagnostics. **LIVE MONITOR is a disconnected placeholder. Live order execution is not implemented.** The dashboard displays underlying-index-point results, not actual option P&L. This is not an HFT engine, exchange-grade order book, or institutional execution system.

### Virtual INR wallet (v0.8)
In `desk.py` REPLAY mode, click **＋ ₹1,000 ADD FUNDS** to increase the virtual wallet. **RESET WALLET** clears deposits. The wallet reserves ₹1,000 for each accepted proxy trade and releases it on close. Seeking backwards recomputes the wallet at that timestamp. Wallet P&L is a *demonstration proxy* converting underlying index points at ₹1/point, **not** an option premium or realistic INR trade P&L. Wallet is session-only; it never moves actual money. The historical strategy trade log remains separate and can contain trades rejected by the wallet.
