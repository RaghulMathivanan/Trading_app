
import os
import sqlite3
from datetime import datetime, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="ORION | Trading Research",
    page_icon="🔮",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --------------------------------------------------
# PURPLE THEME / CUSTOM CSS
# --------------------------------------------------

st.markdown("""
<style>
    .stApp {
        background: #FAF7FF;
        color: #24143D;
    }

    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #24103F 0%, #452078 100%);
    }

    [data-testid="stSidebar"] * {
        color: #FFFFFF !important;
    }

    h1, h2, h3 {
        color: #54258A !important;
    }

    div.stButton > button {
        background: #7C3AED;
        color: white;
        border: 0;
        border-radius: 9px;
        font-weight: 600;
    }

    div.stButton > button:hover {
        background: #5B21B6;
        color: white;
        border: 0;
    }

    [data-testid="stMetric"] {
        background: #EDE9FE;
        border: 1px solid #DDD6FE;
        padding: 15px;
        border-radius: 12px;
    }

    div[data-baseweb="tab-list"] {
        gap: 8px;
    }

    div[data-baseweb="tab"] {
        background: #EDE9FE;
        border-radius: 8px;
    }

    .orion-subtitle {
        color: #8064A5;
        font-size: 14px;
    }
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------
# DATABASE
# --------------------------------------------------

DB_FILE = "orion.db"


def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS journal (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trade_date TEXT,
                symbol TEXT,
                direction TEXT,
                entry REAL,
                exit REAL,
                quantity INTEGER,
                notes TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                symbol TEXT,
                strategy TEXT,
                created_at TEXT
            )
        """)


init_db()


# --------------------------------------------------
# GROWW API CONNECTION
# --------------------------------------------------

@st.cache_resource
def get_groww_client():
    token = os.getenv("GROWW_ACCESS_TOKEN")

    if not token:
        return None

    try:
        from growwapi import GrowwAPI
        return GrowwAPI(token)
    except Exception as exc:
        st.error(f"Groww connection error: {exc}")
        return None


def get_ltp(symbols):
    """Fetch LTP for NSE cash instruments."""
    groww = get_groww_client()

    if groww is None:
        raise RuntimeError(
            "Groww client unavailable. Check your .env access token."
        )

    exchange_symbols = tuple(
        f"NSE_{symbol.strip().upper()}"
        for symbol in symbols
    )

    return groww.get_ltp(
        segment=groww.SEGMENT_CASH,
        exchange_trading_symbols=exchange_symbols,
    )


def get_quote(symbol):
    groww = get_groww_client()

    if groww is None:
        raise RuntimeError("Groww API is not connected.")

    return groww.get_quote(
        exchange=groww.EXCHANGE_NSE,
        segment=groww.SEGMENT_CASH,
        trading_symbol=symbol.upper(),
    )


def get_candles(symbol, interval, days):
    """Fetch historical candles using Groww's current SDK method."""
    groww = get_groww_client()

    if groww is None:
        raise RuntimeError("Groww API is not connected.")

    interval_constants = {
        "1 minute": "CANDLE_INTERVAL_MIN_1",
        "5 minutes": "CANDLE_INTERVAL_MIN_5",
        "15 minutes": "CANDLE_INTERVAL_MIN_15",
        "30 minutes": "CANDLE_INTERVAL_MIN_30",
        "1 hour": "CANDLE_INTERVAL_HOUR_1",
        "4 hours": "CANDLE_INTERVAL_HOUR_4",
        "1 day": "CANDLE_INTERVAL_DAY",
        "1 week": "CANDLE_INTERVAL_WEEK",
    }

    interval_value = getattr(
        groww,
        interval_constants[interval]
    )

    end_time = datetime.now()
    start_time = end_time - timedelta(days=days)

    response = groww.get_historical_candles(
        exchange=groww.EXCHANGE_NSE,
        segment=groww.SEGMENT_CASH,
        groww_symbol=f"NSE-{symbol.upper()}",
        start_time=start_time.strftime("%Y-%m-%d %H:%M:%S"),
        end_time=end_time.strftime("%Y-%m-%d %H:%M:%S"),
        candle_interval=interval_value,
    )

    candles = response.get("candles", []) if isinstance(response, dict) else response

    if not candles:
        return pd.DataFrame()

    df = pd.DataFrame(
        candles,
        columns=[
            "timestamp", "open", "high",
            "low", "close", "volume"
        ] + (["oi"] if len(candles[0]) > 6 else [])
    )

    df["timestamp"] = pd.to_datetime(
        df["timestamp"], unit="s"
    )

    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df.dropna(subset=["close"])


