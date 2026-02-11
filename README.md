# Crypto Watchlist

A simple Streamlit app for tracking cryptocurrency prices with a persistent local watchlist.

## Features
- Search for cryptocurrencies by name or symbol and add them to a saved watchlist (stored in `watchlist.json`).
- Select a watchlist coin and explore historical USD prices over 7, 30, 90, or 365 days.
- Interactive Plotly chart with hover tooltips.
- Current price and percentage change for the selected time range.
- Graceful error handling for CoinGecko API responses.

## Setup
1. Create and activate a virtual environment (optional but recommended).
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Running the app
From the repository root:
```bash
streamlit run crypto_watchlist.py
```

The app will launch in your browser. The watchlist persists to `watchlist.json` in the project root.
