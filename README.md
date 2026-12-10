# Orion — Groww Research Panel (paper-only starter)

## What is included
- Groww-authenticated historical candle fetch
- Watchlist and candlestick chart
- EMA crossover strategy parameter screen
- Paper backtest with next-candle entry, stop/target checks, slippage and estimated brokerage
- Groww option chain, OI, volume and Greeks view
- SQLite trade journal
- Schedule-definition screen (stores schedules; does not execute them)

## Important
This is a learning/MVP scaffold, not a production trading system. It does not place, modify or cancel orders. It does not promise profitability. The backtest is simplified and does not fully model fills, gaps, taxes, exchange charges, latency, liquidity, corporate actions or survivorship bias. Verify all symbols, API permissions, data coverage and Groww API terms before relying on results.

## Setup (Windows PowerShell)
1. Install Python 3.10 or newer.
2. Extract this folder.
3. Open PowerShell in this folder.
4. Create a virtual environment:
   `py -m venv .venv`
   `.\.venv\Scripts\Activate.ps1`
5. Install packages:
   `python -m pip install --upgrade pip`
   `pip install -r requirements.txt`
6. Copy `.env.example` to `.env`.
7. In Groww, open Profile > Settings > Trading APIs, activate the required Trading API subscription, and generate an access token/API credentials. Follow Groww's current docs. Put only the current access token in `.env` as GROWW_ACCESS_TOKEN. Do not commit `.env`.
8. Start:
   `streamlit run app.py`
9. Open the local URL shown in the terminal (usually http://localhost:8501).
10. Go to Settings > Test Groww connection. Then load candles for a supported symbol.

## Setup (macOS/Linux)
`python3 -m venv .venv`
`source .venv/bin/activate`
`pip install -r requirements.txt`
`cp .env.example .env`
Edit `.env`, then `streamlit run app.py`.

## Groww symbols and data
- Example stock symbol format for historical candles: `NSE-RELIANCE`.
- Historical candle API documented as `/v1/historical/candles`.
- Option-chain API documented as `/v1/option-chain/exchange/{exchange}/underlying/{underlying}?expiry_date=YYYY-MM-DD`.
- Historical request limits vary by candle interval. The app's date window is only a UI input; Groww may reject a request exceeding its current documented limit.

## Before any live trading
Do not simply add an order-placement button. First confirm Groww's current retail-algo onboarding requirements, static-IP requirements, API key mapping, order tagging/unique identifiers, exchange registration and broker approval with Groww. Implement authentication, risk controls, order-state reconciliation, duplicate-order prevention, kill switch, audit logs and monitoring. Keep live execution disabled until all applicable requirements are met.
