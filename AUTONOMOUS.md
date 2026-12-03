# v1.1 — autonomous historical paper agent

`autonomous.py` is the new chronological multi-index agent. It trains separate models on the first 70% of each index series, evaluates a chronological holdout within that training period, and abstains if the model fails the majority baseline. The remaining 30% is replayed without refitting. This is a preliminary filter, not a production validation criterion.

Install requirements, then configure `.env` locally with your Upstox access token and verified instrument keys. Do not share tokens. Download historical index candles using `history_pipeline.py --start YYYY-MM-DD --end YYYY-MM-DD`. Supply actual historical option OHLC CSVs and the contract manifest described in OPTION_DATA_GUIDE.md. Run from the project directory:

```
python autonomous.py --sensex data/sensex.csv --nifty data/nifty.csv --contracts contracts.csv --capital 5000
```

Outputs: trades.csv, events.jsonl, report.json. Default maximum premium loss 0.5% per trade, daily loss budget 1%, two entries per day, one shared position. These conservative defaults may reject every available lot. Do not increase risk merely to force trades. The rules-only switch is a research comparison, not a validated strategy. Synthetic data must be explicitly labelled with --synthetic.

Tests: `python -m unittest test_agent -v`. Synthetic model accuracy 44.88%, majority baseline 68.29%; the agent correctly abstained. Execution tests use fictional option candles and lot sizes. No real market data or credentials were available. Live data polling in main.py remains read-only; autonomous live paper execution, broker order routing, persistent recovery, walk-forward evaluation, quote-level fills and production deployment are not implemented. OHLC replay cannot guarantee fill prices; missing option data halts new entries, and an unresolved position is reported. No broker orders are sent.
