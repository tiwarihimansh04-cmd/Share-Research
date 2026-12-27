"""Run once a day. Prints (and sends to Telegram) score changes and stop-loss hits."""
import json
import os
import urllib.parse
import urllib.request

import yfinance as yf

import extras
from extras import indicators, score

data = extras.load()
old, new, messages = data.get("scores", {}), {}, []
for sym in data.get("symbols", "").split(","):
    sym = sym.strip().upper()
    if not sym:
        continue
    try:
        t = yf.Ticker(sym + ".NS")
        d = indicators(t.history(period="1y").dropna(subset=["Close"]))
        new[sym] = score(d, t.info)[0]
        price = d.Close.iloc[-1]
        if sym in old and old[sym] != new[sym]:
            messages.append(f"{sym}: score {old[sym]} -> {new[sym]}")
        stop = data.get("stops", {}).get(sym)
        if stop and price <= stop:
            messages.append(f"{sym}: price {price:.2f} is at or below stop-loss {stop:.2f}")
    except Exception as e:
        messages.append(f"{sym}: could not check ({e})")

text = "\n".join(messages) or "No changes today."
print(text)
token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
if token and chat:
    query = urllib.parse.urlencode({"chat_id": chat, "text": text})
    urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage?{query}", timeout=20)
extras.save(scores={**old, **new})
