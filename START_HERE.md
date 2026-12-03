# Sophy Quant v1.0 — offline research release

Windows: install Python 3.11 or 3.12, extract the ZIP, open PowerShell in this folder and run:

```
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run desk.py
```

Choose Synthetic demo for immediate offline playback or Historical CSV for real data. Synthetic prices are fictional. Wallet remains an index-point proxy, not actual options P&L. For genuine option premium replay see OPTION_DATA_GUIDE.md. No real orders are supported.

To restore real historical data, copy .env.example to .env locally, set your current Upstox token and verified instrument keys, then run history_pipeline.py with --start, --end and --train as described in README.md. Do not share tokens. Live read-only polling is available via main.py --live-data; the desk live monitor remains a placeholder. API connectivity has not been verified in this environment.

Tests: python -m unittest tests test_wallet test_upgrade -v. Eight passed in the build environment. Streamlit was not installed there, so the UI was syntax checked but not launched. The demo_results folder contains synthetic AI-gated replay results. The synthetic model underperformed its majority-class baseline; no real-data model is bundled or validated. The demo is not evidence of profitability.

Changes: deterministic offline fixtures, desk demo source, OHLCV validation, rejection of entries across missing bars/session boundaries, complete three-minute aggregation, corrected directional option stop risk and candidate risk filtering. Original modules retained. Remaining work: authenticated data retrieval, real option data, model validation, UI runtime testing, live monitor integration, deployment. This is not a production trading release.
