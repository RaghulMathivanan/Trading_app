import os, sqlite3, json
from datetime import datetime, date, timedelta
from pathlib import Path

import requests
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
DB = Path("panel.db")
BASE = "https://api.groww.in"

st.set_page_config(page_title="Orion | Groww Research Panel", page_icon="📈", layout="wide")

# ---------- persistence ----------
def db():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS journal(
        id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, symbol TEXT,
        strategy TEXT, setup TEXT, result TEXT, notes TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS schedules(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, symbol TEXT,
        interval TEXT, strategy TEXT, run_time TEXT, weekdays TEXT, enabled INTEGER)""")
    con.commit()
    return con

# ---------- Groww REST client ----------
def headers():
    token = os.getenv("GROWW_ACCESS_TOKEN", "").strip()
    if not token:
        raise RuntimeError("GROWW_ACCESS_TOKEN is missing. Add it to .env and restart.")
    return {"Authorization": f"Bearer {token}", "Accept":"application/json", "X-API-VERSION":"1.0"}

def groww_get(path, params=None):
    r = requests.get(BASE + path, headers=headers(), params=params, timeout=20)
    if r.status_code in (401, 403):
        raise RuntimeError("Groww rejected the token. Generate/refresh your API access token.")
    r.raise_for_status()
    data = r.json()
    if data.get("status") == "FAILURE":
        raise RuntimeError(str(data))
    return data.get("payload", data)

@st.cache_data(ttl=20)
def get_candles(symbol, segment, start, end, interval):
    payload = groww_get("/v1/historical/candles", {
        "exchange":"NSE", "segment":segment, "groww_symbol":symbol,
        "start_time":start, "end_time":end, "candle_interval":interval
    })
    rows = payload.get("candles", [])
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    # Groww candle format: timestamp, open, high, low, close, volume, optional OI
    names = ["time","open","high","low","close","volume","oi"][:len(df.columns)]
    df.columns = names
    df["time"] = pd.to_datetime(df["time"])
    for c in ["open","high","low","close","volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna(subset=["close"]).sort_values("time").reset_index(drop=True)

def get_option_chain(underlying, expiry):
    return groww_get(f"/v1/option-chain/exchange/NSE/underlying/{underlying}",
                     {"expiry_date":str(expiry)})

# ---------- analytics ----------
def ema(series, period):
    return series.ewm(span=int(period), adjust=False).mean()

def run_ema_backtest(df, fast, slow, stop_pct, target_pct, capital, qty, brokerage, slippage):
    if df.empty or len(df) < slow + 3:
        raise ValueError("Not enough candles for these EMA periods.")
    x = df.copy()
    x["ema_fast"] = ema(x.close, fast)
    x["ema_slow"] = ema(x.close, slow)
    x["signal"] = (x.ema_fast > x.ema_slow).astype(int)
    x["cross"] = x.signal.diff().fillna(0)
    trades, position = [], None
    # Signal is confirmed at candle close; simulated entry is next candle open.
    for i in range(1, len(x)-1):
        row, nxt = x.iloc[i], x.iloc[i+1]
        if position is None and row["cross"] > 0:
            entry = float(nxt.open) * (1 + slippage/10000)
            position = {"entry_time":nxt.time, "entry":entry, "qty":int(qty),
                        "stop":entry*(1-stop_pct/100), "target":entry*(1+target_pct/100)}
        elif position is not None:
            exit_price, reason = None, None
            # Conservative same-candle assumption: if both touched, stop is assumed first.
            if float(row.low) <= position["stop"]:
                exit_price, reason = position["stop"], "Stop loss"
            elif float(row.high) >= position["target"]:
                exit_price, reason = position["target"], "Target"
            elif row["cross"] < 0:
                exit_price, reason = float(nxt.open), "Opposite EMA signal"
            if exit_price is not None:
                exit_price *= (1-slippage/10000)
                gross = (exit_price-position["entry"])*position["qty"]
                net = gross - 2*brokerage
                trades.append({**position, "exit_time":row.time, "exit":exit_price,
                               "gross_pnl":gross, "net_pnl":net, "reason":reason})
                position = None
    t = pd.DataFrame(trades)
    if not t.empty:
        t["net_pnl"] = t["net_pnl"].round(2)
    return x, t

# ---------- shell ----------
st.markdown("""
<style>
.block-container{padding-top:1.4rem}
[data-testid="stSidebar"]{background:#f5f2ff}
h1,h2,h3{letter-spacing:-.03em}
div[data-testid="stMetric"]{background:#faf9ff;border:1px solid #e9e4fb;padding:12px;border-radius:12px}
</style>
""", unsafe_allow_html=True)
st.title("ORION  ·  Groww Research Panel")
st.caption("Personal research workspace • Groww data connection • PAPER TRADING ONLY")

with st.sidebar:
    st.markdown("### Workspace")
    page = st.radio("Navigate", ["Overview","Watchlist & Chart Desk","Strategy Lab","Backtest","Option Chain & OI","Journal","Schedules","Settings"])
    st.divider()
    token_ok = bool(os.getenv("GROWW_ACCESS_TOKEN","").strip())
    st.write("Groww API token")
    st.success("Configured") if token_ok else st.warning("Not configured")
    st.caption("No live orders are sent by this starter app.")

if "watchlist" not in st.session_state:
    st.session_state.watchlist = ["NSE-RELIANCE","NSE-TCS","NSE-INFY","NSE-HDFCBANK"]

if page == "Overview":
    st.subheader("Trading workspace")
    a,b,c,d = st.columns(4)
    a.metric("Broker","Groww")
    b.metric("Execution mode","Paper")
    c.metric("Watchlist",len(st.session_state.watchlist))
    d.metric("Live orders","Disabled")
    st.info("Start with Watchlist & Chart Desk to load Groww candles. Use Strategy Lab to define test parameters, then Backtest.")
    st.markdown("#### Modules in this starter")
    st.write("Watchlist • Candlestick chart • EMA strategy parameters • Historical backtest • Option chain/OI • Trade journal • Schedule definitions")
    st.warning("A backtest is a simulation. It does not predict future returns and may omit taxes, exchange charges, latency, liquidity and market impact.")

elif page == "Watchlist & Chart Desk":
    st.subheader("Watchlist & Chart Desk")
    with st.form("watch_add"):
        new_symbol = st.text_input("Groww symbol", placeholder="Example: NSE-RELIANCE")
        add = st.form_submit_button("Add to watchlist")
    if add and new_symbol.strip():
        sym = new_symbol.strip().upper()
        if sym not in st.session_state.watchlist:
            st.session_state.watchlist.append(sym)
    col1,col2 = st.columns([1,3])
    with col1:
        st.markdown("**Your symbols**")
        for sym in list(st.session_state.watchlist):
            r1,r2 = st.columns([4,1])
            r1.write(sym)
            if r2.button("×", key="rm"+sym):
                st.session_state.watchlist.remove(sym)
                st.rerun()
        symbol = st.selectbox("Chart symbol", st.session_state.watchlist)
        interval = st.selectbox("Candle interval", ["5minute","15minute","30minute","1hour","1day"])
        segment = st.selectbox("Segment", ["CASH","FNO"])
        days = st.selectbox("Lookback days", [7,15,30], index=1)
        load = st.button("Load Groww candles", type="primary")
    with col2:
        if load:
            try:
                end = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                start = (datetime.now()-timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
                df = get_candles(symbol,segment,start,end,interval)
                if df.empty:
                    st.warning("No candle data returned. Verify symbol, segment, interval and available history.")
                else:
                    fig = go.Figure(data=[go.Candlestick(x=df.time,open=df.open,high=df.high,low=df.low,close=df.close,name=symbol)])
                    fig.update_layout(height=520, xaxis_rangeslider_visible=False, template="plotly_white",
                                      margin=dict(l=10,r=10,t=30,b=10), title=symbol+" · "+interval)
                    st.plotly_chart(fig,use_container_width=True)
                    st.dataframe(df.tail(20),use_container_width=True)
            except Exception as e:
                st.error(str(e))
        else:
            st.caption("Choose a symbol and click Load Groww candles.")

elif page == "Strategy Lab":
    st.subheader("Strategy Lab")
    st.caption("Starter strategy template: long-only EMA crossover with stop-loss and target. This is an example for testing, not a recommendation.")
    with st.form("strategy"):
        name = st.text_input("Strategy name","EMA Crossover Paper v1")
        fast = st.number_input("Fast EMA",2,100,9)
        slow = st.number_input("Slow EMA",3,250,21)
        stop = st.number_input("Stop loss (%)",0.1,20.0,1.0,0.1)
        target = st.number_input("Target (%)",0.1,50.0,2.0,0.1)
        qty = st.number_input("Quantity",1,100000,1)
        save = st.form_submit_button("Save parameters")
    if save:
        st.session_state.strategy = dict(name=name,fast=int(fast),slow=int(slow),stop=float(stop),target=float(target),qty=int(qty))
        st.success("Parameters saved for this browser session. Run a backtest in the Backtest tab.")
    st.markdown("**Signal rules**")
    st.write("- Entry: fast EMA crosses above slow EMA; enter at next candle open.")
    st.write("- Exit: stop-loss, target, or opposite EMA crossover.")
    st.write("- The backtest uses candle OHLC and conservative stop-first handling when stop and target are both touched in one candle.")

elif page == "Backtest":
    st.subheader("Backtest")
    saved = st.session_state.get("strategy",dict(name="EMA Crossover Paper v1",fast=9,slow=21,stop=1.0,target=2.0,qty=1))
    with st.form("bt"):
        symbol = st.text_input("Groww symbol","NSE-RELIANCE")
        segment = st.selectbox("Segment",["CASH","FNO"])
        interval = st.selectbox("Interval",["5minute","15minute","30minute","1hour","1day"])
        days = st.selectbox("Lookback days",[7,15,30,60,90],index=2)
        capital = st.number_input("Starting capital (₹)",1000.0,100000000.0,100000.0,1000.0)
        brokerage = st.number_input("Estimated brokerage per side (₹)",0.0,1000.0,0.0,1.0)
        slippage = st.number_input("Slippage (basis points)",0.0,100.0,5.0,1.0)
        run = st.form_submit_button("Run paper backtest",type="primary")
    if run:
        try:
            if saved["fast"] >= saved["slow"]:
                raise ValueError("Fast EMA must be lower than Slow EMA.")
            end=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            start=(datetime.now()-timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
            df=get_candles(symbol,segment,start,end,interval)
            calc,trades=run_ema_backtest(df,saved["fast"],saved["slow"],saved["stop"],saved["target"],capital,saved["qty"],brokerage,slippage)
            if trades.empty:
                st.warning("No completed trades in this period.")
            else:
                pnl=float(trades.net_pnl.sum())
                wins=int((trades.net_pnl>0).sum())
                m1,m2,m3,m4=st.columns(4)
                m1.metric("Net simulated P&L",f"₹{pnl:,.2f}")
                m2.metric("Completed trades",len(trades))
                m3.metric("Win rate",f"{wins/len(trades)*100:.1f}%")
                m4.metric("Return on stated capital",f"{pnl/capital*100:.2f}%")
                st.dataframe(trades,use_container_width=True)
                curve=trades.net_pnl.cumsum()
                st.line_chart(curve)
                st.download_button("Download trades CSV",trades.to_csv(index=False),"paper_trades.csv","text/csv")
            st.caption(f"Data candles received: {len(df)}. Strategy: {saved['name']}.")
        except Exception as e:
            st.error(str(e))

elif page == "Option Chain & OI":
    st.subheader("Option Chain & Open Interest")
    with st.form("oc"):
        underlying=st.text_input("Underlying symbol","NIFTY").upper()
        expiry=st.date_input("Expiry date",date.today()+timedelta(days=7))
        go=st.form_submit_button("Fetch option chain")
    if go:
        try:
            payload=get_option_chain(underlying,expiry.isoformat())
            strikes=payload.get("strikes",{})
            rows=[]
            for strike, sides in strikes.items():
                for side, contract in sides.items():
                    g=contract.get("greeks",{})
                    rows.append({"Strike":strike,"Type":side,"Trading symbol":contract.get("trading_symbol"),
                                 "LTP":contract.get("ltp"),"OI":contract.get("open_interest"),
                                 "Volume":contract.get("volume"),"IV":g.get("iv"),"Delta":g.get("delta"),
                                 "Gamma":g.get("gamma"),"Theta":g.get("theta"),"Vega":g.get("vega")})
            st.metric("Underlying LTP",payload.get("underlying_ltp","—"))
            st.dataframe(pd.DataFrame(rows),use_container_width=True)
        except Exception as e:
            st.error(str(e))

elif page == "Journal":
    st.subheader("Trade Journal")
    with st.form("journal"):
        symbol=st.text_input("Symbol")
        strategy=st.text_input("Strategy")
        setup=st.text_area("Why did you take this trade?")
        result=st.selectbox("Outcome",["Win","Loss","Breakeven","Skipped","Paper only"])
        notes=st.text_area("Review / lesson")
        save=st.form_submit_button("Save journal entry")
    if save:
        con=db()
        con.execute("INSERT INTO journal(created_at,symbol,strategy,setup,result,notes) VALUES(?,?,?,?,?,?)",
                    (datetime.now().isoformat(timespec="seconds"),symbol,strategy,setup,result,notes))
        con.commit(); con.close()
        st.success("Journal entry saved.")
    con=db()
    entries=pd.read_sql_query("SELECT * FROM journal ORDER BY id DESC",con); con.close()
    st.dataframe(entries,use_container_width=True)

elif page == "Schedules":
    st.subheader("Strategy Schedules")
    st.info("This starter stores schedule definitions only. It does not run unattended jobs or place orders. Add a secured worker/cron service only after compliance and paper testing.")
    with st.form("schedule"):
        name=st.text_input("Schedule name","Morning paper scan")
        symbol=st.text_input("Groww symbol","NSE-RELIANCE")
        interval=st.selectbox("Interval",["5minute","15minute","30minute","1hour"])
        strategy=st.text_input("Strategy name","EMA Crossover Paper v1")
        run_time=st.time_input("Run time",datetime.strptime("09:20","%H:%M").time())
        weekdays=st.multiselect("Weekdays",["Mon","Tue","Wed","Thu","Fri"],default=["Mon","Tue","Wed","Thu","Fri"])
        enabled=st.checkbox("Enabled",value=True)
        save=st.form_submit_button("Save schedule")
    if save:
        con=db()
        con.execute("INSERT INTO schedules(name,symbol,interval,strategy,run_time,weekdays,enabled) VALUES(?,?,?,?,?,?,?)",
                    (name,symbol,interval,strategy,run_time.strftime("%H:%M"),",".join(weekdays),int(enabled)))
        con.commit(); con.close()
        st.success("Schedule definition saved.")
    con=db(); sched=pd.read_sql_query("SELECT * FROM schedules ORDER BY id DESC",con); con.close()
    st.dataframe(sched,use_container_width=True)

else:
    st.subheader("Settings & Connection")
    st.write("Broker: Groww")
    st.write("API base URL:",BASE)
    st.write("Access token configured:",bool(os.getenv("GROWW_ACCESS_TOKEN","").strip()))
    st.warning("Never paste your API key, secret, TOTP seed or access token into chat, source code, screenshots or a public repository.")
    if st.button("Test Groww connection"):
        try:
            # Quote endpoint is a lightweight authenticated check.
            q=groww_get("/v1/live-data/quote",{"exchange":"NSE","segment":"CASH","trading_symbol":"NIFTY"})
            st.success("Groww API connection succeeded.")
            st.json(q)
        except Exception as e:
            st.error(str(e))
    st.caption("Check the official Groww API docs for current subscription, authentication, rate limits and endpoint changes.")
