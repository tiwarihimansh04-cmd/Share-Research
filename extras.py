"""Added features: saved watchlist, extra checks, ranking backtest, AI news summary."""
import json
import pathlib
import urllib.request

import pandas as pd

FILE = pathlib.Path(__file__).with_name("watchlist.json")
COST = 0.004


def load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def save(**changes):
    FILE.write_text(json.dumps({**load(), **changes}, indent=2))


def extra_checks(i, peer_pe=None):
    """True = pass, False = fail, None = data not available."""
    debt, cash, pe = i.get("debtToEquity"), i.get("operatingCashflow"), i.get("trailingPE")
    financial = i.get("sector") == "Financial Services"  # debt and cash flow mislead for lenders
    return {
        "Debt below equity": None if financial or debt is None else debt < 100,
        "Positive operating cash flow": None if financial or cash is None else cash > 0,
        "P/E not above sector peers in your list": None if not (pe and peer_pe) else pe <= peer_pe,
    }


def rank_backtest(closes, volumes, index, top=3):
    """Monthly: buy the top shares by price/volume score, compare with the Nifty 50."""
    sma20, sma50 = closes.rolling(20).mean(), closes.rolling(50).mean()
    change = closes.diff()
    up = change.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    down = (-change.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = 100 - 100 / (1 + up / down)
    score = ((sma20 > sma50).astype(int) + (closes > sma20) + ((rsi >= 45) & (rsi <= 70))
             + (volumes.rolling(5).mean() > volumes.rolling(50).mean())).where(sma50.notna())
    monthly = closes.resample("ME").last()
    picks = score.resample("ME").last()
    ahead = monthly.pct_change(fill_method=None).shift(-1)
    index_ahead = index.resample("ME").last().pct_change().shift(-1)
    rows, held = [], set()
    for date in monthly.index[:-2]:  # last month may be incomplete
        best = picks.loc[date].dropna().nlargest(top).index
        if len(best) < top:
            continue
        turnover = len(set(best) - held) / top
        held = set(best)
        rows.append((date, ahead.loc[date, best].mean() - turnover * COST, index_ahead.get(date, 0)))
    out = pd.DataFrame(rows, columns=["Date", "Top picks", "Nifty 50"]).set_index("Date")
    return (1 + out.fillna(0)).cumprod()


def ai_summary(key, company, headlines):
    body = {"model": "claude-haiku-5-5", "max_tokens": 1500, "messages": [{"role": "user", "content":
            f"Headlines about {company}:\n" + "\n".join(headlines) +
            "\nList good news, bad news and red flags in short points. Use only these headlines. "
            "Ignore unrelated ones. Do not advise buying or selling."}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", json.dumps(body).encode(),
                                 {"x-api-key": key, "anthropic-version": "2023-06-01",
                                  "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return "".join(b.get("text", "") for b in json.load(r)["content"])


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
