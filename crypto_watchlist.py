from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import plotly.express as px
import requests
import streamlit as st

WATCHLIST_PATH = Path(__file__).with_name("watchlist.json")
COINGECKO_BASE = "https://api.coingecko.com/api/v3"
TIME_RANGE_OPTIONS = {
    "7 days": 7,
    "30 days": 30,
    "90 days": 90,
    "365 days": 365,
}


def load_watchlist() -> List[Dict[str, str]]:
    if not WATCHLIST_PATH.exists():
        return []

    try:
        with WATCHLIST_PATH.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (json.JSONDecodeError, OSError):
        st.warning("Watchlist file could not be read. Starting with an empty list.")
        return []

    if not isinstance(data, list):
        st.warning("Watchlist file was in an unexpected format. Starting fresh.")
        return []

    return [
        {"id": item.get("id", ""), "symbol": item.get("symbol", ""), "name": item.get("name", "")}
        for item in data
        if item.get("id")
    ]


def save_watchlist(watchlist: List[Dict[str, str]]) -> None:
    try:
        with WATCHLIST_PATH.open("w", encoding="utf-8") as file:
            json.dump(watchlist, file, indent=2)
    except OSError:
        st.error("Unable to save the watchlist to disk.")


@st.cache_data(ttl=60 * 60)
def fetch_coin_catalog() -> List[Dict[str, str]]:
    url = f"{COINGECKO_BASE}/coins/list"
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:
        st.error(f"Could not load coin list from CoinGecko: {exc}")
        return []

    data = response.json()
    if not isinstance(data, list):
        st.error("Unexpected response from CoinGecko when fetching coin list.")
        return []

    return data


def search_coins(query: str, catalog: List[Dict[str, str]]) -> List[Dict[str, str]]:
    sanitized_query = query.strip().lower()
    if not sanitized_query:
        return []

    return [
        coin
        for coin in catalog
        if sanitized_query in coin.get("id", "").lower()
        or sanitized_query in coin.get("symbol", "").lower()
        or sanitized_query in coin.get("name", "").lower()
    ][:20]


@st.cache_data(ttl=15 * 60)
def fetch_market_chart(coin_id: str, days: int) -> Dict:
    url = f"{COINGECKO_BASE}/coins/{coin_id}/market_chart"
    params = {"vs_currency": "usd", "days": days}
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not load market data: {exc}") from exc

    data = response.json()
    if not isinstance(data, dict) or "prices" not in data:
        raise RuntimeError("Received unexpected data format from CoinGecko.")

    return data


def build_chart(prices: List[List[float]]) -> None:
    timestamps = [datetime.fromtimestamp(point[0] / 1000) for point in prices]
    values = [point[1] for point in prices]

    fig = px.line(x=timestamps, y=values, labels={"x": "Date", "y": "Price (USD)"}, title="Price History")
    fig.update_traces(mode="lines+markers", hovertemplate="%{x|%Y-%m-%d %H:%M}<br>$%{y:.2f}")
    st.plotly_chart(fig, use_container_width=True)


def display_price_summary(prices: List[List[float]]) -> None:
    if not prices:
        st.info("No price data available for this time range.")
        return

    first_price = prices[0][1]
    current_price = prices[-1][1]
    change_percent = ((current_price - first_price) / first_price) * 100 if first_price else 0.0

    col1, col2 = st.columns(2)
    col1.metric("Current Price", f"${current_price:,.2f}")
    col2.metric("% Change", f"{change_percent:.2f}%")


st.set_page_config(page_title="Crypto Watchlist", page_icon="💹", layout="wide")
st.title("💹 Crypto Watchlist")
st.write("Track your favorite cryptocurrencies and explore their price history.")

# Load initial data
watchlist = load_watchlist()
catalog = fetch_coin_catalog()

st.sidebar.header("Manage Watchlist")
search_query = st.sidebar.text_input("Add coin by symbol or name")

if "search_results" not in st.session_state:
    st.session_state.search_results = []

if st.sidebar.button("Search"):
    st.session_state.search_results = search_coins(search_query, catalog)
    if not st.session_state.search_results:
        st.sidebar.warning("No coins found for that query.")

if st.session_state.search_results:
    coin_labels = [f"{coin['name']} ({coin['symbol'].upper()})" for coin in st.session_state.search_results]
    selected = st.sidebar.selectbox("Select a coin to add", coin_labels, key="search_selection")
    coin_to_add = st.session_state.search_results[coin_labels.index(selected)]
    if st.sidebar.button("Add to watchlist"):
        if any(item["id"] == coin_to_add["id"] for item in watchlist):
            st.sidebar.info("Coin is already in your watchlist.")
        else:
            watchlist.append({"id": coin_to_add["id"], "symbol": coin_to_add["symbol"], "name": coin_to_add["name"]})
            save_watchlist(watchlist)
            st.session_state.search_results = []
            st.sidebar.success(f"Added {coin_to_add['name']} to watchlist.")
    st.sidebar.button("Clear results", on_click=lambda: st.session_state.update({"search_results": []}))

if watchlist:
    watchlist_labels = [f"{coin['name']} ({coin['symbol'].upper()})" for coin in watchlist]
    selected_coin_label = st.selectbox("Select a coin", watchlist_labels)
    selected_index = watchlist_labels.index(selected_coin_label)
    selected_coin = watchlist[selected_index]

    time_range_label = st.radio("Time range", list(TIME_RANGE_OPTIONS.keys()), horizontal=True)
    days = TIME_RANGE_OPTIONS[time_range_label]

    try:
        chart_data = fetch_market_chart(selected_coin["id"], days)
        prices = chart_data.get("prices", [])
        display_price_summary(prices)
        build_chart(prices)
    except RuntimeError as exc:
        st.error(str(exc))
else:
    st.info("Your watchlist is empty. Add a coin from the sidebar to get started.")