def get_option_chain(underlying, expiry):
    groww = get_groww_client()

    if groww is None:
        raise RuntimeError("Groww API is not connected.")

    return groww.get_option_chain(
        exchange=groww.EXCHANGE_NSE,
        underlying=underlying.upper(),
        expiry_date=expiry,
    )


# --------------------------------------------------
# SIDEBAR NAVIGATION
# --------------------------------------------------

st.sidebar.title("🔮 ORION")
st.sidebar.caption("ALGO TRADING RESEARCH TERMINAL")
st.sidebar.markdown("---")

page = st.sidebar.radio(
    "NAVIGATION",
    [
        "Overview",
        "Watchlist & Chart Desk",
        "Strategy Lab",
        "Backtest",
        "Option Chain & OI",
        "Trade Journal",
        "Schedules",
        "Settings",
    ],
)

st.sidebar.markdown("---")
st.sidebar.caption("BROKER: GROWW")
st.sidebar.caption("MODE: PAPER / RESEARCH ONLY")


# --------------------------------------------------
# OVERVIEW
# --------------------------------------------------

if page == "Overview":

    st.title("ORION Dashboard")
    st.markdown(
        '<p class="orion-subtitle">'
        'Your personal trading research workspace'
        '</p>',
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns(3)

    c1.metric("Platform", "ORION")
    c2.metric("Broker", "Groww")
    c3.metric("Execution", "Paper only")

    st.markdown("---")
    st.subheader("Market Snapshot")

    symbols = ["NIFTY", "BANKNIFTY", "RELIANCE", "TCS"]

    try:
        prices = get_ltp(symbols)

        cols = st.columns(4)

        for col, symbol in zip(cols, symbols):
            value = prices.get(f"NSE_{symbol}")
            col.metric(
                symbol,
                f"₹{value:,.2f}" if value is not None else "Unavailable"
            )

    except Exception as exc:
        st.warning(f"Market data unavailable: {exc}")

    st.info(
        "This dashboard displays market data and research tools. "
        "It does not submit live orders."
    )


# --------------------------------------------------
# WATCHLIST AND CHART DESK
# --------------------------------------------------

elif page == "Watchlist & Chart Desk":

    st.title("Watchlist & Chart Desk")

    default_symbols = "RELIANCE,TCS,INFY,HDFCBANK,ICICIBANK"

    symbol_text = st.text_input(
        "NSE symbols (comma separated)",
        value=default_symbols,
    )

    symbols = [
        s.strip().upper()
        for s in symbol_text.split(",")
        if s.strip()
    ][:50]

    refresh = st.checkbox(
        "Auto-refresh every 5 seconds",
        value=False,
    )

    @st.fragment(run_every="5s" if refresh else None)
    def live_watchlist():
        if st.button("Refresh market data"):
            st.rerun()

        try:
            prices = get_ltp(symbols)

            rows = []

            for symbol in symbols:
                key = f"NSE_{symbol}"
                rows.append({
                    "Symbol": symbol,
                    "LTP": prices.get(key),
                })

            st.dataframe(
                pd.DataFrame(rows),
                use_container_width=True,
                hide_index=True,
            )

        except Exception as exc:
            st.error(f"Unable to load prices: {exc}")

    live_watchlist()

    st.markdown("---")
    st.subheader("Chart")

    chart_symbol = st.text_input(
        "Chart symbol",
        value="RELIANCE",
        key="chart_symbol",
    ).strip().upper()

    interval = st.selectbox(
        "Candle interval",
        [
            "1 minute",
            "5 minutes",
            "15 minutes",
            "30 minutes",
            "1 hour",
            "4 hours",
            "1 day",
            "1 week",
        ],
        index=1,
    )

    days = st.selectbox(
        "Historical lookback (days)",
        [7, 15, 30, 60, 90],
        index=2,
    )

    if st.button("Load chart"):
        try:
            df = get_candles(chart_symbol, interval, days)

            if df.empty:
                st.warning("No candle data returned.")
            else:
                fig = go.Figure(
                    data=[
                        go.Candlestick(
                            x=df["timestamp"],
                            open=df["open"],
                            high=df["high"],
                            low=df["low"],
                            close=df["close"],
                            name=chart_symbol,
                        )
                    ]
                )

                fig.update_layout(
                    title=f"{chart_symbol} · {interval}",
                    template="plotly_white",
                    xaxis_rangeslider_visible=False,
                    height=550,
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True,
                )

                st.dataframe(
                    df.tail(20),
                    use_container_width=True,
                    hide_index=True,
                )

        except Exception as exc:
            st.error(f"Chart error: {exc}")


# --------------------------------------------------
# STRATEGY LAB
# --------------------------------------------------

elif page == "Strategy Lab":

    st.title("Strategy Lab")
    st.caption("Build and inspect a basic EMA crossover strategy.")

    symbol = st.text_input(
        "NSE symbol",
        value="RELIANCE",
    ).strip().upper()

    fast_ema = st.number_input(
        "Fast EMA",
        min_value=2,
        max_value=100,
        value=9,
    )

    slow_ema = st.number_input(
        "Slow EMA",
        min_value=3,
        max_value=250,
        value=21,
    )

    stop_loss = st.number_input(
        "Stop loss (%)",
        min_value=0.1,
        max_value=20.0,
        value=1.0,
        step=0.1,
    )

    target = st.number_input(
        "Target (%)",
        min_value=0.1,
        max_value=50.0,
        value=2.0,
        step=0.1,
    )

    st.markdown("---")

    st.write("**Strategy rules**")
    st.write(f"- Buy when EMA {fast_ema} crosses above EMA {slow_ema}.")
    st.write(f"- Exit when EMA {fast_ema} crosses below EMA {slow_ema}.")
    st.write(f"- Stop loss: {stop_loss}%")
    st.write(f"- Target: {target}%")

    if fast_ema >= slow_ema:
        st.warning("Fast EMA should be smaller than Slow EMA.")

    if st.button("Save strategy settings"):
        st.session_state["strategy"] = {
            "symbol": symbol,
            "fast": fast_ema,
            "slow": slow_ema,
            "stop": stop_loss,
            "target": target,
        }
        st.success("Strategy settings saved for this session.")


# --------------------------------------------------
# BACKTEST
# --------------------------------------------------

elif page == "Backtest":

    st.title("Strategy Backtest")
    st.caption("Historical EMA crossover simulation. Not a prediction.")

    symbol = st.text_input(
        "Backtest symbol",
        value="RELIANCE",
    ).strip().upper()

    fast = st.number_input(
        "Fast EMA period",
        min_value=2,
        max_value=100,
        value=9,
        key="bt_fast",
    )

    slow = st.number_input(
        "Slow EMA period",
        min_value=3,
        max_value=250,
        value=21,
        key="bt_slow",
    )

    stop_pct = st.number_input(
        "Stop loss (%)",
        min_value=0.1,
        max_value=20.0,
        value=1.0,
        key="bt_stop",
    ) / 100

    target_pct = st.number_input(
        "Target (%)",
        min_value=0.1,
        max_value=50.0,
        value=2.0,
        key="bt_target",
    ) / 100

    interval = st.selectbox(
        "Interval",
        ["5 minutes", "15 minutes", "30 minutes", "1 hour", "1 day"],
        index=2,
        key="bt_interval",
    )

    lookback = st.selectbox(
        "Lookback days",
        [7, 15, 30, 60, 90],
        index=2,
        key="bt_days",
    )

    if st.button("Run backtest"):

        if fast >= slow:
            st.error("Fast EMA must be smaller than Slow EMA.")
        else:
            try:
                df = get_candles(symbol, interval, lookback)

                if len(df) < slow + 2:
                    st.warning("Not enough historical candles.")
                else:
                    df["fast_ema"] = df["close"].ewm(
                        span=fast, adjust=False
                    ).mean()

                    df["slow_ema"] = df["close"].ewm(
                        span=slow, adjust=False
                    ).mean()

                    df["signal"] = (
                        df["fast_ema"] > df["slow_ema"]
                    ).astype(int)

                    df["cross"] = df["signal"].diff()

                    trades = []
                    position = None

                    for i in range(1, len(df)):
                        row = df.iloc[i]
                        previous = df.iloc[i - 1]

                        if position is None and previous["cross"] <= 0 and row["cross"] > 0:
                            entry = float(row["open"])
                            position = {
                                "entry": entry,
                                "time": row["timestamp"],
                                "stop": entry * (1 - stop_pct),
                                "target": entry * (1 + target_pct),
                            }

                        elif position is not None:
                            exit_price = None
                            reason = None

                            # Conservative assumption: stop checked first.
                            if row["low"] <= position["stop"]:
                                exit_price = position["stop"]
                                reason = "Stop loss"

                            elif row["high"] >= position["target"]:
                                exit_price = position["target"]
                                reason = "Target"

                            elif previous["cross"] >= 0 and row["cross"] < 0:
                                exit_price = float(row["close"])
                                reason = "EMA exit"

                            if exit_price is not None:
                                pnl_pct = (
                                    exit_price / position["entry"] - 1
                                ) * 100

                                trades.append({
                                    "Entry time": position["time"],
                                    "Exit time": row["timestamp"],
                                    "Entry": position["entry"],
                                    "Exit": exit_price,
                                    "Return %": pnl_pct,
                                    "Exit reason": reason,
                                })

                                position = None

                    trades_df = pd.DataFrame(trades)

                    if trades_df.empty:
                        st.info("No completed trades in this period.")
                    else:
                        total = len(trades_df)
                        wins = int((trades_df["Return %"] > 0).sum())
                        win_rate = wins / total * 100
                        avg_return = trades_df["Return %"].mean()

                        a, b, c = st.columns(3)
                        a.metric("Completed trades", total)
                        b.metric("Win rate", f"{win_rate:.1f}%")
                        c.metric("Average return", f"{avg_return:.2f}%")

                        st.dataframe(
                            trades_df,
                            use_container_width=True,
                            hide_index=True,
                        )

                        st.caption(
                            "Simulation excludes brokerage, taxes, slippage "
                            "and other execution costs. Open positions at the "
                            "end of the data are not included."
                        )

            except Exception as exc:
                st.error(f"Backtest error: {exc}")


# --------------------------------------------------
# OPTION CHAIN AND OPEN INTEREST
# --------------------------------------------------

elif page == "Option Chain & OI":

    st.title("Option Chain & Open Interest")

    underlying = st.selectbox(
        "Underlying",
        ["NIFTY", "BANKNIFTY", "FINNIFTY", "RELIANCE"],
    )

    expiry = st.text_input(
        "Expiry date (YYYY-MM-DD)",
        placeholder="Enter an available expiry date",
    )

    if st.button("Fetch option chain"):

        try:
            if not expiry.strip():
                st.warning("Enter an expiry date.")
            else:
                response = get_option_chain(
                    underlying,
                    expiry.strip(),
                )

                strikes = response.get("strikes", {})
                rows = []

                for strike, options in strikes.items():
                    ce = options.get("CE", {})
                    pe = options.get("PE", {})

                    rows.append({
                        "Strike": strike,
                        "CE LTP": ce.get("ltp"),
                        "CE OI": ce.get("open_interest"),
                        "CE Volume": ce.get("volume"),
                        "PE LTP": pe.get("ltp"),
                        "PE OI": pe.get("open_interest"),
                        "PE Volume": pe.get("volume"),
                    })

                chain_df = pd.DataFrame(rows)

                st.metric(
                    "Underlying LTP",
                    f"₹{response.get('underlying_ltp', 0):,.2f}",
                )

                st.dataframe(
                    chain_df,
                    use_container_width=True,
                    hide_index=True,
                )

        except Exception as exc:
            st.error(f"Option chain error: {exc}")


# --------------------------------------------------
# TRADE JOURNAL
# --------------------------------------------------

elif page == "Trade Journal":

    st.title("Trade Journal")

    with st.form("journal_form"):

        symbol = st.text_input("Symbol").upper()

        direction = st.selectbox(
            "Direction",
            ["BUY", "SELL"],
        )

        entry = st.number_input(
            "Entry price",
            min_value=0.0,
            value=0.0,
        )

        exit_price = st.number_input(
            "Exit price",
            min_value=0.0,
            value=0.0,
        )

        quantity = st.number_input(
            "Quantity",
            min_value=1,
            value=1,
        )

        notes = st.text_area("Trade notes")

        submitted = st.form_submit_button("Save journal entry")

        if submitted:

            if not symbol or entry <= 0 or exit_price <= 0:
                st.error("Enter a symbol and valid entry/exit prices.")
            else:
                with sqlite3.connect(DB_FILE) as conn:
                    conn.execute("""
                        INSERT INTO journal
                        (trade_date, symbol, direction, entry,
                         exit, quantity, notes)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        symbol,
                        direction,
                        entry,
                        exit_price,
                        int(quantity),
                        notes,
                    ))

                st.success("Journal entry saved.")

    st.markdown("---")
    st.subheader("Previous trades")

    with sqlite3.connect(DB_FILE) as conn:
        journal_df = pd.read_sql_query(
            "SELECT * FROM journal ORDER BY id DESC",
            conn,
        )

    if journal_df.empty:
        st.info("No journal entries yet.")
    else:
        st.dataframe(
            journal_df,
            use_container_width=True,
            hide_index=True,
        )


# --------------------------------------------------
# SCHEDULES
# --------------------------------------------------

elif page == "Schedules":

    st.title("Strategy Schedules")

    st.info(
        "This section saves schedule ideas only. "
        "It does not run strategies automatically in the background."
    )

    with st.form("schedule_form"):

        name = st.text_input("Schedule name")
        symbol = st.text_input("Symbol", value="RELIANCE").upper()

        strategy = st.selectbox(
            "Strategy",
            ["EMA Crossover", "Breakout", "RSI"],
        )

        submitted = st.form_submit_button("Save schedule")

        if submitted:

            if name.strip() and symbol.strip():
                with sqlite3.connect(DB_FILE) as conn:
                    conn.execute("""
                        INSERT INTO schedules
                        (name, symbol, strategy, created_at)
                        VALUES (?, ?, ?, ?)
                    """, (
                        name,
                        symbol,
                        strategy,
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    ))

                st.success("Schedule idea saved.")
            else:
                st.warning("Enter a schedule name and symbol.")

    with sqlite3.connect(DB_FILE) as conn:
        schedules_df = pd.read_sql_query(
            "SELECT * FROM schedules ORDER BY id DESC",
            conn,
        )

    st.subheader("Saved schedules")

    if schedules_df.empty:
        st.info("No schedules saved.")
    else:
        st.dataframe(
            schedules_df,
            use_container_width=True,
            hide_index=True,
        )


# --------------------------------------------------
# SETTINGS
# --------------------------------------------------

elif page == "Settings":

    st.title("Settings")

    st.subheader("Broker connection")

    token_exists = bool(os.getenv("GROWW_ACCESS_TOKEN"))

    if token_exists:
        st.success("Groww access token found in .env file.")
    else:
        st.error("Groww access token not found.")

    if st.button("Test Groww connection"):
        try:
            client = get_groww_client()

            if client is None:
                st.error("Groww client could not be created.")
            else:
                result = get_ltp(["RELIANCE"])
                st.success(
                    f"Connection successful. RELIANCE LTP: "
                    f"{result.get('NSE_RELIANCE', 'Unavailable')}"
                )

        except Exception as exc:
            st.error(f"Connection test failed: {exc}")

    st.markdown("---")
    st.subheader("Platform information")

    st.write("Platform: ORION")
    st.write("Broker: Groww")
    st.write("Market data: Groww API")
    st.write("Execution mode: Paper / Research only")
    st.write("Database: SQLite")
    st.write("Theme: Purple")

    st.warning(
        "No live order placement is included in this application."
    )


# --------------------------------------------------
# FOOTER
# --------------------------------------------------

st.sidebar.markdown("---")
st.sidebar.caption("ORION • RESEARCH TERMINAL")
st.sidebar.caption("Use at your own risk.")
