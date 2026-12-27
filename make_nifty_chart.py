import json, os, urllib.request

# NIFTY 50 (^NSEI) - 5m candles, last 5 days
url = "https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?interval=5m&range=5d"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})

with urllib.request.urlopen(req, timeout=15) as resp:
    raw = json.loads(resp.read().decode())

res = raw["chart"]["result"][0]
timestamps = res["timestamp"]
q = res["indicators"]["quote"][0]

rows = []
seen = set()
for i, ts in enumerate(timestamps):
    o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
    if None in (o, h, l, c):
        continue
    t = int(ts)
    if t in seen:
        continue
    seen.add(t)
    rows.append({
        "time": t,
        "open": round(float(o), 2),
        "high": round(float(h), 2),
        "low": round(float(l), 2),
        "close": round(float(c), 2)
    })

rows.sort(key=lambda x: x["time"])

def ema(vals, span):
    k = 2 / (span + 1)
    out = [vals[0]]
    for v in vals[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out

def rma(vals, n):
    out = [None] * len(vals)
    if len(vals) < n: return out
    avg = sum(vals[:n]) / n
    out[n - 1] = avg
    for i in range(n, len(vals)):
        avg = (avg * (n - 1) + vals[i]) / n
        out[i] = avg
    return out

closes = [r["close"] for r in rows]
ef, es = ema(closes, 9), ema(closes, 21)

gains, losses = [0.0], [0.0]
for i in range(1, len(closes)):
    d = closes[i] - closes[i - 1]
    gains.append(max(d, 0.0))
    losses.append(max(-d, 0.0))
ag, al = rma(gains, 14), rma(losses, 14)
rsi = [50.0 if (g is None or l is None or l == 0) else (100 - 100 / (1 + g / l)) for g, l in zip(ag, al)]

markers = []
for i in range(2, len(rows)):
    cu = ef[i - 1] > es[i - 1] and ef[i - 2] <= es[i - 2]
    cd = ef[i - 1] < es[i - 1] and ef[i - 2] >= es[i - 2]
    if cu and rsi[i - 1] > 50:
        markers.append({
            "time": rows[i]["time"],
            "position": "belowBar",
            "color": "#00E676",
            "shape": "arrowUp",
            "text": "BUY"
        })
    elif cd and rsi[i - 1] < 50:
        markers.append({
            "time": rows[i]["time"],
            "position": "aboveBar",
            "color": "#FF5252",
            "shape": "arrowDown",
            "text": "SELL"
        })

out_path = os.path.expanduser("~/backtest-portfolio/chart_data.json")
with open(out_path, "w") as f:
    json.dump({
        "candles": rows,
        "ema9": [{"time": rows[i]["time"], "value": round(ef[i], 2)} for i in range(len(rows))],
        "ema21": [{"time": rows[i]["time"], "value": round(es[i], 2)} for i in range(len(rows))],
        "markers": markers
    }, f)

print(f"Done! NIFTY Candles: {len(rows)} | Signals: {len(markers)}")
