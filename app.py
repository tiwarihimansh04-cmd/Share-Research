"""Stock research helper for NSE shares. Run: streamlit run app.py"""
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import pandas as pd
import streamlit as st
import yfinance as yf

DEFAULT = "RELIANCE, TCS, INFY, HDFCBANK, ICICIBANK, ITC, LT, SUNPHARMA, MARUTI, TITAN"
COST = 0.004  # assumed round-trip cost (charges + slippage); adjust to your broker


@st.cache_data(ttl=900)
def prices(sym):
    return yf.Ticker(sym + ".NS").history(period="10y").dropna(subset=["Close"])


@st.cache_data(ttl=3600)
def info(sym):
    try:
        return yf.Ticker(sym + ".NS").info
    except Exception:
        return {}


def indicators(df):
    d = df.copy()
    d["SMA20"] = d.Close.rolling(20).mean()
    d["SMA50"] = d.Close.rolling(50).mean()
    change = d.Close.diff()
    up = change.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    down = (-change.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    d["RSI"] = 100 - 100 / (1 + up / down)
    return d


def score(d, i):
    last = d.iloc[-1]
    checks = {
        "Uptrend (20-day above 50-day average)": last.SMA20 > last.SMA50,
        "Price above 20-day average": last.Close > last.SMA20,
        "Momentum healthy (RSI 45 to 70)": 45 <= last.RSI <= 70,
        "Volume above normal": d.Volume.tail(5).mean() > d.Volume.tail(50).mean(),
        "Revenue growing": (i.get("revenueGrowth") or 0) > 0,
        "Return on equity above 15%": (i.get("returnOnEquity") or 0) > 0.15,
    }
    return int(sum(checks.values())), checks


def backtest(d):
    """Hold while 20-day average is above 50-day. Trades on the next day."""
    hold = (d.SMA20 > d.SMA50).astype(int).shift(1).fillna(0)
    daily = d.Close.pct_change().fillna(0)
    net = hold * daily - hold.diff().abs().fillna(0) * COST / 2
    return pd.DataFrame({"Rule": (1 + net).cumprod(), "Buy and hold": (1 + daily).cumprod()})


def news(name):
    q = urllib.parse.quote(f"{name} share")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        items = ET.fromstring(r.read()).findall(".//item")[:8]
    return [(x.findtext("title"), x.findtext("link"), x.findtext("pubDate")) for x in items]


st.set_page_config(page_title="Share research", layout="wide")
st.title("Share research")
st.caption("A screening aid, not a prediction or financial advice. Check everything before you buy.")

raw = st.text_area("NSE symbols, separated by commas", DEFAULT)
symbols = list(dict.fromkeys(s.strip().upper() for s in raw.split(",") if s.strip()))

if st.button("Scan shares", type="primary"):
    rows, failed = [], []
    bar = st.progress(0.0)
    for n, s in enumerate(symbols, 1):
        try:
            df = prices(s)
            if len(df) < 60:
                raise ValueError("not enough data")
            d = indicators(df)
            pts, _ = score(d, info(s))
            rows.append({"Symbol": s, "Score (of 6)": pts, "Price": round(d.Close.iloc[-1], 2),
                         "RSI": round(d.RSI.iloc[-1]), "Last date": d.index[-1].date()})
        except Exception:
            failed.append(s)
        bar.progress(n / len(symbols))
    st.session_state.result = (rows, failed)

if "result" in st.session_state:
    rows, failed = st.session_state.result
    if failed:
        st.warning("Could not load: " + ", ".join(failed))
    if rows:
        table = pd.DataFrame(rows).sort_values("Score (of 6)", ascending=False)
        st.subheader("Ranked watchlist")
        st.dataframe(table, hide_index=True, use_container_width=True)

        sym = st.selectbox("Look closer at", table.Symbol)
        d, i = indicators(prices(sym)), info(sym)
        _, checks = score(d, i)
        chart, why, money, test, headlines = st.tabs(["Chart", "Why this score", "Financials", "Backtest", "News"])

        with chart:
            st.line_chart(d[["Close", "SMA20", "SMA50"]].tail(250))
        with why:
            for label, ok in checks.items():
                st.write(("✅ " if ok else "❌ ") + label)
            price = d.Close.iloc[-1]
            st.subheader("How many shares to buy")
            capital = st.number_input("Your trading money (₹)", 1000, value=50000, step=1000)
            stop = st.slider("Stop-loss below current price (%)", 2, 15, 5)
            risk = capital * 0.01
            qty = int(min(risk / (price * stop / 100), capital / price))
            st.write(f"Risking 1% (₹{risk:,.0f}): buy at most **{qty} shares**, "
                     f"stop-loss near ₹{price * (1 - stop / 100):,.2f}. Gaps can make the loss larger.")
        with money:
            try:
                t = yf.Ticker(sym + ".NS")
                for title, frame in [("Profit and loss", t.financials), ("Balance sheet", t.balance_sheet),
                                     ("Cash flow", t.cashflow)]:
                    st.write(title)
                    st.dataframe(frame)
            except Exception:
                st.info("Financials did not load. Try again later.")
            st.caption("Yahoo gives only a few years. For 10 years, upload a CSV below.")
            f = st.file_uploader("10-year financials (CSV, years in the first column)", type="csv")
            if f:
                hist = pd.read_csv(f, index_col=0)
                st.dataframe(hist)
                st.line_chart(hist.apply(pd.to_numeric, errors="coerce"))
            st.link_button("Company filings on NSE",
                           "https://www.nseindia.com/get-quotes/equity?symbol=" + urllib.parse.quote(sym))
        with test:
            result = backtest(d)
            st.line_chart(result)
            st.write(f"₹1 became ₹{result.Rule.iloc[-1]:.2f} with the rule and "
                     f"₹{result['Buy and hold'].iloc[-1]:.2f} by just holding. Taxes not included.")
            st.caption("This tests only the average-crossover rule, not the 6-point score. Past results may not repeat.")
        with headlines:
            try:
                for title, link, date in news(i.get("longName") or sym):
                    st.markdown(f"- [{title}]({link})  \n  {date}")
            except Exception:
                st.info("News did not load. Check your internet connection.")
